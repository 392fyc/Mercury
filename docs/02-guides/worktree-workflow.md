<!-- Intentionally in English: branch names, git commands, and file paths
     are English-native; mixing languages reduces clarity for all agents. -->

# Worktree Workflow Specification

## Purpose

Enable parallel multi-task development by isolating each dev task in its own
git worktree. This removes branch-collision risk when multiple agents work
simultaneously and formalises the constraint in
[`git-flow.md`](git-flow.md)
(dev agents must never switch branches) by giving each agent a dedicated,
branch-locked working directory.

See also: [git-flow.md](git-flow.md) for branch naming
rules and merge procedures.

---

## Roles and Responsibilities

| Actor | Responsibility |
|-------|----------------|
| Integrating agent | Creates worktree + branch before dispatch (only under the repo root, `.worktrees/{taskId}`); names the worktree path in the dispatch prompt; stages, reviews, commits and pushes the executor's work; after the PR is merged and verified, removes the worktree + local branch without asking (see [Cleanup after merge](#cleanup-after-merge-and-abandoned-work)) |
| Dev Agent | Uses `cd <worktreePath>` before any file operation; changes only the working tree (no Git writes, no substitute index); never switches branches or creates/modifies worktrees; runs tests and checks inside that worktree |
| Reaper | `scripts/worktree-reaper.sh` — removes worktrees whose work is already merged and whose tree is clean; only lists unmerged, PR-less, aged worktrees for the user to confirm (never deletes them) |

---

## Worktree Lifecycle

```text
Integrator: git worktree add <path> -b <branch>
        |
        v
Dispatch -> Dev Agent: cd <worktreePath>, work exclusively inside it
        |
        v
Dev: edit + run checks (working tree only; hands back checks that need staging)
        |
        v
Integrator: stage (git-safe add) -> checks on the real index -> mark-review -> commit (local commits allowed)
        |
        v
Integrator: independent review of the complete base..head -> push (git-safe push)
        |
        v
Integrator: PR -> review bot -> merge
        |
        v
Integrator: verify merged + clean (see Cleanup after merge)
        |
        +-- merged, clean ---> git worktree remove <path> (no --force)
        |                      + git branch -d (or -D with merged-PR evidence)
        |                      + git fetch --prune origin (remote branch is removed by GitHub)
        |
        +-- dirty / cannot verify merge ---> keep everything, report to the user
        |
        +-- abandoned without merge ------> list for the user; delete only after the user confirms
```

Long-lived Paseo peers share the main checkout's workspace. Each task that changes files uses its own Git
worktree. Agents enter it before running commands and make task changes only there. The authorized
task-file supplier writes task files in the main checkout's ignored `.tmp/<task>/`. Each peer writes its own
handoff files in the project's ignored handoff directory and its own lane's registry section and lane state
in the project's ignored lane-state location. The integrating agent
removes each task worktree after its PR merges (see rule 9 in the Paseo dispatch guide).
Read-only checks need no worktree, and an agent
already in a task worktree runs its tests there instead of creating another.

---

## Naming Conventions

| Artifact | Pattern | Example |
|----------|---------|---------|
| Worktree path | `.worktrees/{taskId}` | `.worktrees/247-worktree-per-task` |
| Branch | `<type>/<purpose>[-<lane>][-<agent>]` per git-flow.md | `feature/247-worktree-per-task` |

The worktree root (`.worktrees/`) is listed in `.gitignore` as `/.worktrees/` —
worktrees are transient and must not be committed.

---

## Dispatch prompt

The task file names the absolute worktree path, writable paths and required checks. Enter that path before
every command. Executors without the integration and Git writes role hand back checks that need staging. User-created
Paseo peers use the starting-prompt template `packs/paseo/docs/peer-start-prompt.md`.

## paseo.json

`paseo.json` at the repository root is Paseo's project configuration. Mercury
uses only its `metadataGeneration` instructions, which make Paseo draft branch
names, commit messages and pull request text in the form
[git-flow.md](git-flow.md) prescribes. `worktree.setup` and `worktree.teardown`
are empty because the integrating agent creates task worktrees through Git. Peers share the main checkout's
Paseo workspace for all tasks. See rule 9 in the dispatch guide `packs/paseo/docs/mercury-dispatch.md`. Paseo reads this file from the committed version of the base branch, so a
change takes effect once it is in the base branch Paseo uses.

---

## Dispatch Integration

Worktree management follows these steps when the integrating agent dispatches a dev agent:

| Step | Action |
|-------|--------|
| **Dispatch dev** | The integrating agent runs `git worktree add "${REPO_ROOT}/.worktrees/${TASK_ID}" -b "${TASK_BRANCH}"` then names the absolute path in the dispatch prompt |
| **Dev prompt** | Prompt explicitly instructs dev to `cd <worktreePath>` before any file operation and to hand back checks that need staging |
| **Worktree responsibility** | Only the integrating agent creates or modifies Git worktrees |
| **Cleanup** | After the PR is merged: `bash scripts/cleanup-worktree-branch.sh "${TASK_BRANCH}" master` (safe mode; no `--force`). On blocked/escalation exits the work is not merged, so nothing is deleted: report the branch to the user (see abandoned work below) |

