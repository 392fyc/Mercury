# Worktree audit details

Read this when the [audit](worktree-audit.md) puts something in a class you did not expect, when `retire-worktree`
refuses, or when you maintain the scripts.

## When `retire-worktree` refuses

Keep the work. The message names the pending operation, the interpreter command, its exit code when available, and a
reason. It leaves out raw output and local paths. For the details, run the read-only preview from
[Retire a released task](worktree-audit.md#retire-a-released-task). If the worktree was already removed, check the
remaining branch without `--released-path` or `--caller-path`.

| Exit code | Meaning |
|---|---|
| 1 | The item is not eligible. |
| 2 | Invalid arguments, a mismatched release target, or a known inventory failure, such as a branch or worktree that changed during the PR lookup. |
| 9009 on Windows | It can indicate a Store alias in place of a working Python interpreter. |

Unknown failures get a generic message. The entry runs `python` on Windows. Elsewhere it prefers `python3` and uses
`python` only if `python3` is absent. A failed check stops retirement and is not retried with another interpreter.

## How the branch is deleted

The command uses ordinary branch deletion. If Git refuses only because the branch is not fully merged, as after a squash
or rebase merge, the command deletes it right away with `git update-ref -d`. Git compares the tip in that same step, so
a branch that gained a commit is kept. The branch's configuration is removed too. Any other refusal, such as a worktree
that is rebasing or bisecting the branch, keeps the branch.

## Links and file names

- A symlink is accepted only if Git tracks it as a symlink, its target matches the indexed target and the worktree
  passes the normal clean-tree checks. The audit does not descend through it.
- Untracked or changed symlinks, junctions and other reparse points (special Windows filesystem entries) block
  retirement.
- On a case-insensitive file system, a path may differ from the index only in letter case or Unicode canonical form
  (macOS may store a decomposed name). It is accepted when exactly one index entry matches it that way and both
  spellings name the same directory entry: at each differing component the index spelling is not listed as an entry of
  its own (a hard link would be) and resolves, without following the final link, to the same object.
- If `.worktrees/` itself is a link or junction, the inventory marks it and the checkouts beneath it as `KEEP` without
  inspecting them, and still lists the rest. The exact release check refuses while the root is linked.
- If `.tmp/` is linked, is not a regular directory or cannot be inspected, the inventory reports one `KEEP` entry for it
  and still lists worktrees and branches. The exact release check refuses, because it cannot verify ownership.
- Marker files are read only from ordinary directories. Links and reparse points are skipped.

## How pull requests are looked up

- `origin` may also be a GitHub SSH URL over port 443 (`ssh://git@ssh.github.com:443/<owner>/<repo>`, with or without
  `.git`).
- Branches come first, in GitHub GraphQL batches of up to 25 names. Each branch needs one complete page (up to 25 pull
  requests) with verified repository and branch details. An incomplete or failed result is unknown for the affected
  branches and does not invalidate the others.
- Same-named pull requests from another head repository are left out. If a verified page holds only those, the branch
  has no same-repository pull request.
- If GitHub cannot confirm the default branch, only pull requests into the integration branch count for
  `RETIRE-CANDIDATE`.
- A task directory's linked pull request is looked up last, in the remaining time, and only if none of the worktrees in
  its marker is still registered. Offline or with an unknown PR state, a marked directory stays `KEEP`.
- The exact release check looks up only its own branch and requires a complete result.

## Activity and commit counts

- Activity fields name the source of each timestamp. Directory timestamps alone do not establish inactivity.
- The ahead count compares with the locally recorded integration branch and can be positive after a squash merge.
  Retirement requires a merged pull request record, whatever the count.
- A detached checkout with changes gets a flag of its own.
