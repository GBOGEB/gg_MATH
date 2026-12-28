"""Bind hosted artifact QA to one deployed release run (JADE gate H11).

The hosted QA workflow is started with the id of a ``release-infrastructure-v1``
run. Its result counts as evidence for the commit it runs on, so the release run
must be a manual dispatch on ``main`` for exactly that commit. A pushed or
pull-request run never deploys and is refused.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RELEASE_WORKFLOW = ".github/workflows/release-infrastructure-v1.yml"


def binding_errors(run: dict, repository: str, run_id: int, source_sha: str) -> list[str]:
    """Reasons this release run is not a deployment of ``source_sha``."""
    expected = {
        "id": run_id,
        "path": RELEASE_WORKFLOW,
        "event": "workflow_dispatch",
        "head_branch": "main",
        "head_sha": source_sha,
    }
    errors = [
        f"{key} is {run.get(key)!r}, expected {value!r}" for key, value in expected.items() if run.get(key) != value
    ]
    for key in ("repository", "head_repository"):
        name = (run.get(key) or {}).get("full_name")
        if name != repository:
            errors.append(f"{key} is {name!r}, expected {repository!r}")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run-json", type=Path, required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument("--run-id", type=int, required=True)
    parser.add_argument("--source-sha", required=True)
    args = parser.parse_args()
    run = json.loads(args.run_json.read_text(encoding="utf-8"))
    errors = binding_errors(run, args.repository, args.run_id, args.source_sha)
    for item in errors:
        print(f"- {item}")
    if errors:
        raise SystemExit("FAIL_HOSTED_BINDING")
    print(f"PASS_HOSTED_BINDING run {args.run_id} deployed {args.source_sha}")


if __name__ == "__main__":
    main()
