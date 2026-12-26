<!-- Intentionally in English: branch names, git commands and file paths are English. -->

# Worktree Workflow

Each task that changes files works in its own Git worktree (a separate checkout of this repository) on one named
branch. Agents that work at the same time therefore never need to switch branches, and they must not. Each worktree
branch becomes its own pull request into `master`. Read-only checks need no worktree.

Committing, pushing and merging are in [git-flow.md](git-flow.md). It also maps the script paths in the pack documents
to this repository's paths.

## Start a task

Only the integrating agent creates or changes Git worktrees. Before it dispatches work:

1. Look for an existing worktree of the task and reuse the recorded path. One delivery of an Issue has one worktree and
   one named branch, which hold its code and its knowledge-base (KB) changes.
2. In the main checkout, which is on `master`, create the worktree and the branch:

   ```bash
   REPO_ROOT=$(git rev-parse --show-toplevel)
   git worktree add "${REPO_ROOT}/.worktrees/${TASK_ID}" -b "${TASK_BRANCH}"
   ```

   For example `.worktrees/247-worktree-per-task` with branch `feature/247-worktree-per-task`.
3. When you create an ignored `.tmp/<task>/`, record the Issue and the worktree in its `owner.json`
   (`packs/git-safe/docs/worktree-audit.md`, "Task directory ownership").
4. In the dispatch message, name the absolute worktree path, the writable paths and the required checks. Assign disjoint
   paths to authors who share the tree. Tell the executor to `cd` to that path before any command or file operation and
   to hand back checks that need staging.

Task worktrees live only in `.worktrees/` inside the repository. Git ignores that directory, and worktrees must not be
committed. Do not create one outside the repository, for example in a sibling directory `Mercury-<short>`: the audit, the
cleanup script and `.gitignore` all assume the in-repo location.

Special cases:

- **Parallel delivery.** One that genuinely needs another tree uses a named `<type>/<purpose>-<team>-<agent>` branch with
  a recorded owner and reason.
- **Read-only checks.** Use a detached worktree (no branch) only for these, and remove it when finished.
- **Replacing a draft tree.** Reconcile and preserve its work, then retire it in the same turn under the cleanup rules
  below.
- **`.worktrees/lanes/`.** The audit and the cleanup script's auto-discovery skip existing worktrees there. The
  integrating agent handles one explicitly, under the same cleanup rules.

## Work in a task worktree

- Enter the worktree before running commands, and make task changes only there. Run tests and checks there too, instead
  of creating another worktree.
