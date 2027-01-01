# Branch hygiene

Lossless burn-down of stale branches, census of 2026-10-11 against `main`.
31 non-default branches were classified; 1 with an open pull request
is kept and not listed.

| List | Mode | Branches |
| --- | --- | --- |
| `W1_DELETE_MERGED_20261011.tsv` | delete | 27 |
| `W3_ARCHIVE_EVOLVED_20261011.tsv` | archive | 1 |
| `W4_ARCHIVE_NEVER_LANDED_20261011.tsv` | archive | 2 |

Run a list with **Actions → Branch hygiene (lossless) → Run workflow**:
first with `execute` off (dry run), then on.
`scripts/branch_hygiene_delete.py` re-checks every branch at run time and
skips it unless its head is still the census SHA, it is not protected and
has no open pull request, and:

- `delete`: every commit is on `main`, or a merged pull request has this
  exact head (the commits stay reachable as `refs/pull/<n>/head`);
- `archive`: the head is first tagged `archive/<branch>` and the tag is
  read back.

Restore any branch with the command in the run's receipt:
`git push origin <sha>:refs/heads/<branch>` (for archived ones the tag
also works: `git push origin archive/<branch>:refs/heads/<branch>`).

Run `W4_ARCHIVE_NEVER_LANDED` only after its branches are reviewed for
unlanded fixes.

## W15 census, 2027-01-01

Every live branch was classified against `main` 806c75f5.

| List | Mode | Branches |
| --- | --- | --- |
| `W15_DELETE_MERGED_20270101.tsv` | delete | 86 |
| `W15_ARCHIVE_EVOLVED_20270101.tsv` | archive | 19 |

- Delete: every commit is on `main`, or a PR merged into `main` has this exact head.
- Archive: the branch's PR was closed, or the branch moved after its merge. Every file it
  touched still exists on `main`, or its content does. Differing edits stay on the archive tag.

Not listed:

- 2 branches with a commit in the last 7 days.
- 5 branches that need a review first. Two are the `W4_ARCHIVE_NEVER_LANDED_20261011.tsv` rows. Two
  (`research/n21-...` and `research/n34-...`) hold the K2 stress test that #160 merged into the N21
  branch after #154 had already merged, so it never reached `main`. The fifth is
  `code-purple/jade-focus-math-release-mpl-20261019`.

A dry run on 2027-01-01 found every row eligible (86/86 and 19/19 lossless).
