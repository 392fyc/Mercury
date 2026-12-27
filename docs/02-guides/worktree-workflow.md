<!-- Intentionally in English: branch names, git commands and file paths are English. -->

# Worktree Workflow

Work that changes files is done in a Git worktree (a separate checkout of this repository) on one named branch, which
becomes one pull request into `master`. All steps of that pull request share the worktree, whoever does them. Agents
that work at the same time therefore never need to switch branches, and they must not. Read-only work needs no worktree.

Committing, pushing and merging are in [git-flow.md](git-flow.md). It also maps the script paths in the pack documents
to this repository's paths.

## Start a task

Only the integrating agent creates or changes Git worktrees. Before it dispatches work:

1. Look for an existing worktree of the same pull request and reuse the recorded path. Each pull request has its own
   worktree and named branch, which hold its code and its knowledge-base (KB) changes, also when one Issue takes several
   pull requests. A team works on one at a time (`packs/paseo/docs/mercury-dispatch.md`, "One unit at a time").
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
committed. Do not create one outside the repository, for example in a sibling directory `Mercury-<short>`: the audit and
`.gitignore` assume the in-repo location.

Special cases:

- **Parallel units.** When the user or an approved plan lets two units run at once, one that needs another tree uses a
  named `<type>/<purpose>-<team>-<agent>` branch with a recorded owner and reason.
- **Read-only checks.** Use a detached worktree (no branch) only for these, and remove it when finished.
- **Replacing a draft tree.** Reconcile and preserve its work, then retire it in the same turn under the cleanup rules
  below.
- **`.worktrees/lanes/`.** The audit skips existing worktrees there. The integrating agent handles one explicitly, under
  the same cleanup rules.

## Work in a task worktree

- Enter the worktree before running commands, and make task changes only there. Run tests and checks there too, instead
  of creating another worktree.
- An executor without the integration and Git writes role changes only files, within
  [Dev Agent Git Permissions](git-flow.md#dev-agent-git-permissions). It hands back checks that need staging. The
  integrating agent stages the work and runs them on the real index.
- Write KB drafts next to the code on the same branch, in your assigned paths, or hand the integrating agent a patch
  under `.tmp/<task>/`.
- Short-lived executors and read-only reviewers report only in their final reply to their creator. Long-lived peers send
  work instructions and reports to each other directly, as `packs/paseo/docs/mercury-dispatch.md` describes.
- Long-lived Paseo peers share the main checkout's Paseo workspace for all tasks. They start from the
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
- If Windows reports `Permission denied` when removing the directory, look for the worktree path in process command lines
  using `Win32_Process`. Wait within a deadline or notify the owner of the process. Do not kill another agent's process.

**`--force`.** Do not run `git worktree remove --force` by hand, least of all for a worktree whose check failed. There are
only two exceptions: a worktree with [verified submodules](#cases-that-retire-worktree-does-not-take), and
[abandoned work](#abandoned-without-merging) when the user confirms the removal and also confirms discarding its
uncommitted content.

### Cases that `retire-worktree` does not take

`retire-worktree` needs a merged pull request and keeps a worktree with submodule data. In the two cases below, the integrating
agent removes a released task by hand, from the main checkout, after `git fetch --prune origin`. "Clean", "Not protected" and
"Released" of "Retire a released task" apply in full. If a check fails or cannot be made, delete nothing. Report the path, the
branch and what is uncommitted or unverified.

**No merged pull request, but `origin/master` already contains the branch.** The audit lists an old one as `CONFIRM`. Both must
hold:

- `git merge-base --is-ancestor <tip> origin/master` exits 0.
- The branch has a commit of its own: its tip differs from the commit in the oldest entry of its reflog, where it was created.
  Without a reflog there is no proof. Containment alone proves nothing: a branch just cut from `master` is contained too, and
  deleting it would destroy a task that has only just started.

Then run `git worktree remove <path>` and `git branch -d <branch>`. Skip the first command when `git worktree list --porcelain`
shows no worktree for the branch.

**A worktree with submodule data.** Git refuses a plain `git worktree remove` when a submodule is checked out, or when `modules/`
in the worktree's Git directory still holds the repository of one. First prove the merge: either "Merged" of "Retire a
released task" holds, or both conditions above do. Then check every submodule path of the worktree (mode `160000` in
`git -C <path> ls-files --stage`), and every submodule path inside a checked-out one:

- **Without a `.git` entry**, the path must be missing or an empty directory. Git's status does not report files there.
- **With a `.git` entry**, whatever `git submodule status` says about it, all of these must hold:
  - Its line in `git -C <parent> submodule status` starts with a space: the checked-out commit is the recorded one. `<parent>` is
    the worktree, or the submodule that contains this one.
  - `git -C <submodule> rev-parse --show-toplevel` names the submodule itself. Otherwise the next check looks at the parent
    repository.
  - `git -C <submodule> status --porcelain --ignored=matching` shows nothing except caches that can be rebuilt.
  - Bring the records of the remote branches up to date with
    `git -C <submodule> fetch --prune origin "+refs/heads/*:refs/remotes/origin/*"`. The written mapping covers every branch,
    whatever the submodule is configured to fetch. Then `git -C <submodule> log --oneline --all --reflog --not --remotes=origin`
    shows nothing. A commit listed there, for example on a local branch or in a stash, may exist nowhere else, and the removal
    deletes it.

Every repository below that `modules/` must belong to a checked-out submodule that passed. Otherwise keep the worktree and the
branch and report it: a leftover repository may hold commits that exist nowhere else.

Then run `git worktree remove --force <path>` once, with no retry and no `rm -rf`. After a merged pull request, delete the branch
with `retire-worktree` without `-WorktreePath`: it deletes the branch only while it is still at the verified tip. Otherwise use
`git branch -d`. Never run `git submodule deinit`: it changes the configuration that all worktrees share and unregisters the
submodules of the main checkout.

**In both cases**, keep the branch if the command refuses to delete it. Finish with `git fetch --prune origin`, and report a remote
branch that still exists or a check that failed.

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
