"""Open the exact Pages bundle in a browser before anyone publishes it (JADE H11).

``release-gate`` builds ``site/`` once and hashes it into ``jade-manifest.json``. Publication
stays a manual dispatch, so on an ordinary push nothing had shown that the bundle renders.
This script takes the uploaded bundle and

1. checks the manifest digest, its source SHA, every file digest, and that no file is extra;
2. serves the bundle on loopback and runs ``readback_pages.readback`` with its browser QA.

It proves the bundle, not the live site: ``pages-readback`` owns the check after a deployment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readback_pages  # noqa: E402

MANIFEST = "jade-manifest.json"
SCHEMA = "gg-math-bundle-browser-qa/v1"


def bundle_errors(site: Path, source_sha: str, manifest_sha256: str) -> list[str]:
    """Reasons why this directory is not the bundle that the gate hashed; empty when it is."""
    path = site / MANIFEST
    if not path.is_file():
        return [f"{MANIFEST} is missing"]
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != manifest_sha256:
        return [f"{MANIFEST} digest differs from the gate output"]
    manifest = json.loads(body)
    errors = []
    if manifest.get("source_git_sha") != source_sha:
        errors.append("bundle was built from another commit")
    files = manifest.get("files") or {}
    if not files:
        errors.append("bundle lists no files")
    present = {p.relative_to(site).as_posix() for p in site.rglob("*") if p.is_file() or p.is_symlink()} - {MANIFEST}
    errors += [f"not in the manifest: {name}" for name in sorted(present - set(files))]
    for name, digest in sorted(files.items()):
        target = site / name
        if name not in present or target.is_symlink():
            errors.append(f"missing or a link: {name}")
        elif hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            errors.append(f"changed after the gate: {name}")
    return errors


class _Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args) -> None:
        """Keep the job log to the result."""


def check(site: Path, source_sha: str, manifest_sha256: str, out_dir: Path, browser: bool = True) -> dict:
    site = site.resolve()
    errors = bundle_errors(site, source_sha, manifest_sha256)
    result: dict = {}
    if not errors:  # never open a bundle that is not the hashed one
        version = json.loads((site / "release-manifest.json").read_text(encoding="utf-8"))["release_version"]
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(_Quiet, directory=str(site)))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = readback_pages.readback(
                f"http://127.0.0.1:{server.server_port}/", site, source_sha, version,
                wait_seconds=0, interval=0, browser=browser, out_dir=out_dir,
            )
        finally:
            server.shutdown()
            server.server_close()
        errors = result["errors"]
    rows = result.get("browser_qa", [])
    return {
        "schema": SCHEMA,
        "status": "FAIL" if errors else "PASS",
        "scope": "exact Pages bundle over loopback; not the deployed site",
        "source_sha": source_sha,
        "jade_manifest_sha256": manifest_sha256,
        "files_checked": result.get("files_checked", 0),
        "files_matched": result.get("files_matched", 0),
        "browser_qa_executed": result.get("browser_qa_executed", False),
        "pages_opened": len(rows),
        "viewports": sorted({row["viewport"] for row in rows}),
        "browser_qa": rows,
        "errors": errors,
        "authority_transfer": False,
        "formal_credit_delta": 0,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--site-dir", type=Path, required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--out-dir", type=Path, default=Path("bundle-qa"))
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    result = check(args.site_dir, args.source_sha, args.manifest_sha256, args.out_dir)
    (args.out_dir / "bundle-browser-qa.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    keys = ("status", "files_checked", "files_matched", "pages_opened", "viewports")
    print(json.dumps({key: result[key] for key in keys}, sort_keys=True))
    for item in result["errors"]:
        print(f"- {item}")
    if result["status"] != "PASS":
        raise SystemExit("FAIL_BUNDLE_BROWSER_QA")
    print("PASS_BUNDLE_BROWSER_QA")


if __name__ == "__main__":
    main()
