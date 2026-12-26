"""release/bundle_browser_qa.py: only the exact hashed bundle is opened, and any defect fails."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("bundle_browser_qa", ROOT / "release" / "bundle_browser_qa.py")
qa = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(qa)
rp = qa.readback_pages
SHA = "a" * 40


def bundle(tmp_path: Path, sha: str = SHA) -> tuple[Path, str]:
    site = tmp_path / "site"
    for route in rp.ROUTES:
        page = site / (route + "index.html")
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(f"<html><title>{route}</title></html>", encoding="utf-8")
    names = sorted(p.relative_to(site).as_posix() for p in site.rglob("*.html"))
    digest = {name: hashlib.sha256((site / name).read_bytes()).hexdigest() for name in names}
    release = {"source_sha": sha, "release_version": "0.1.0", "files": [{"path": n, "sha256": d} for n, d in digest.items()]}
    (site / "release-manifest.json").write_text(json.dumps(release), encoding="utf-8")
    (site / "SHA256SUMS").write_text("".join(f"{d}  {n}\n" for n, d in digest.items()), encoding="utf-8")
    files = {p.relative_to(site).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in site.rglob("*") if p.is_file()}
    body = json.dumps({"source_git_sha": sha, "files": files}).encode()
    (site / qa.MANIFEST).write_bytes(body)
    return site, hashlib.sha256(body).hexdigest()


def test_exact_bundle_is_served_and_passes(tmp_path, monkeypatch):
    site, digest = bundle(tmp_path)
    opened = []

    def fake_browser(base, query, out_dir):
        opened.append(base)
        assert rp.fetch(base + "status/" + query)[0] == 200  # really served
        return [{"viewport": "mobile"}, {"viewport": "desktop"}], []

    monkeypatch.setattr(rp, "browser_qa", fake_browser)
    out = qa.check(site, SHA, digest, tmp_path)
    assert out["status"] == "PASS", out["errors"]
    assert out["files_checked"] == out["files_matched"] == len(rp.ROUTES) + 2
    assert out["browser_qa_executed"] and out["viewports"] == ["desktop", "mobile"]
    assert opened[0].startswith("http://127.0.0.1:")


def _drop(site):
    (site / "qa/index.html").unlink()


def _extra(site):
    (site / "late.html").write_text("x", encoding="utf-8")


def _change(site):
    (site / "index.html").write_text("changed", encoding="utf-8")


@pytest.mark.parametrize(("break_it", "message"), [
    (_drop, "missing or a link: qa/index.html"),
    (_extra, "not in the manifest: late.html"),
    (_change, "changed after the gate: index.html"),
])
def test_altered_bundle_fails_and_is_never_opened(tmp_path, monkeypatch, break_it, message):
    site, digest = bundle(tmp_path)
    break_it(site)
    monkeypatch.setattr(rp, "readback", lambda *a, **k: pytest.fail("an altered bundle was opened"))
    out = qa.check(site, SHA, digest, tmp_path)
    assert out["status"] == "FAIL" and out["errors"] == [message]
    assert out["browser_qa_executed"] is False


def test_wrong_digest_commit_or_empty_manifest_fails(tmp_path):
    site, digest = bundle(tmp_path)
    assert qa.bundle_errors(site, SHA, "0" * 64) == [f"{qa.MANIFEST} digest differs from the gate output"]
    assert qa.bundle_errors(site, "b" * 40, digest) == ["bundle was built from another commit"]
    (site / qa.MANIFEST).write_text("{}", encoding="utf-8")
    empty = hashlib.sha256(b"{}").hexdigest()
    assert "bundle lists no files" in qa.bundle_errors(site, SHA, empty)
    (site / qa.MANIFEST).unlink()
    assert qa.bundle_errors(site, SHA, digest) == [f"{qa.MANIFEST} is missing"]


def test_browser_defect_fails_the_command(tmp_path, monkeypatch, capsys):
    site, digest = bundle(tmp_path)
    argv = ["x", "--site-dir", str(site), "--source-sha", SHA, "--manifest-sha256", digest, "--out-dir", str(tmp_path / "o")]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(rp, "browser_qa", lambda *a: ([], []))
    qa.main()
    assert "PASS_BUNDLE_BROWSER_QA" in capsys.readouterr().out
    monkeypatch.setattr(rp, "browser_qa", lambda *a: ([], ["browser mobile /: page wider than the screen"]))
    with pytest.raises(SystemExit, match="FAIL_BUNDLE_BROWSER_QA"):
        qa.main()
    assert json.loads((tmp_path / "o/bundle-browser-qa.json").read_text(encoding="utf-8"))["status"] == "FAIL"


def test_workflow_runs_it_on_every_event_with_the_gate_outputs():
    job = yaml.safe_load((ROOT / ".github/workflows/release-infrastructure-v1.yml").read_text(encoding="utf-8"))["jobs"]["bundle-browser-qa"]
    assert "if" not in job and job["needs"] == "release-gate"
    script = "\n".join(step.get("run", "") for step in job["steps"])
    env = {k: v for step in job["steps"] for k, v in (step.get("env") or {}).items()}
    assert "release/bundle_browser_qa.py" in script and "${{" not in script
    assert env["MANIFEST_SHA256"] == "${{ needs.release-gate.outputs.manifest_sha256 }}"
    assert all(re.search(r"@[0-9a-f]{40}$", s["uses"]) for s in job["steps"] if "uses" in s)


def test_only_the_automatic_favicon_request_is_ignored_in_the_console():
    def message(kind, url):
        return SimpleNamespace(type=kind, location={"url": url})

    assert not rp.console_defect(message("error", "http://127.0.0.1:1/favicon.ico"))
    assert not rp.console_defect(message("warning", "http://127.0.0.1:1/a.js"))
    assert rp.console_defect(message("error", "http://127.0.0.1:1/a.js"))
    assert rp.console_defect(message("error", "http://127.0.0.1:1/a.js?x=/favicon.ico"))
    assert rp.console_defect(SimpleNamespace(type="error", location=None))
