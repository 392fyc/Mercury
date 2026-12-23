# Worktree and task directory inventory

Run this read-only script at PR closeout and at handoff or session start. From the project checkout, run
`python -B .mercury/packs/git-safe/scripts/worktree_audit.py`. Mercury itself uses
`python -B packs/git-safe/scripts/worktree_audit.py`. It locates the main checkout through Git and includes its
registered task worktrees, otherwise unchecked-out local branches, and direct task directories under `.tmp/`.
Use Python 3.9 or newer. Add `--with-prs` to read PRs from the GitHub repository identified by `origin`
with an authenticated GitHub CLI. GitHub SSH URLs over port 443 (`ssh://git@ssh.github.com:443/<owner>/<repo>`,
with or without `.git`) are also recognized. Use `--json` for machine-readable output. PR lookups have a deadline.
The inventory looks up branches first, in GitHub GraphQL batches of up to 25 branch names. Each branch needs
one complete page (up to 25 PRs) with verified repository and branch details. Same-named PRs from a different
head repository are omitted before classification. If all PRs in a verified page are from forks, the branch has
no same-repository PR. An incomplete or failed result is unknown for the affected branches; it does not invalidate
other verified results. The audit only looks up
a task directory's linked PR if none of its listed worktrees is still registered, using the remaining lookup time.
Skipped or unavailable lookups are reported as unknown. The exact release check still looks up just its
specified branch and requires a complete PR result.

- **Keep and report.** Keep work with changes or retained ignored content, recent or unknown activity, an open PR,
  a lock, or an uncertain owner or path. The audit and guarded retirement keep worktrees with any
  `assume-unchanged` or `skip-worktree` index entries: these flags can hide changes from `git status`.
  A symlink is eligible only if Git tracks it as a symlink, its target matches the indexed target, and the
  worktree passes the normal clean-tree checks. The audit does not descend through the link. On a case-insensitive
  file system, a path that differs from the index only in letter case or Unicode canonical form (as macOS
  may store a decomposed name) is accepted when exactly one index entry
  matches it that way and both spellings name the same directory entry: at each differing component the
  index spelling is not listed as an entry of its own (a hard link would be) and resolves, without following
  the final link, to the same object. Untracked or
  changed symlinks and junctions or other reparse points (special Windows filesystem entries) block retirement.
  If `.worktrees/` itself is a link or junction, the inventory marks it and the registered checkouts beneath
  it as `KEEP` without inspecting those checkouts. The rest of the inventory is still listed, and the exact
  release check refuses retirement while the root is linked.
  Conflicting owner markers and detached HEAD (no named branch) block
  retirement; detached checkouts with changes are also flagged. The multiple-worktrees-for-one-Issue flag is a hint
  for the owner, not a blocker for a named-branch checkout whose own PR is merged and that passes the other checks.
  Activity fields identify the source of each timestamp. Directory timestamps alone do not
  establish inactivity. The ahead count compares against the locally recorded integration ref and can be positive
  after a squash merge. Guarded retirement requires a merged PR record, independent of the count.
- **Needs user confirmation.** Old closed unmerged PRs, old branches without a PR that have unmerged commits
  or were cut but never advanced, and unmarked task directories can be listed for confirmation. For an old
  branch with no PR, a recorded creation commit different from its current tip, and no commits ahead of the
  locally recorded `origin/<integration>` branch, `CONFIRM` points to the project's targeted cleanup
  procedure for individual verification. That finding does not qualify the branch for `retire-worktree`.
  A marked task directory is `CONFIRM` when an online lookup verifies its linked PR was merged and none of
  the worktrees in its marker is still registered. Without that evidence (including offline or unknown PR
  state), it stays `KEEP`.
  Nothing in this class is automatically removed.
- **Retirement candidate.** The audit lists structurally eligible items as `RETIRE-CANDIDATE` and names the merged
  PR. The item still needs release confirmation. At closeout, the integrator supplies the exact branch,
  full commit ID, merged PR number
  and registered worktree path after confirming the current users released it and preserving required ignored
  evidence. A Git lock or known use by another session blocks retirement. A Paseo cwd match is evidence of
  possible use. A session may also work from another cwd through an absolute path.
