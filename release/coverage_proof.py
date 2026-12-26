"""JADE H10 proof: a coverage floor, and evidence that the tests catch broken maths.

  floor     read a coverage.py JSON report; every scope must exist, contain no
            untested module, and the whole must meet both floors. Statements and
            branches are reported with their denominators.
  mutants   apply each declared one-line fault to a private copy of the repository
            and require its named tests to fail. The unmodified copy must pass
            first, so a broken environment cannot look like a caught fault.

Policy lives in release/COVERAGE_POLICY_v1.json. Nothing here edits the checkout.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POLICY = ROOT / "release" / "COVERAGE_POLICY_v1.json"
SCHEMA = "gg-math-coverage-proof/v1"
COPIED = ("kernels", "tests", "examples", "governance", "mission", "release", "research", "scripts", "tools", "evidence")


class ProofError(RuntimeError):
    """The proof failed; the message names the first violation."""


def load_policy(path: Path = POLICY) -> dict:
    policy = json.loads(path.read_text(encoding="utf-8"))
    floors = policy["floors"]
    if not (0 < floors["branches"] <= 100 and 0 < floors["statements"] <= 100):
        raise ProofError("floors must be percentages above zero")
    if not policy["scopes"] or not policy["mutants"]:
        raise ProofError("policy must name scopes and mutants")
    ids = [m["id"] for m in policy["mutants"]]
    if len(ids) != len(set(ids)):
        raise ProofError("mutant ids must be unique")
    return policy


def _percent(covered: int, total: int) -> float:
    return round(100 * covered / total, 2) if total else 0.0


def check_floor(report: dict, policy: dict) -> dict:
    if not report.get("meta", {}).get("branch_coverage"):
        raise ProofError("coverage report was measured without branches")
    keys = ("covered_lines", "num_statements", "covered_branches", "num_branches")
    scopes = {name: dict.fromkeys(keys, 0) | {"files": 0} for name in policy["scopes"]}
    untested = []
    for name, entry in report["files"].items():
        scope = Path(name.replace("\\", "/")).parts[0]
        if scope not in scopes:
            continue
        summary = entry["summary"]
        scopes[scope]["files"] += 1
        for key in keys:
            scopes[scope][key] += summary[key]
        if summary["num_statements"] and not summary["covered_lines"]:
            untested.append(name)
    empty = sorted(name for name, row in scopes.items() if not row["num_statements"])
    if empty:
        raise ProofError(f"no measured statements in: {', '.join(empty)}")
    if untested:
        raise ProofError(f"modules no test touches: {', '.join(sorted(untested))}")
    total = {key: sum(row[key] for row in scopes.values()) for key in keys}
    for row in (*scopes.values(), total):
        row["statements_percent"] = _percent(row["covered_lines"], row["num_statements"])
        row["branches_percent"] = _percent(row["covered_branches"], row["num_branches"])
    for kind in ("statements", "branches"):
        if total[f"{kind}_percent"] < policy["floors"][kind]:
            raise ProofError(f"{kind} {total[f'{kind}_percent']}% is below the {policy['floors'][kind]}% floor")
    if total["num_statements"] < policy["minimum_statements"]:
        raise ProofError(f"only {total['num_statements']} statements measured; policy expects {policy['minimum_statements']}")
    return {"floors": policy["floors"], "total": total, "scopes": scopes}


def _pytest(root: Path, tests: list[str]) -> int:
    env = {**os.environ, "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *tests]
    return subprocess.run(command, cwd=root, env=env, capture_output=True, text=True, timeout=600).returncode


def run_mutants(policy: dict, source: Path = ROOT, runner=_pytest) -> list[dict]:
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        for name in COPIED:
            if (source / name).is_dir():
                shutil.copytree(source / name, root / name, ignore=shutil.ignore_patterns("__pycache__"))
        tests = sorted({t for mutant in policy["mutants"] for t in mutant["tests"]})
        baseline = runner(root, tests)
        if baseline != 0:
            raise ProofError(f"the unmodified copy does not pass (pytest exit {baseline})")
        for mutant in policy["mutants"]:
            target = root / mutant["file"]
            original = target.read_text(encoding="utf-8")
            if original.count(mutant["find"]) != 1:
                raise ProofError(f"{mutant['id']}: its line is no longer unique in {mutant['file']}; update the policy")
            target.write_text(original.replace(mutant["find"], mutant["replace"]), encoding="utf-8")
            try:
                code = runner(root, mutant["tests"])
            finally:
                target.write_text(original, encoding="utf-8")
            # Exit 1 means tests ran and failed. Any other code is not a caught fault.
            rows.append({"id": mutant["id"], "file": mutant["file"], "tests": mutant["tests"],
                         "pytest_exit": code, "caught": code == 1})
    missed = [row["id"] for row in rows if not row["caught"]]
    if missed:
        raise ProofError(f"faults the tests did not catch: {', '.join(missed)}")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JADE H10 coverage and negative-control proof")
    parser.add_argument("--coverage-json", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    receipt = {"schema": SCHEMA, "source_sha": args.source_sha, "status": "FAIL",
               "authority_transfer": False, "formal_credit_delta": 0}
    try:
        policy = load_policy()
        receipt["coverage"] = check_floor(json.loads(args.coverage_json.read_text(encoding="utf-8")), policy)
        receipt["mutants"] = run_mutants(policy)
        receipt["status"] = "PASS"
    except ProofError as exc:
        receipt["first_red"] = str(exc)
        print(f"::error title=H10_FIRST_RED::{exc}")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(receipt, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if receipt["status"] == "PASS":
        total = receipt["coverage"]["total"]
        print(f"H10 PASS: statements {total['statements_percent']}%, branches {total['branches_percent']}%, "
              f"{len(receipt['mutants'])} of {len(receipt['mutants'])} faults caught")
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
