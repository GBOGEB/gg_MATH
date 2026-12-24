"""Contract tests for the GitHub Pages source and its single publisher.

The governed release build owns https://gbogeb.github.io/gg_MATH/ (owner
decision 2026-12-24, #109) and publishes only by owner dispatch. The Jekyll
workflow still renders README.md as a build check and must never deploy.
These tests pin both contracts. They need only pytest and PyYAML.
"""
from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
JEKYLL = WORKFLOWS / "jekyll-gh-pages.yml"
RELEASE = WORKFLOWS / "release-infrastructure-v1.yml"
SHA_PIN = re.compile(r"^[^@\s]+@[0-9a-f]{40}$")
HUB_DEPLOY = "GBOGEB/pipeline-automation-hub/.github/workflows/jade-reusable-deploy.yml@"
JEKYLL_IMAGE = "ghcr.io/actions/jekyll-build-pages@sha256:"


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _uses(payload: dict) -> list[str]:
    found = []
    for job in payload["jobs"].values():
        if "uses" in job:
            found.append(job["uses"])
        for step in job.get("steps") or []:
            if "uses" in step:
                found.append(step["uses"])
    return found


def test_entry_page_source_is_the_readme() -> None:
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    assert text.startswith("# gg_MATH\n")
    # No index.* at the root and no Jekyll config: README.md stays the entry
    # page and the github-pages defaults keep the live <title>.
    assert not list(ROOT.glob("index.*"))
    for name in ("_config.yml", "_config.yaml", "Gemfile"):
        assert not (ROOT / name).exists(), name


def test_pages_linked_from_the_entry_page_exist() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    local = {
        target
        for target in re.findall(r"\]\(([^)#\s]+)\)", text)
        if not re.match(r"^[a-z]+:", target)
    }
    assert {"LICENSE", "release/README.md"} <= local
    missing = sorted(target for target in local if not (ROOT / target).exists())
    assert missing == []


def test_readme_current_method_and_workflow_census_matches_source() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "[method cards](research/MATH_METHOD_INFO_CARDS_v1.yaml)" in text
    assert "[application-card schema](research/MATH_METHOD_APPLICATION_CARDS_v1.yaml)" in text
    # These admitted families landed after the original landing-page draft.
    # Keep the primary method navigator and the backlog disposition current.
    for kernel in (
        "kernels/set_similarity.py",
        "kernels/plane_geometry.py",
        "kernels/matrix_conditioning.py",
        "kernels/graph_gp.py",
    ):
        assert f"]({kernel})" in text
    assert "Set similarity and plane geometry kernels merged in [#136]" in text
    workflow_count = len(list(WORKFLOWS.glob("*.yml"))) + len(list(WORKFLOWS.glob("*.yaml")))
    assert f"| Workflow estate | {workflow_count} workflow files at this snapshot |" in text


def test_jekyll_workflow_only_checks_the_build() -> None:
    payload = _load(JEKYLL)
    jobs = payload["jobs"]
    assert set(jobs) == {"tests", "build"}
    script = "\n".join(step.get("run", "") for step in jobs["build"]["steps"])
    assert JEKYLL_IMAGE in script and "INPUT_SOURCE=./" in script
    assert "test -s _site/index.html" in script
    assert any(
        step.get("env", {}).get("INPUT_TOKEN") == "${{ github.token }}"
        for step in jobs["build"]["steps"]
    )


def test_release_workflow_is_the_only_pages_publisher() -> None:
    publishers = {}
    for path in sorted([*WORKFLOWS.glob("*.yml"), *WORKFLOWS.glob("*.yaml")]):
        payload = _load(path)
        top = payload.get("permissions") or {}
        for name, job in payload["jobs"].items():
            perms = job.get("permissions", top) or {}
            writes = perms == "write-all" or (
                isinstance(perms, dict) and perms.get("pages") == "write"
            )
            uses = [job.get("uses", "")] + [
                step.get("uses", "") for step in job.get("steps") or []
            ]
            deploys = any(
                item.startswith((HUB_DEPLOY, "actions/deploy-pages@")) for item in uses
            )
            if writes or deploys:
                publishers.setdefault(path.name, []).append(name)
    assert publishers == {RELEASE.name: ["deploy-pages"]}


def test_release_deploy_keeps_its_id_dependants_and_dispatch_gate() -> None:
    jobs = _load(RELEASE)["jobs"]
    deploy = jobs["deploy-pages"]
    assert deploy["uses"].startswith(HUB_DEPLOY)
    assert deploy["if"] == (
        "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main'"
        " && needs.release-gate.outputs.publish_pages == 'true'"
    )
    assert "deploy-pages" in jobs["pages-readback"]["needs"]
    assert "deploy-pages" in jobs["github-release"]["needs"]
    gate = jobs["release-gate"]["outputs"]
    assert {"pages_artifact", "manifest_sha256", "tests_ran"} <= set(gate)
    assert deploy["with"]["artifact-name"] == "${{ needs.release-gate.outputs.pages_artifact }}"
    assert deploy["with"]["manifest-sha256"] == "${{ needs.release-gate.outputs.manifest_sha256 }}"


def test_every_action_in_both_workflows_is_sha_pinned() -> None:
    for path in (JEKYLL, RELEASE):
        uses = _uses(_load(path))
        assert uses, path.name
        unpinned = [item for item in uses if not SHA_PIN.match(item)]
        assert unpinned == [], f"{path.name}: {unpinned}"
