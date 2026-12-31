"""The owner signs the release tag; the workflow only verifies and publishes (JADE H12)."""
from __future__ import annotations

import copy
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "release"))
import owner_tag as ot  # noqa: E402
import release_identity as ri  # noqa: E402

SHA, TAG_SHA, OTHER = "a" * 40, "c" * 40, "b" * 40
WORKFLOW = ROOT / ".github/workflows/release-infrastructure-v1.yml"
REF = {"ref": "refs/tags/v0.1.0", "object": {"type": "tag", "sha": TAG_SHA}}
OBJECT = {
    "sha": TAG_SHA,
    "tag": "v0.1.0",
    "object": {"type": "commit", "sha": SHA},
    "tagger": {"email": "202350393+GBOGEB@users.noreply.github.com"},
    "verification": {"verified": True, "reason": "valid"},
}


def errors(ref=REF, obj=OBJECT):
    return ot.owner_tag_errors(tag_ref=ref, tag_object=obj, tag="v0.1.0", source_sha=SHA, owner="gbogeb")


def changed(path, value):
    obj = copy.deepcopy(OBJECT)
    target = obj
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    return obj


def test_owner_signed_tag_passes():
    assert errors() == []
    assert errors(obj=changed(("tagger", "email"), "GBOGEB@users.noreply.github.com")) == []


@pytest.mark.parametrize(
    ("ref", "obj", "message"),
    [
        ({"ref": "refs/tags/v0.1.0", "object": {"type": "commit", "sha": SHA}}, None, "lightweight"),
        (REF, None, "lightweight"),
        (REF, changed(("sha",), OTHER), "moved"),
        (REF, changed(("tag",), "v0.0.9"), "named 'v0.0.9'"),
        ({**REF, "ref": "refs/tags/v0.1.0-x"}, OBJECT, "not 'v0.1.0'"),
        (REF, changed(("object", "sha"), OTHER), "points at"),
        (REF, changed(("object", "type"), "tree"), "points at"),
        (REF, changed(("verification",), {"verified": False, "reason": "unsigned"}), "not verified (unsigned)"),
        (REF, changed(("verification",), {"verified": "true"}), "not verified"),
        (REF, changed(("tagger", "email"), "owner@example.org"), "noreply"),
        (REF, changed(("tagger", "email"), "1+someone@users.noreply.github.com"), "noreply"),
        (REF, changed(("tagger",), None), "noreply"),
    ],
)
def test_any_other_tag_is_refused(ref, obj, message):
    assert message in "; ".join(errors(ref, obj))


def test_rollback_line_belongs_to_the_version_section(tmp_path):
    assert ri.rollback_tag(tmp_path, "0.2.0") is None
    (tmp_path / "CHANGELOG.md").write_text(
        "## [0.2.0]\n\nno target; Rollback: inline\n\n## [0.1.0]\n\nRollback: base-1\n", encoding="utf-8")
    assert ri.rollback_tag(tmp_path, "0.2.0") is None
    assert ri.rollback_tag(tmp_path, "0.1.0") == "base-1"
    assert ri.rollback_tag(tmp_path, "9.9.9") is None


def test_current_version_names_a_rollback_target():
    assert ri.rollback_tag(ROOT, ri.read_canonical_version(ROOT))


@pytest.fixture
def history(tmp_path):
    def git(*args):
        return subprocess.run(
            ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false",
             "-c", "tag.gpgsign=false", *args],
            cwd=tmp_path, check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "one")
    git("tag", "old")
    git("checkout", "-q", "-b", "side")
    git("commit", "-q", "--allow-empty", "-m", "side")
    git("tag", "side-tag")
    git("checkout", "-q", "main")
    git("commit", "-q", "--allow-empty", "-m", "two")
    git("tag", "-a", "head-tag", "-m", "x")
    return tmp_path, git("rev-parse", "HEAD")


def test_rollback_target_must_be_strictly_older_in_the_same_history(history):
    root, head = history
    assert ri.precedes(root, "old", head) is True
    for tag in ("side-tag", "head-tag", "missing"):
        assert ri.precedes(root, tag, head) is False


def test_workflow_verifies_the_tag_twice_and_never_writes_one():
    text = WORKFLOW.read_text(encoding="utf-8")
    jobs = yaml.safe_load(text)["jobs"]
    for job in ("release-gate", "github-release"):
        steps = jobs[job]["steps"]
        assert [s.get("run") for s in steps].count("bash release/check_owner_tag.sh") == 1, job
    gate = [s.get("name") for s in jobs["release-gate"]["steps"]]
    assert gate.index("Verify the owner-signed release tag") < gate.index("Build governed Pages surface")
    publish = [s.get("name") for s in jobs["github-release"]["steps"]]
    assert publish.index("Re-check the owner-signed tag") < publish.index("Create GitHub Release from the exact tag")
    assert "--verify-tag" in text
    assert not re.search(r"git/refs\"|git/tags\"|git tag |git push", text)


FAKE_GH = """#!/usr/bin/env bash
case "$*" in
  *git/ref/tags/*) cat "$FAKE/ref.json" ;;
  *git/tags/*) cat "$FAKE/object.json" ;;
  *releases*) cat "$FAKE/releases.txt" ;;
  *) echo "unexpected call: $*" >&2; exit 9 ;;
esac
"""


@pytest.mark.skipif(sys.platform == "win32", reason="the workflow step runs on Linux")
@pytest.mark.parametrize(
    ("obj", "releases", "code", "message"),
    [
        (OBJECT, "v0.1.0-rc.1\n", 0, "PASS_OWNER_TAG"),
        (OBJECT, "v0.1.0\n", 1, "already exists"),
        (changed(("verification",), {"verified": False}), "", 1, "FAIL_OWNER_TAG"),
    ],
)
def test_check_script_end_to_end(tmp_path, obj, releases, code, message):
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin" / "gh"
    fake.write_text(FAKE_GH, encoding="utf-8")
    fake.chmod(0o755)
    (tmp_path / "bin" / "python").symlink_to(sys.executable)
    (tmp_path / "ref.json").write_text(json.dumps(REF), encoding="utf-8")
    (tmp_path / "object.json").write_text(json.dumps(obj), encoding="utf-8")
    (tmp_path / "releases.txt").write_text(releases, encoding="utf-8")
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}{os.pathsep}{os.environ['PATH']}", "FAKE": str(tmp_path),
           "GH_TOKEN": "x", "GITHUB_REPOSITORY": "GBOGEB/gg_MATH", "GITHUB_REPOSITORY_OWNER": "GBOGEB",
           "RELEASE_TAG": "v0.1.0", "SOURCE_SHA": SHA}
    done = subprocess.run(["bash", "release/check_owner_tag.sh"], cwd=ROOT, env=env, capture_output=True, text=True)
    assert done.returncode == code, done.stderr
    assert message in done.stdout + done.stderr
