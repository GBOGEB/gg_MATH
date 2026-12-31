"""Check the owner-signed release tag before anything is published (R8).

The release tag is the owner's act: the owner signs ``v<VERSION>`` on the exact
commit and pushes it, and the workflow only verifies it. A tag made by the
workflow itself is unsigned and proves nothing about the owner, so the workflow
never creates one.

Inputs are the JSON GitHub returns for the tag ref and the tag object. The tag
passes only when it is annotated, carries the expected name inside the signed
object, points at the exact source SHA, has a signature GitHub reports as
verified, and was made by the repository owner's GitHub noreply address. This is
the same owner rule as JADE H12 (``gate_evidence.py`` in pipeline-automation-hub).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


NOREPLY = re.compile(r"^(?:\d+\+)?([A-Za-z0-9-]+)@users\.noreply\.github\.com$", re.I)


def owner_tag_errors(*, tag_ref: dict, tag_object: dict | None, tag: str, source_sha: str, owner: str) -> list[str]:
    """Reasons the tag is not the owner's signed release of ``source_sha``."""
    target = tag_ref.get("object") or {}
    if target.get("type") != "tag" or not tag_object:
        return [f"{tag} is a lightweight tag; sign it with: git tag -s {tag} {source_sha}"]
    if tag_object.get("sha") != target.get("sha"):
        return [f"{tag} moved while it was being read"]
    errors = []
    if tag_ref.get("ref") != f"refs/tags/{tag}" or tag_object.get("tag") != tag:
        errors.append(f"the signed object is named {tag_object.get('tag')!r}, not {tag!r}")
    inner = tag_object.get("object") or {}
    if inner.get("type") != "commit" or inner.get("sha") != source_sha:
        errors.append(f"{tag} points at {inner.get('sha')!r}, not {source_sha}")
    verification = tag_object.get("verification") or {}
    if verification.get("verified") is not True:
        errors.append(f"{tag} signature is not verified ({verification.get('reason', 'unsigned')})")
    match = NOREPLY.match(((tag_object.get("tagger") or {}).get("email") or "").strip())
    if not match or match.group(1).casefold() != owner.casefold():
        errors.append(f"{tag} tagger is not {owner}'s GitHub noreply address")
    return errors


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag-ref-json", type=Path, required=True, help="gh api repos/<repo>/git/ref/tags/<tag>")
    parser.add_argument("--tag-object-json", type=Path, required=True, help="gh api repos/<repo>/git/tags/<sha>")
    parser.add_argument("--tag", required=True)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--owner", required=True)
    args = parser.parse_args()
    tag_object = json.loads(args.tag_object_json.read_text(encoding="utf-8")) if args.tag_object_json.is_file() else None
    errors = owner_tag_errors(
        tag_ref=json.loads(args.tag_ref_json.read_text(encoding="utf-8")),
        tag_object=tag_object,
        tag=args.tag,
        source_sha=args.source_sha,
        owner=args.owner,
    )
    if errors:
        raise SystemExit("FAIL_OWNER_TAG\n- " + "\n- ".join(errors))
    print(f"PASS_OWNER_TAG {args.tag} -> {args.source_sha}")


if __name__ == "__main__":
    main()
