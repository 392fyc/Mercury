# Git-safe pack

`git-safe` is optional. It gives a project one controlled entry for Git writes and adds a paragraph to `AGENTS.md` that sends
all Git writes through it. The [PR procedure](git-safe/docs/pr-procedure.md) has the daily steps and their conditions. This
page has the setup and what the scripts refuse beyond that.

| File in the pack | Use or read it |
|---|---|
| [git-safe.ps1](git-safe/scripts/git-safe.ps1) | For every Git write: `add`, `commit`, `push`, `sync`, `pull`, `merge`, `abort-sync`, `fast-forward`, `retire-worktree` |
| [guard.ps1](git-safe/scripts/guard.ps1) | For the checks: `mark-review`, `clear-review`, `status`, `pre-stage`, `pre-commit`, `pre-push`, `pre-merge`. `git-safe.ps1` calls it too |
| [pr-procedure.md](git-safe/docs/pr-procedure.md) | For every task branch and pull request |
| [argus-notes.md](git-safe/docs/argus-notes.md) | When an Argus run fails, or to check a statement about Argus |
| [worktree-audit.md](git-safe/docs/worktree-audit.md) | At closeout, handoff or session start: leftover worktrees, owner markers, `retire-worktree` |
| [worktree-audit-details.md](git-safe/docs/worktree-audit-details.md) | When an audit result surprises you or `retire-worktree` refuses |

Mercury uses the same scripts. Its `scripts/codex/` only forwards to them.

## Set it up

1. Select `git-safe` in `.mercury/config.json`, and set `params.integration_branch` if the trunk is not `master`.
2. [Install or apply](README.md#installation).
3. Add the `Open:` entry of the PR procedure to every pull request that is already open. The merge check requires it with or
   without the `kb` pack.

## Parameters

- `integration_branch` (default `master`): the branch that `sync` merges from origin and that `fast-forward` follows.
- `review_exempt_paths` (default none): directory prefixes such as `"tests/"`. Commits after a passing review that change only
  files under them need no new review. Step 1 of the PR procedure has the conditions and the files that are never exempt.
- `retained_task_dirs` (default none): the exact names of persistent tool directories directly under `.tmp/`, which the audit
  leaves alone.

## What the scripts refuse and remember

- **Repository.** The scripts act on the Git work tree that holds them. They refuse to run with an inherited `GIT_DIR`,
  `GIT_WORK_TREE`, `GIT_COMMON_DIR` or `GIT_INDEX_FILE`. For Git writes in another repository, follow the rule in the paragraph
  that this pack adds to `AGENTS.md`.
- **Protected branches.** `develop`, `main`, `master`, the integration branch and origin's default branch, when the clone
  records it, cannot be committed or pushed to.
- **Read-only roles** cannot call `git-safe.ps1`.
- **Review mark.** `mark-review` stores its snapshot as `mercury-review-passed` in the Git directory of the work tree, so it is
  never committed and is separate for each worktree. `status` shows whether there is one, and `clear-review` removes it.
- **Commit message.** `commit` takes exactly one of `-Message` and `-MessageFile`. It refuses a drive-relative path such as
  `C:msg.txt` and a file that is missing, blank or not valid UTF-8. A byte order mark is dropped.
- **Push.** After the first push, `push` without arguments works if the upstream is the branch of the same name. Refused at once:
  a remote without a refspec, a forced refspec (`+`), a pattern (`*`), and `--push-option`, `--repo`, `--receive-pack` or
  `--exec` without its value. A dry run then lists every remote ref that would change, also through `push.default` or
  `remote.<name>.push`. The push stops on a protected target, a forced update, a deletion, a rejected update or a refspec that
  matches no remote ref.
- **`pull`** refuses a branch that origin does not have. If the remote branch was rewritten, it leaves a merge as well. Review
  that merge before you conclude it.
- **`abort-sync`** compares the merge in progress with the commit and the write time of `MERGE_HEAD` that the script recorded. It
  leaves alone a merge that was started any other way, even one of the same commit redone by hand. A record from an older
  release holds only the commit and cannot tell those two apart.
- **Local files.** `sync`, `pull`, `merge` and `fast-forward` never replace a local file that Git does not track, ignored files
  included. They refuse and leave the branch where it was, also when a local file sits where a folder is needed or the reverse.

## Fast-forward the main checkout

`fast-forward` brings the main checkout, which people read while agents work in task worktrees, up to
`origin/<integration branch>`. It works only there, not in a linked worktree, only on the integration branch and only as a
fast-forward.

It refuses, without moving HEAD, on local commits, an operation in progress, arguments, and local changes that the update would
overwrite. It keeps the other local changes. It lists submodules whose recorded commit now differs, but does not update them. A
scheduler on the user's machine may run it. Mercury installs none.