---

## Dispatch and cleanup

The lane registry names the integrating agent. The lead harness is the default. Before dispatch, the integrating agent prepares the task:

1. **Create the branch and worktree:**

   ```bash
   REPO_ROOT=$(git rev-parse --show-toplevel)
   WORKTREE_PATH="${REPO_ROOT}/.worktrees/${TASK_ID}"
   git worktree add "${WORKTREE_PATH}" -b "${TASK_BRANCH}"
   ```

2. **Instruct dev in dispatch prompt:**
   > Working directory: `<worktreePath>`. Use `cd <worktreePath>` before any file operation.

3. **After PR merge**, clean up (details below). If Windows reports `Permission denied` when removing the
   directory, look for the worktree path in process command lines using `Win32_Process`. Wait within a deadline or
   notify its owner. Do not kill another agent's process.

   ```bash
   bash scripts/cleanup-worktree-branch.sh "${TASK_BRANCH}" master
   ```

Executors write their named report file. Read-only reviewers deliver their report in their final reply.
Only sessions the lane registry allows to send agent messages may also send a tagged notification with `paseo send --no-wait`.

Task worktrees live only at `${REPO_ROOT}/.worktrees/${TASK_ID}`. Do not create
any worktree outside the repository (for example a sibling directory such as
`Mercury-<short>`): the reaper, the cleanup script and the `.gitignore` entry
all assume the in-repo location. The reaper and branch cleanup's auto-discovery still skip existing
`.worktrees/lanes/` directories. A lane closes on the user's declaration. The integrating agent handles any
associated worktree explicitly, under the same cleanup rules.

---

## Cleanup after merge and abandoned work

Decision (Issue #663): worktrees, local branches and remote branches must not
pile up after the work is finished.

**After the PR is merged: delete without asking, but only after verifying.**
All of these must hold:

1. The branch is **proven merged** in one of two ways:
   - A merged PR exists and the branch tip is equal to, or an ancestor of, that
     PR's head commit (`gh pr list --state merged --head <branch> --json headRefOid`
     plus `git merge-base --is-ancestor <tip> <headRefOid>`). This also covers
     squash and rebase merges, where the branch commits never appear in the base
     history. Commits added after the PR head are not covered, so they are never lost.
   - The branch has at least one commit of its own (evidence: its tip differs from the
     commit recorded by the oldest entry of its reflog, i.e. where it was created; no
     reflog means no evidence) **and** all of it is already in the base
     branch (`git merge-base --is-ancestor <tip> origin/master`).

   Being an ancestor of the base branch alone proves nothing: a branch that was
   just cut from `master` and has no commit of its own is also an ancestor of
   `master`, and deleting it would destroy a task that has only just started.
   A branch with no own commit and no merged PR is therefore never removed
   automatically; it is only listed (`CONFIRM`).
2. The path is a registered worktree root (`git worktree list --porcelain`) that checks
   out exactly that branch, and it is provably clean: `git status --porcelain --ignored`
   shows no staged, unstaged or untracked files **and no ignored files** other than
   regenerable caches (`__pycache__/`, `.pytest_cache/`, `*.pyc`). Plain
   `git worktree remove` also deletes ignored files (`.handoff/`, `.tmp/`, a local
   `.env`), which `git status` alone does not show. If `git status` fails (broken
   `.git` link, damaged index) the state is unknown and counts as not clean.
3. The branch is not `main`, `master`, `develop` or origin's default branch
   (`git symbolic-ref refs/remotes/origin/HEAD`). Both scripts refuse these before
   any local delete. Nothing on the GitHub side stops a deletion of these
   branches in the Mercury-family repositories (`protected: false`), so this
   check is the only guard; never rely on remote branch protection.

Then run `scripts/cleanup-worktree-branch.sh <branch> master`. The script
re-checks 1 and 3 itself and exits without deleting anything if it cannot
verify the merge (exit 1) or the branch is protected (exit 2). It removes the
worktree with a plain `git worktree remove` (never `--force`, except for the verified submodule case below), deletes the local
branch with `git branch -d` (or `-D` with the merged-PR evidence printed), and
reads the remote back with `git fetch --prune origin`. The remote branch is
deleted by GitHub's "automatically delete head branches" setting; if
`origin/<branch>` still exists after the fetch, the script warns and the
remote branch is handled like abandoned work below.

