## Controlled Git entry

Write to Git only through `powershell -ExecutionPolicy Bypass -File .mercury/packs/git-safe/scripts/git-safe.ps1 <action>`.
Raw `git push`, `git merge` and similar writes are not this project's route, even where a host would allow them.

- `add <files>`: explicit files only, with paths relative to the work tree's root.
- `commit -Message "<message>"`, or `commit -MessageFile <file>` for several lines.
- `push`: the first push names the remote and branch, `push -u origin <branch>`.
- `sync`: merge `origin/<integration branch>` into the task branch without committing. Resolve, stage with `add`, review,
  then conclude with `commit`.
- `pull`: take in commits that reached `origin/<same branch>` without passing through this worktree. It fast-forwards or,
  when both sides have commits, leaves a merge to conclude like `sync`.
- `merge <branch>` or `merge origin/<branch>`: merge another task branch, concluded like `sync`. It also takes
  `origin/<default branch>` when that is not the integration branch.
- `abort-sync`: abandon a merge that `sync`, `pull` or `merge` left.
- `fast-forward`: bring the main checkout, where agents make no task changes, up to `origin/<integration branch>`. It works
  only on that branch, only as a fast-forward, and never overwrites local changes.
- `retire-worktree`: from the main checkout, for exact released worktrees or branches whose pull request is merged.

Rules for using them:

- The scripts act on the work tree that holds them, never on the caller's current directory. Call the copy inside the task
  worktree you are working in.
- Before `commit`, stage the intended files, inspect the staged diff, run the required checks, then run
  `guard.ps1 mark-review` from the same directory. Changed staged content needs a fresh mark. The mark is a snapshot, not
  review evidence. Local commits may precede the independent review, but before `push` that review must cover the complete
  `base..head` being pushed.
- Name task branches `<type>/<purpose>[-<team>][-<agent>]`, for example `feature/TASK-7`. `develop`, `main`, `master`, the
  integration branch and the remote's default branch (when the clone records `origin/HEAD`) are protected. The integration
  branch is `params.integration_branch` in `.mercury/config.json`. `guard.ps1 pre-merge` also accepts a pull request into
  the repository's default branch.
- Follow `.mercury/packs/git-safe/docs/worktree-audit.md` for the arguments of `retire-worktree`, for recording the owner of
  a new `.tmp/<task>/`, and for auditing leftovers at closeout, handoff and session start.
- For authorized Git writes in another repository, start a session in its task worktree (for example with Paseo) and use its
  controlled entry, or the one named by the authorized `linked_repos` Rules. Codex keeps its startup restrictions when it
  changes directories, and user and administrator rules apply there too. The entry must protect branches, stage explicit
  files only and require independent review before push. If none does, preserve the staged changes and report the blocker.
  The target can install `git-safe` with authorization.
- Pull requests follow `.mercury/packs/git-safe/docs/pr-procedure.md`: who integrates which pull request, independent
  review, CI, one Argus review of the final head, and merge once every gate holds. Subagents never merge. Never resolve
  review threads yourself except as its step 3 allows, never use `--admin` or auto-merge, and stop to ask the user in the
  cases that document lists.
