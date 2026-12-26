# Worktree and task directory inventory

Each task works in its own Git worktree, a separate checkout under `.worktrees/`, and may keep ignored files in
`.tmp/<task>/`. This page says how to list what is left over, when it may be removed and how. Read
[Worktree audit details](worktree-audit-details.md) when a result surprises you or a command refuses.

## List what is left

Run this read-only script from the project checkout at PR closeout and at handoff or session start:

```powershell
python -B .mercury/packs/git-safe/scripts/worktree_audit.py --with-prs
```

It needs Python 3.9 or newer. `--with-prs` looks up pull requests in the GitHub repository that `origin` names. It needs
an authenticated GitHub CLI and has a deadline. Without it, and for a lookup that was skipped or failed, the PR state is
unknown. `--json` prints machine-readable output.

The script lists the registered worktrees, the local branches that are not checked out and the directories directly
under `.tmp/`. Each gets one class:

| Class | What is in it | What you do |
|---|---|---|
| `KEEP` | Changes or ignored content, recent (under seven days) or unknown activity, an open pull request, unknown PR state, a lock, an uncertain owner or path, conflicting owner markers, or a detached HEAD (no named branch). | Keep it and report the reason. |
| `CONFIRM` | An old branch whose pull request was closed unmerged; an old branch without one that has unmerged commits or never advanced; an unmarked task directory; a marked one whose linked pull request was verified as merged online and whose worktrees are all unregistered. | Get the user's confirmation. The owner reviews a marked task directory. Nothing here is removed automatically. |
| `RETIRE-CANDIDATE` | A branch whose tip is contained in a merged pull request, which the output names. | Confirm the release, then [retire it](#retire-a-released-task). |
| `EXCLUDE` | The main checkout, protected branches, long-lived worktrees or ones outside `.worktrees/`, and reserved tool directories. | Leave it alone. |

- An old branch with no pull request, a tip that differs from its recorded creation commit and no commits ahead of the
  locally recorded `origin/<integration branch>` is also `CONFIRM`. Verify each one with the project's targeted cleanup
  procedure. This finding does not qualify it for `retire-worktree`.
- A merged pull request that contains the tip counts before the activity: a branch merged today can be a
  `RETIRE-CANDIDATE`. It still needs the owner's release and all checks below.
- Several worktrees for one Issue are flagged as a hint for the owner. The flag does not block a named-branch checkout
  whose own pull request is merged and that passes the other checks.

## Retire a released task

Only the authorized integrating agent retires work, through the retirement entry of the project it works in. All of
these must hold:

1. **Merged.** The branch tip equals, or is an ancestor of, the head commit of a merged pull request
   (`gh pr list --state merged --head <branch> --json headRefOid`, then
   `git merge-base --is-ancestor <tip> <headRefOid>`). That pull request comes from the same repository and went into the
   integration branch or the default branch that GitHub verifies. This also covers squash and rebase merges. Commits
   added after that head are not covered, so a branch that has them is kept.
2. **Clean.** The path is a registered, unlocked worktree root (`git worktree list --porcelain`) directly under
   `.worktrees/` that checks out exactly that branch. `git status --porcelain --ignored` shows no staged, unstaged or
   untracked files, and no ignored files other than regenerable caches (`__pycache__/`, `.pytest_cache/`, `*.pyc`). Plain
   `git worktree remove` also deletes ignored files such as `.handoff/`, `.tmp/` or a local `.env`, which `git status`
   alone does not show. Also not clean:
   - a worktree where `git status` fails, because its state is unknown;
   - an index with any `assume-unchanged` or `skip-worktree` entry (`git ls-files -v`), because these flags can hide
     edits from `git status`;
   - a file in the directory of a submodule that is not checked out, because `git status` does not report it;
   - an untracked or changed symlink, a junction or another reparse point.
3. **Not protected.** The branch is none of `main`, `master`, `develop`, the integration branch, the default branch that
   GitHub verifies and the branch that the local `origin/HEAD` names, even if the last two differ. Never rely on remote
   branch protection to stop a deletion.
4. **Released.** The current users released the exact checkout and branch tip, and required ignored evidence was
   preserved. An open pull request, a Git lock or known use by another session blocks retirement. A Paseo agent whose
   working directory (cwd) matches the checkout is evidence of possible use. A session may also work there from another
   directory through an absolute path.

Leave the target worktree first. Then run from the main checkout:

```powershell
powershell -ExecutionPolicy Bypass -File .mercury/packs/git-safe/scripts/git-safe.ps1 retire-worktree <branch> <full-head> <merged-pr> -WorktreePath <absolute-path>
```

- Omit `-WorktreePath` only when the branch has no registered checkout.
- To preview without writing, run the audit in the root of the main checkout with
  `--released <branch> <full-head> <merged-pr>`, and add `--released-path <absolute-path>` when the branch still has a
  registered checkout. The preview succeeds only for an eligible release.
- The command removes the worktree without force and deletes the local branch only at exactly that tip. It never deletes
  remote branches or task temporary directories.
- If GitHub cannot confirm the default branch, the command keeps everything. It also keeps a worktree with submodule
  repository data, for the project's verified, separately scoped submodule procedure.
- Keep the checkout and branch released until the command ends. Its last check and the removal are separate steps, so a
  concurrent writer could still add ignored content or move the tip in between. An agent with new work waits for
  retirement to finish before it reuses that checkout or branch name.
- When it refuses, keep the work and report the reason.

## Task directory ownership

When you create a task's ignored `.tmp/<task>/`, write an `owner.json` beside its evidence:

```json
{"schema_version": 1, "issue": "owner/repository#123", "pr": 456, "worktrees": ["feature-checkout"]}
```

- `issue`: the fully qualified Issue.
- `pr`: optional, a pull request number in the same repository.
- `worktrees`: the task's registered directories directly under `.worktrees/`, all of them if the Issue has parallel
  deliveries. Omit it for a task without a checkout.

The marker records who the directory belongs to. It is no clearance to delete. Add one to an existing directory only
when records establish its owner. The audit only lists `.tmp/` directories. It never edits markers or infers an owner
from a directory name. Only the owner cleans a directory up, under the project's cleanup rules.

`.tmp/msg/` is always excluded. A project lists other long-lived tool directories by exact name in
`params.retained_task_dirs` of `.mercury/config.json`: direct child names of letters, digits, `_`, `.` and `-`, starting
with a letter, digit or `_`, with no trailing dot.
