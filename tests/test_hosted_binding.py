"""H11 evidence must come from a deployment of this exact commit, never from a skipped check."""
import json
import sys
from pathlib import Path

import pytest
import yaml

from release import hosted_binding as hb

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github/workflows"
REPO = "GBOGEB/gg_MATH"
SHA = "89abcdef0123456789abcdef0123456789abcdef"


def run(**changes):
    base = {
        "id": 7, "path": hb.RELEASE_WORKFLOW, "event": "workflow_dispatch", "head_branch": "main", "head_sha": SHA,
        "repository": {"full_name": REPO}, "head_repository": {"full_name": REPO},
    }
    return {**base, **changes}


def workflow(name):
    data = yaml.safe_load((WORKFLOWS / name).read_text(encoding="utf-8"))
    return data, data.get("on", data.get(True))


def test_deployment_of_this_commit_is_accepted():
    assert hb.binding_errors(run(), REPO, 7, SHA) == []


@pytest.mark.parametrize("changes", [
    {"id": 8}, {"path": ".github/workflows/other.yml"}, {"event": "push"}, {"event": "pull_request"},
    {"head_branch": "feature"}, {"head_sha": "0" * 40}, {"repository": {"full_name": "x/y"}},
    {"head_repository": {"full_name": "fork/gg_MATH"}}, {"head_repository": None},
])
def test_anything_else_is_refused(changes):
    assert len(hb.binding_errors(run(**changes), REPO, 7, SHA)) == 1


@pytest.mark.parametrize("changes, ok", [({}, True), ({"event": "push"}, False)])
def test_command_line(tmp_path, monkeypatch, capsys, changes, ok):
    path = tmp_path / "run.json"
    path.write_text(json.dumps(run(**changes)), encoding="utf-8")
    monkeypatch.setattr(sys, "argv", [
        "hosted_binding.py", "--run-json", str(path), "--repository", REPO, "--run-id", "7", "--source-sha", SHA])
    if ok:
        hb.main()
        assert "PASS_HOSTED_BINDING" in capsys.readouterr().out
    else:
        with pytest.raises(SystemExit, match="FAIL_HOSTED_BINDING"):
            hb.main()
        assert "event is 'push'" in capsys.readouterr().out


def test_hosted_evidence_cannot_pass_by_being_skipped():
    data, triggers = workflow("hosted-artifact-qa.yml")
    assert set(triggers) == {"workflow_dispatch"}
    (job,) = data["jobs"].values()
    assert "if" not in job and not job.get("continue-on-error")
    steps = job["steps"]
    assert not any(step.get("continue-on-error") for step in steps)
    assert [step for step in steps if "if" in step] == [steps[-1]]  # only the receipt upload
    commands = "\n".join(step.get("run", "") for step in steps)
    assert "release/hosted_binding.py" in commands and "readback_pages.py" in commands and "--browser" in commands


def test_release_run_checks_before_deploying_and_requests_evidence_after_readback():
    jobs = workflow("release-infrastructure-v1.yml")[0]["jobs"]
    assert "built-site-qa" in jobs["deploy-pages"]["needs"]
    assert "if" not in jobs["built-site-qa"]
    request = jobs["request-hosted-qa"]
    assert "pages-readback" in request["needs"]
    assert request["permissions"] == {"actions": "write", "contents": "read"}
