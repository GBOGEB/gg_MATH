#!/usr/bin/env python3
"""Open one draft pull request as the workflow bot, for a branch an agent already pushed.

Why: GitHub does not let an author approve their own pull request. Agents push with the
owner's account, so a PR they open belongs to the owner and the owner's approval cannot
count (JADE H09). Opened from the workflow, the author is ``github-actions[bot]`` and the
owner can review it.

Boundary: the only write is ``POST /repos/{repo}/pulls`` with ``draft: true``. The tool
never pushes, approves, merges, comments, edits or closes, and never reads or runs the
content of the branch. It fails closed: any doubt means no PR.

Ported from GBOGEB/pipeline-automation-hub (#1343); only the repository allowlist and the
text of the Codex refusal differ. Make contract changes there first.

Used by ``.github/workflows/open-bot-pr.yml``; inputs arrive as environment variables so
no input text is ever part of a shell command.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BRANCH_RX = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")
SHA_RX = re.compile(r"[0-9a-f]{40}")
TITLE_MAX, BODY_MAX = 200, 20000
# Allowlists: anything not named here is refused. Widening them is a reviewed change.
REPOSITORIES = ("GBOGEB/gg_MATH",)
BRANCH_PREFIXES = ("feat/", "fix/", "docs/", "test/", "chore/", "ci/", "claude/", "codex/")
AGENTS = ("claude", "codex", "copilot", "gemini")
TASK_RX = re.compile(r"(?:[A-Za-z0-9-]+/[A-Za-z0-9._-]+)?#[1-9][0-9]{0,6}")


class Refused(ValueError):
    """The request does not meet the contract; nothing was written."""


def api(method: str, path: str, token: str, payload: dict | None = None) -> object:
    req = urllib.request.Request(
        "https://api.github.com" + path, method=method,
        data=None if payload is None else json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                 "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def check_inputs(repo: str, branch: str, sha: str, title: str, body: str, agent: str, task: str) -> None:
    if repo not in REPOSITORIES:
        raise Refused(f"repository: {repo} is not on the allowlist")
    if agent not in AGENTS:
        raise Refused(f"agent: must be one of {', '.join(AGENTS)}")
    if not TASK_RX.fullmatch(task):
        raise Refused("task: need an issue or PR reference such as #529 or OWNER/REPO#529")
    if not BRANCH_RX.fullmatch(branch) or ".." in branch or "//" in branch or branch.endswith(("/", ".lock")):
        raise Refused("branch: not a plain branch name")
    if not branch.startswith(BRANCH_PREFIXES):
        raise Refused(f"branch: must start with one of {', '.join(BRANCH_PREFIXES)}")
    if not SHA_RX.fullmatch(sha):
        raise Refused("expected_head_sha: need the full 40-character commit SHA")
    if not title.strip() or len(title) > TITLE_MAX or not title.isprintable():
        raise Refused(f"title: need one printable line of at most {TITLE_MAX} characters")
    if not body.strip() or len(body) > BODY_MAX:
        raise Refused(f"body: need text of at most {BODY_MAX} characters")
    if re.search(r"@codex\b", title + "\n" + body, re.I):
        raise Refused("title/body: must not call Codex; its reviews are rationed")


def open_pr(repo: str, branch: str, sha: str, title: str, body: str, agent: str, task: str,
            requester: str, run_url: str, call) -> dict:
    """``call(method, path, payload=None)`` performs one API request."""
    check_inputs(repo, branch, sha, title, body, agent, task)
    base = call("GET", f"/repos/{repo}")["default_branch"]
    if branch == base:
        raise Refused("branch: the default branch cannot be proposed against itself")
    head = call("GET", f"/repos/{repo}/branches/{urllib.parse.quote(branch, safe='')}")["commit"]["sha"]
    if head != sha:
        raise Refused(f"branch head is {head}, not the expected {sha}")
    query = urllib.parse.urlencode({"state": "open", "head": f"{repo.split('/', 1)[0]}:{branch}", "per_page": 100})
    existing = call("GET", f"/repos/{repo}/pulls?{query}")
    if existing:
        raise Refused(f"PR #{existing[0]['number']} is already open for this branch; close it first")
    same = [p for p in call("GET", f"/repos/{repo}/commits/{sha}/pulls?per_page=100")
            if p.get("state") == "open" and p["head"]["sha"] == sha]
    if same:
        raise Refused(f"PR #{same[0]['number']} already proposes this exact commit from another branch")
    if not call("GET", f"/repos/{repo}/compare/{base}...{sha}").get("ahead_by"):
        raise Refused("branch has no commit that the default branch lacks")
    note = (f"\n\n---\n**Attribution** (recorded by the workflow; agent and task are as stated by the requester)\n\n"
            f"- Originating agent: `{agent}`\n- Task: {task}\n- Requested by: `{requester}`\n"
            f"- Requested head: `{sha}`\n- Workflow run: {run_url}\n")
    pr = call("POST", f"/repos/{repo}/pulls",
              {"title": title.strip(), "head": branch, "base": base, "body": body.rstrip() + note, "draft": True})
    if pr["head"]["sha"] != sha:
        raise RuntimeError(f"PR #{pr['number']} opened, but the branch moved to {pr['head']['sha']}; review that head")
    return pr


def main() -> int:
    env = os.environ
    token = env["GH_TOKEN"]
    try:
        pr = open_pr(env["GITHUB_REPOSITORY"], env["PR_BRANCH"], env["PR_HEAD_SHA"], env["PR_TITLE"], env["PR_BODY"],
                     env["PR_AGENT"], env["PR_TASK"], env["GITHUB_ACTOR"],
                     f"https://github.com/{env['GITHUB_REPOSITORY']}/actions/runs/{env['GITHUB_RUN_ID']}",
                     lambda method, path, payload=None: api(method, path, token, payload))
    except Refused as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 1
    except urllib.error.HTTPError as exc:
        print(f"GITHUB_ERROR: HTTP {exc.code} {exc.read().decode('utf-8', 'replace')[:300]}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"CHECK: {exc}", file=sys.stderr)
        return 1
    print(f"OPENED: {pr['html_url']} as {pr['user']['login']} (draft)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