**Worktree with checked-out submodules: the one exception to "never `--force`"
(Issue #670).** Once a submodule was checked out inside a task worktree, git refuses
a plain `git worktree remove` ("working trees containing submodules cannot be moved
or removed"), because the submodule repositories live under `<git-dir>/modules` of
that worktree. Both scripts therefore use a single `git worktree remove --force` for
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
prints the reason and exits 1, and the reaper prints a `DIRTY` line (the superproject
already sees the change) or a `SUBMODULE :` line (only the submodule check sees it).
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

**Abandoned without merging: list first, delete only after the user confirms.**
Report branch, tip commit, number of commits not in the base branch, remote
branch and PR state. After the user confirms, remove them in this order:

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

---

## Reaper

`scripts/worktree-reaper.sh` sweeps `.worktrees/` for leftovers of finished or
interrupted work. It only ever deletes **merged and clean** worktrees.

```bash
# Preview (safe, default)
bash scripts/worktree-reaper.sh --dry-run

# Remove merged + clean worktrees and their local branches
bash scripts/worktree-reaper.sh --prune
```

The script classifies each worktree:

| Output | Meaning | Action |
|--------|---------|--------|
| `KEEP` | Branch has an open PR (any age), is protected (`main`, `master`, `develop`, origin's default branch), or the worktree is unmerged and newer than `WORKTREE_AGE_DAYS` (default 7) | none |
| `DIRTY` | Merged, but the worktree has uncommitted content or ignored files other than regenerable caches (paths are listed) | kept; clean it up by hand |
| `SUBMODULE :` | Merged and clean, but a checked-out submodule is not at its recorded commit, is not active, holds uncommitted or non-cache ignored content, or cannot be verified (Issue #670) | kept; fix the submodule by hand |
| `WOULD REAP` / `REAPED` | Proven merged (tip contained in a merged PR head, or the branch has its own commits and all of them are in `origin/<default branch>`) and clean | `--prune`: plain `git worktree remove` + `git branch -d` (`-D` with merged-PR evidence); a worktree with verified-clean checked-out submodules is removed with one `git worktree remove --force`, no deinit (Issue #670). Not limited by age |
| `CONFIRM` | Not proven merged (unmerged work, or no own commit and no merged PR), no open PR, older than the threshold | **never deleted in any mode**; prints branch, tip commit and unmerged commit count for the user to decide |

Details:
- Uses `gh pr list --state open` for active PR branches; `--prune` refuses to run if `gh` cannot list them.
- A branch that is merely an ancestor of the base, with no commit of its own and no merged PR (for example a worktree created a moment ago), is never treated as merged, at any age.
- The `.worktrees/lanes/` directory is skipped (`SKIP : lanes ...`): it can hold existing lane-level worktrees and is excluded from automatic cleanup.
- Directories under `.worktrees/` that are not worktree roots (or whose `.git` link is broken) are skipped (`SKIP`).
- Remote branches are not touched; GitHub's auto-delete-head-branch handles them.
- Supports `WORKTREE_ROOT`, `WORKTREE_AGE_DAYS` and `WORKTREE_BASE_REF` env var overrides.

Run `scripts/worktree-reaper.sh --dry-run` at session start to inspect
any worktrees left behind by interrupted pipeline runs.

Tests: `bash tests/test_worktree_reaper.sh` (TAP output; exit code = number of failures) and
`bash tests/test_cleanup_worktree_branch.sh` for the cleanup script.

---

## Merge Strategy

Each worktree produces an independent PR (`feature/{taskId}` into `master`).
PRs are merged in dependency order when dependencies exist. When a PR conflicts
with `master`, the integrating agent runs `git-safe.ps1 sync` on the task branch, resolves
the conflicts, stages them with `git-safe.ps1 add` and concludes with
`git-safe.ps1 commit` (`git-safe.ps1 abort-sync` abandons a merge whose
conflicts cannot be resolved; see [`git-flow.md`](git-flow.md)). History is not
rewritten and no force-push is used.

```text
master --> feature/TASK-a1b2c3d4-add-auth       (independent)                -> PR -> merge
        --> feature/TASK-e5f6g7h8-add-logging    (independent)                -> PR -> merge
        --> feature/TASK-i9j0k1l2-refactor-auth  (dependsOn TASK-a1b2c3d4)   -> wait -> PR -> merge
```

---

## Relationship to Existing Constraints

| Existing Rule | How Worktree Workflow Satisfies It |
|---------------|-------------------------------------|
| Dev agents must never switch branches ([`git-flow.md`](git-flow.md)) | Worktree is branch-locked at creation; the same branch cannot be checked out in multiple worktrees simultaneously |
| All code enters master through PRs ([`git-flow.md`](git-flow.md)) | Each worktree branch becomes an independent PR |
| Branches belong to the integrating agent ([`git-flow.md`](git-flow.md)) | The integrating agent creates the worktree and branch before dispatch, then stages and commits the executor's changes |

---

## Decided and open questions

Decided (Issue #663):

1. Every worktree lives inside the repository, never outside it (no sibling
   directories such as `Mercury-<short>`). Task worktrees are at `.worktrees/{taskId}`.

Open (deferred):

2. For tasks that share a dependency, should the dependent task inherit the
   parent's worktree or get a fresh one from master? Fresh worktree is safer.
3. How does the acceptance agent reference files — via worktree path or repo
   root? Acceptance likely needs the repo root for blind review.
