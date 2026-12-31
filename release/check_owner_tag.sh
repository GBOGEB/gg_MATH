#!/usr/bin/env bash
# Read the release tag from GitHub, verify the owner's signature on it, and make
# sure no release exists for it yet. Read-only. Used by release-infrastructure-v1.yml.
# Needs GH_TOKEN, GITHUB_REPOSITORY, GITHUB_REPOSITORY_OWNER, RELEASE_TAG, SOURCE_SHA.
set -euo pipefail
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT

gh api "repos/$GITHUB_REPOSITORY/git/ref/tags/$RELEASE_TAG" > "$work/ref.json"
if [ "$(jq -r .object.type "$work/ref.json")" = "tag" ]; then
  gh api "repos/$GITHUB_REPOSITORY/git/tags/$(jq -r .object.sha "$work/ref.json")" > "$work/object.json"
fi
python release/owner_tag.py --tag-ref-json "$work/ref.json" --tag-object-json "$work/object.json" \
  --tag "$RELEASE_TAG" --source-sha "$SOURCE_SHA" --owner "$GITHUB_REPOSITORY_OWNER"

# The list includes drafts; the by-tag endpoint does not.
gh api --paginate "repos/$GITHUB_REPOSITORY/releases?per_page=100" --jq '.[].tag_name' > "$work/releases.txt"
if grep -Fxq -- "$RELEASE_TAG" "$work/releases.txt"; then
  echo "a GitHub Release for $RELEASE_TAG already exists; refusing to publish it twice" >&2
  exit 1
fi
