"""The bot PR opener may write exactly once, and only when every check holds."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("open_bot_pr", ROOT / "scripts" / "open_bot_pr.py")
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)
WORKFLOW = (ROOT / ".github" / "workflows" / "open-bot-pr.yml").read_text(encoding="utf-8")

R, SHA, OTHER = "GBOGEB/gg_MATH", "a" * 40, "b" * 40


class Fake:
    def __init__(self, head=SHA, existing=(), ahead=2, opened=SHA, same=()):
        self.head, self.existing, self.ahead, self.opened, self.same, self.calls = (
            head, list(existing), ahead, opened, list(same), [])

    def __call__(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if method == "POST":
            return {"number": 9, "head": {"sha": self.opened}, "html_url": "u", "user": {"login": "github-actions[bot]"}}
        if path == f"/repos/{R}":
            return {"default_branch": "main"}
        if "/branches/" in path:
            return {"commit": {"sha": self.head}}
        if "/commits/" in path:
            return self.same
        if "/pulls?" in path:
            return self.existing
        if "/compare/" in path:
            return {"ahead_by": self.ahead}
        raise AssertionError(path)

    @property
    def writes(self):
        return [c for c in self.calls if c[0] != "GET"]


def run(fake, branch="feat/x", sha=SHA, title="feat: x", body="why", agent="claude", task="#529", repo=R):
    return tool.open_pr(repo, branch, sha, title, body, agent, task, "someone", "https://run/1", fake)


class OpenBotPr(unittest.TestCase):
    def refused(self, expect, fake=None, **kw):
        fake = fake or Fake()
        with self.assertRaisesRegex(tool.Refused, expect):
            run(fake, **kw)
        self.assertEqual(fake.writes, [])

    def test_opens_one_draft_against_the_default_branch_and_nothing_else(self):
        fake = Fake()
        run(fake)
        self.assertEqual(len(fake.writes), 1)
        method, path, payload = fake.writes[0]
        self.assertEqual((method, path), ("POST", f"/repos/{R}/pulls"))
        self.assertEqual((payload["head"], payload["base"], payload["draft"]), ("feat/x", "main", True))
        self.assertIn(SHA, payload["body"])
        for part in ("`someone`", "`claude`", "#529", "https://run/1"):
            self.assertIn(part, payload["body"])

    def test_branch_name_is_encoded_in_the_url(self):
        fake = Fake()
        run(fake)
        self.assertIn(("GET", f"/repos/{R}/branches/feat%2Fx", None), fake.calls)

    def test_moved_branch_duplicate_pr_and_empty_branch_are_refused(self):
        self.refused("not the expected", Fake(head=OTHER))
        self.refused("already open", Fake(existing=[{"number": 5}]))
        self.refused("no commit", Fake(ahead=0))
        self.refused("another branch", Fake(same=[{"number": 6, "state": "open", "head": {"sha": SHA}}]))
        # a closed PR for the same commit does not block a new one
        run(Fake(same=[{"number": 6, "state": "closed", "head": {"sha": SHA}}]))

    def test_only_allowlisted_repositories_and_branches(self):
        for repo in ("GBOGEB/pipeline-automation-hub", "other/gg_MATH"):
            fake = Fake()
            self.refused("allowlist", fake, repo=repo)
            self.assertEqual(fake.calls, [])
        for branch in ("main", "release/1.0", "gh-pages", "feature", "xfeat/a"):
            fake = Fake()
            self.refused("must start with", fake, branch=branch)
            self.assertEqual(fake.calls, [])

    def test_bad_inputs_are_refused_before_any_request(self):
        for kw, expect in (
            ({"branch": "a..b"}, "branch"), ({"branch": "-x"}, "branch"), ({"branch": "o:feat"}, "branch"),
            ({"branch": "x$(id)"}, "branch"), ({"branch": "x\n"}, "branch"), ({"sha": "abc123"}, "40-character"),
            ({"sha": SHA + "\n"}, "40-character"), ({"title": " "}, "title"), ({"title": "a\nb"}, "title"),
            ({"title": "x" * 201}, "title"), ({"body": ""}, "body"), ({"body": "please @codex review"}, "rationed"),
            ({"agent": "someone-else"}, "agent"), ({"task": "misc"}, "task"), ({"task": "#1 @team"}, "task"),
        ):
            fake = Fake()
            self.refused(expect, fake, **kw)
            self.assertEqual(fake.calls, [], kw)

    def test_branch_that_moves_during_the_call_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "branch moved"):
            run(Fake(opened=OTHER))


class Workflow(unittest.TestCase):
    def test_manual_from_the_default_branch_with_least_privilege(self):
        self.assertIn("workflow_dispatch:", WORKFLOW)
        self.assertNotIn("pull_request_target", WORKFLOW)
        self.assertIn("github.event_name == 'workflow_dispatch' && github.ref == format('refs/heads/{0}', github.event.repository.default_branch)",
                      WORKFLOW)
        # A tag with the default branch's short name must never unlock the write job.
        self.assertNotIn("github.ref_name", WORKFLOW)
        self.assertEqual(re.findall(r"^\s*([a-z-]+): write$", WORKFLOW, re.M), ["pull-requests"])
        self.assertNotIn("secrets.", WORKFLOW)

    def test_inputs_never_reach_a_shell_command(self):
        for line in WORKFLOW.splitlines():
            if "${{ inputs." in line:
                self.assertRegex(line, r"^\s+PR_[A-Z_]+: \$\{\{ inputs\.[a-z_]+ \}\}$")

    def test_actions_are_pinned(self):
        for ref in re.findall(r"uses:\s*\S+@(\S+)", WORKFLOW):
            self.assertRegex(ref, r"^[0-9a-f]{40}$")


if __name__ == "__main__":
    unittest.main()