- **Excluded.** The inventory lists the main checkout, protected branches, long-lived or out-of-scope worktrees,
  and reserved tool directories as `EXCLUDE`. Protected names include `main`, `master`, `develop`, the
  integration branch, the GitHub-verified default branch and the branch named by local `origin/HEAD`,
  even if the last two differ.

From the main checkout, the authorized integrator uses the controlled entry for each exact released task:

```powershell
powershell -File .mercury/packs/git-safe/scripts/git-safe.ps1 retire-worktree <branch> <full-head> <merged-pr> -WorktreePath <absolute-path>
```

Omit `-WorktreePath` only when the branch has no registered checkout. The command verifies an exact merged
same-repository PR targeting the integration branch or the default branch verified by GitHub. If GitHub
cannot confirm the default branch, the command keeps everything; the read-only audit then considers only
PRs into the integration branch for `RETIRE-CANDIDATE`. The protected names above cannot be retired.
The command also verifies the local tip and clean, registered,
unlocked paths in the task worktree root. It uses non-force worktree removal and ordinary branch deletion.
If Git refuses ordinary branch deletion only because the branch is not fully merged, as after a squash or rebase
merge, it repeats the exact merge check. Git then compares the tip and deletes the branch in one step
(`git update-ref -d`), so a branch that gained a commit is kept; the branch's configuration is removed too. Any other
refusal, such as a worktree that is rebasing or bisecting the branch, keeps the branch. The command keeps worktrees with submodule repository data for the
project's verified, separately scoped submodule procedure. The retirement command never deletes remote branches
or task temporary directories. The audit only lists `.tmp/` directories; their owners follow the project's
cleanup rules.

The guarded entry resolves `python` on Windows. Elsewhere it prefers `python3` and uses `python` only if
`python3` is absent. A failed check stops retirement without retrying another interpreter. The diagnostic
identifies the pending operation, command name and native exit code when available. On Windows, exit
9009 can indicate a Store alias in place of a working Python interpreter. For exit 2, the audit distinguishes
invalid arguments, a mismatched release target, and known inventory failures such as a branch or worktree
changing during the PR lookup. Unknown failures use a generic diagnostic. The diagnostic omits raw output
and local paths. For a refusal, use the read-only preview below to inspect the details locally. If the
worktree was already removed, check the remaining branch without `--released-path` or `--caller-path`.

Leave the target worktree before invoking retirement. Its released checkout and branch must stay released
until the command ends. Git's final commands follow the checks in separate operations, so a concurrent writer
could still add ignored content or move the tip between the last check and removal. An agent with new work
must wait for retirement to finish before it reuses that checkout or branch name.

To preview the exact release without writing, pass `--released <branch> <full-head> <merged-pr>` to the
audit, with `--released-path <absolute-path>` when the branch still has a registered checkout.
The preview succeeds only for an eligible release.

## Task directory ownership

When creating a task's ignored `.tmp/<task>/`, the task owner writes an `owner.json` beside its evidence:

```json
{"schema_version": 1, "issue": "owner/repository#123", "pr": 456, "worktrees": ["feature-checkout"]}
```

Set `issue` to the fully qualified Issue. `pr` is an optional PR number in the same repository.
`worktrees` names the task's registered directories directly under `.worktrees/`. Omit it for tasks with
no checkout. Record all paths if an Issue has parallel deliveries. The marker records attribution and
supplies no clearance to delete.
Only add a marker to a pre-existing task directory when records establish its owner. This audit never edits
the markers or infers ownership from a directory name.

The script lists `.tmp/msg/` as excluded and leaves its contents alone. Projects list other long-lived tool directories by exact name under
`params.retained_task_dirs` in `.mercury/config.json`. Use direct child names with letters, digits, underscore,
dot or hyphen, starting with a letter, digit or underscore, with no trailing dot. The script reads marker files
only from ordinary directories and skips links and reparse points. If `.tmp/` itself is linked, not a
regular directory, or otherwise not inspectable, the inventory reports one `KEEP` entry for `.tmp/` and still
lists Git worktrees and branches. The exact release check refuses in that case because it cannot verify
ownership. Downstream agents use the audit and their authorized retirement entry in their own project.