- An executor without the integration and Git writes role changes only files, within
  [Dev Agent Git Permissions](git-flow.md#dev-agent-git-permissions). It hands back checks that need staging. The
  integrating agent stages the work and runs them on the real index.
- Write KB drafts next to the code on the same branch, in your assigned paths, or hand the integrating agent a patch
  under `.tmp/<task>/`.
- Short-lived executors and read-only reviewers report only in their final reply to their creator. Long-lived peers send
  work instructions and reports directly, in the YAML format of `packs/paseo/docs/mercury-dispatch.md`.
- Long-lived Paseo peers share the main checkout's Paseo workspace for all tasks. The user creates them with the
  template `packs/paseo/docs/peer-start-prompt.md`.

## paseo.json

`paseo.json` at the repository root is Paseo's project configuration. Mercury uses only its `metadataGeneration`
instructions. They make Paseo draft branch names, commit messages and pull request text in the form that the PR
procedure ("Branch name") and [Commit Format](git-flow.md#commit-format) prescribe. `worktree.setup` and
`worktree.teardown` are empty, because the integrating agent creates task worktrees through Git. Paseo reads the
committed version of this file on the base branch, so a change takes effect once it is in the base branch Paseo uses.

## Cleanup after merge and abandoned work

Worktrees, local branches and remote branches must not pile up after the work is finished.

**After the pull request is merged, the integrating agent retires the released task without asking again.** Every
condition in `packs/git-safe/docs/worktree-audit.md`, "Retire a released task", must hold: merged, clean, not protected,
released. In Mercury, also check for plugin leftovers such as `.superpowers/` and nested package checkouts such as
`.pi/git/`. Neither is an exempt cache. Preserve required evidence and verify ownership before cleanup.

Leave the task worktree, then run the audit and the retirement from the main checkout:

```bash
python -B packs/git-safe/scripts/worktree_audit.py --with-prs
powershell -File scripts/codex/git-safe.ps1 retire-worktree "${TASK_BRANCH}" "${RELEASED_TIP}" "${MERGED_PR}" -WorktreePath "${WORKTREE_PATH}"
```

- If any condition fails, keep the worktree and the branch and report why.
- `bash scripts/worktree-reaper.sh --dry-run` runs the same audit with the PR lookups. It tries `python3` first, then
  `python`, and needs Python 3.9 or newer. Its old `--prune` option refuses and deletes nothing.
- If Windows reports `Permission denied` when removing the directory, look for the worktree path in process command lines
  using `Win32_Process`. Wait within a deadline or notify the owner of the process. Do not kill another agent's process.

**`--force`.** The general rule: do not run `git worktree remove --force` by hand, least of all for a worktree whose
check failed. The only exception for an agent is [abandoned work](#abandoned-without-merging), when the user confirms the
removal and also confirms discarding its uncommitted content. The cleanup script below decides by itself about its single
forced removal of a verified submodule worktree.

### Targeted cleanup script

`retire-worktree` needs a merged pull request and keeps worktrees with submodule data. Use this script for a released,
verified submodule worktree, and for an old branch that the audit lists as `CONFIRM` because `origin/master` already
contains its commits. Verify each such branch on its own.

For an individually verified branch covered only by base ancestry, use the project's
targeted cleanup procedure, `scripts/cleanup-worktree-branch.sh <branch> master` in Mercury.
The targeted script verifies the merge and branch protection before removal,
then reads the remote back. GitHub's automatic head-branch deletion handles the
remote branch. Handle a surviving remote branch through the procedure below.

The script takes a branch as proven merged by a merged pull request from the same repository that contains the branch
tip, or in the second way below. It does not check which branch that pull request went into, and for the second way it
also accepts the local `master`. Before you run it, verify the merge into `master` on GitHub, or the ancestry in
`origin/master`, yourself.

- The branch has at least one commit of its own (evidence: its tip differs from the
  commit recorded by the oldest entry of its reflog, i.e. where it was created; no
  reflog means no evidence) **and** all of it is already in the base
  branch (`git merge-base --is-ancestor <tip> origin/master`).

Being an ancestor of the base branch alone proves nothing: a branch that was
just cut from `master` and has no commit of its own is also an ancestor of
`master`, and deleting it would destroy a task that has only just started.
A branch with no own commit and no merged PR is therefore never removed
automatically. The audit lists a recent one as `KEEP` and an old one as `CONFIRM`.

**Worktree with checked-out submodules: the one exception to "never `--force`"
(Issue #670).** Once a submodule was checked out inside a task worktree, git refuses
a plain `git worktree remove` ("working trees containing submodules cannot be moved
or removed"), because the submodule repositories live under `<git-dir>/modules` of
that worktree. The targeted branch cleanup script uses a single `git worktree remove --force` for
such a worktree, and only when **all** of these hold:

1. The worktree passes every check above (registered root, merge proven, no staged,
   unstaged or untracked content, no ignored files other than regenerable caches).
2. Every **checked-out** submodule, recursively, is verified. "Checked out" means
   `<submodule path>/.git` exists; the `git submodule status` prefix alone is not trusted,
   because a submodule shown as `-` can still hold files. For each one:
   - the status prefix is a space, i.e. the checked-out commit equals the commit the
     superproject records (`+` differs, `U` is a conflict, and `-` on a checked-out
     submodule means "checked out but not active", which cannot be verified and blocks);
   - the path is its own repository root (`git rev-parse --show-toplevel`), so the check
     cannot silently run against the superproject;
   - `git -C <submodule> status --porcelain --ignored=matching` shows nothing except
     regenerable caches;
   - the same applies to the submodules inside it. A submodule that is not checked out
     (no `.git`) is skipped.
3. Then exactly one `git worktree remove --force` runs (no retry, no `rm -rf`), followed
   by the usual branch delete and remote read-back.

`git submodule deinit` is deliberately **not** run. `submodule init` and `deinit` write
`submodule.<name>.url` into the config shared by all worktrees
(`$GIT_COMMON_DIR/config`), so a deinit in a task worktree also unregisters the
submodules of the main checkout (verified with git 2.43: afterwards the main checkout's
`git submodule status` shows `-`). A plain force removal deletes only the task worktree
directory and its own `<common-dir>/worktrees/<name>/` data; the main checkout's url,
status and files stay intact.

Limits: only the checked-out commit is compared with the recorded one. Commits that
exist only on other local branches inside a submodule are **not** examined and are lost
with the force removal; push such work from the submodule before cleaning up. A worktree
that has `<git-dir>/modules` but no checked-out submodule also takes this force path
(that leftover repository data is removed with it). The `--force` rm-rf fallback of
`cleanup-worktree-branch.sh` refuses any worktree whose index holds a gitlink with a
checked-out `.git` below it.

If any condition fails, the worktree and the branch are kept: `cleanup-worktree-branch.sh`
prints the reason and exits 1. The guarded retirement entry preserves worktrees with submodule repository data.
Use the targeted procedure above for verified, released submodule worktrees.
`--dry-run` prints only the `remove --force` command. A worktree without a checked-out
submodule and without `<git-dir>/modules` keeps the plain, never-forced removal. The
decision "which worktrees are forced" lives in the scripts, not in agent judgement: do
not run `--force` by hand for a worktree whose check failed.

**Dirty worktree or merge cannot be verified: delete nothing.** Report the
path, the branch and what is uncommitted or unverified. `--force` does not
override this: `cleanup-worktree-branch.sh --force` exists only to retry on
Windows file locks and still skips a dirty or unverifiable worktree. Its `rm -rf`
fallback runs only for a registered, verified-clean worktree root whose plain remove
failed, and never under `.worktrees/lanes`. An explicit `--worktree-path` must be such
a root and must check out the given branch, otherwise the script exits 1 and deletes
nothing.

### Abandoned without merging

List first, delete only after the user confirms. Report branch, tip commit, number of commits not in the base branch,
remote branch and PR state. After the user confirms, remove them in this order. This is one of the
few writes that [run Git directly](git-flow.md#git-writes-without-a-guarded-action):

```bash
git worktree remove "${WORKTREE_PATH}"        # add --force only if the user also confirms discarding uncommitted content
git branch -D "${TASK_BRANCH}"
# Remote: read the branch back first and compare with the tip commit you listed for the user
gh api "repos/<owner>/<repo>/git/ref/heads/${TASK_BRANCH}" --jq .object.sha
# Only if that SHA equals the confirmed tip commit (otherwise stop; someone pushed since):
gh api -X DELETE "repos/<owner>/<repo>/git/refs/heads/${TASK_BRANCH}"   # not a bare git push
git fetch --prune origin
```

Never delete `main`, `master`, `develop` or the default branch this way.

## Merge order

Merge pull requests that depend on each other in dependency order. When one conflicts with `master`, use `sync` as the PR
procedure describes in "Bring in other commits".
