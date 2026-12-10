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
| Leftover inventory | See [Leftover inventory](#leftover-inventory) for the read-only audit and exact retirement. |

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
worktree and one named branch per delivery of an Issue. Reuse the recorded path. Write KB drafts alongside the
code on the same branch, assigning disjoint paths, or hand the integrator a patch under `.tmp/<task>/`. A parallel
delivery that genuinely needs another tree uses a named `<type>/<purpose>-<lane>-<agent>` branch with a recorded
owner and reason. Use detached trees for read-only checks and remove them when finished. When replacing a draft
tree, reconcile and preserve its work, then retire it in the same turn under the project's cleanup rules.
Agents enter the task tree before running commands and make task changes only there. Peers send work instructions
directly. A long-lived peer keeps its own address file and handoffs in the project's ignored directories.
The integrating agent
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

When creating an ignored `.tmp/<task>/`, record the Issue and worktree in
`owner.json` as described in `packs/git-safe/docs/worktree-audit.md`.

---

## Dispatch prompt

The dispatch message names the absolute worktree path, writable paths and required checks. Enter that path before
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
| **Cleanup** | After the PR is merged, audit and retire the exact released checkout and tip. Keep blocked or unverified work and report why. See [Leftover inventory](#leftover-inventory). |

---

## Dispatch and cleanup

The integrating agent is named in the starting prompt and integrates the pull requests it opened or was handed;
any other pull request is integrated by the user-facing session that owns it. The integrating agent prepares the task before dispatch:

1. **Create the branch and worktree:**

   ```bash
   REPO_ROOT=$(git rev-parse --show-toplevel)
   WORKTREE_PATH="${REPO_ROOT}/.worktrees/${TASK_ID}"
   git worktree add "${WORKTREE_PATH}" -b "${TASK_BRANCH}"
   ```

2. **Instruct dev in dispatch prompt:**
   > Working directory: `<worktreePath>`. Use `cd <worktreePath>` before any file operation.

3. **After PR merge**, leave the task tree and run the audit and retirement commands from the main checkout.
   If Windows reports `Permission denied` when removing the
   directory, look for the worktree path in process command lines using `Win32_Process`. Wait within a deadline or
   notify its owner. Do not kill another agent's process.

   ```bash
   python -B packs/git-safe/scripts/worktree_audit.py --with-prs
   powershell -File scripts/codex/git-safe.ps1 retire-worktree "${TASK_BRANCH}" "${RELEASED_TIP}" "${MERGED_PR}" -WorktreePath "${WORKTREE_PATH}"
   ```

Long-lived peers report directly using the YAML format in `packs/paseo/docs/mercury-dispatch.md`. Short-lived
executors and read-only reviewers deliver their reports only in their final replies to their creators.

Task worktrees live only at `${REPO_ROOT}/.worktrees/${TASK_ID}`. Do not create
any worktree outside the repository (for example a sibling directory such as
`Mercury-<short>`): the reaper, the cleanup script and the `.gitignore` entry
all assume the in-repo location. The reaper and branch cleanup's auto-discovery still skip existing
`.worktrees/lanes/` directories. The integrating agent handles an existing worktree in that directory
explicitly, under the same cleanup rules.

---

## Cleanup after merge and abandoned work

Decision (Issue #663): worktrees, local branches and remote branches must not
pile up after the work is finished.

**After the PR is merged, retire the released task without asking again.**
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
   The audit and guarded `retire-worktree` also check `git ls-files -v -z` and keep the worktree if
   the index has any `assume-unchanged` or `skip-worktree` entry. These flags can hide local edits from
   `git status`; an empty status is not enough.
3. The branch is not `main`, `master`, `develop` or the branch named by local `origin/HEAD`
   (`git symbolic-ref refs/remotes/origin/HEAD`). The guarded and targeted commands refuse these before
   any local delete. The audit and guarded retirement also exclude the integration branch and the
   GitHub-verified default branch, even when GitHub and local `origin/HEAD` disagree.
   Nothing on the GitHub side stops a deletion of these
   branches in the Mercury-family repositories (`protected: false`), so this
   check is the only guard; never rely on remote branch protection.
4. The checkout and exact branch tip have been released by the task owners.
   No open PR, worktree lock or continued use blocks retirement.

For an ordinary merged PR, run the guarded `retire-worktree` action described in
[Leftover inventory](#leftover-inventory). It checks the exact release against a merged same-repository PR
into the integration branch or the default branch verified by GitHub. If GitHub cannot confirm the default
branch, retirement refuses; the read-only audit then considers only PRs into the integration branch for
`RETIRE-CANDIDATE`. For an individually verified branch covered only by base ancestry, use the project's
targeted cleanup procedure, `scripts/cleanup-worktree-branch.sh <branch> master` in Mercury.
The targeted script verifies the merge and branch protection before removal,
then reads the remote back. GitHub's automatic head-branch deletion handles the
remote branch. Handle a surviving remote branch through the procedure below.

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

## Leftover inventory

Run `python -B packs/git-safe/scripts/worktree_audit.py` at PR closeout and at handoff or session start.
Add `--with-prs` for bounded GitHub lookups. The inventory requests multiple branches per query; a branch
whose results are incomplete or unverified stays at unknown PR state. The existing
`bash scripts/worktree-reaper.sh --dry-run` entry includes these lookups. It tries `python3` first, then `python`, and requires a working Python 3.9 or newer.
See `packs/git-safe/docs/worktree-audit.md` for
`owner.json`, the retained tool directory setting, and the evidence each classification uses.

At closeout, confirm that the current owners have released the exact checkout and tip, and that important
ignored outputs have been preserved. Then use the guarded action above. Omit `-WorktreePath` only when the
branch has no registered checkout. Downstream projects run the installed audit and their authorized retirement
entry in their own checkout. Keep ambiguous, dirty, locked or active work and report the reason. Conflicting
owner markers and detached HEAD still block retirement. Multiple worktrees attributed to one Issue are a hint
for the owner, not a blocker for a named-branch checkout whose own PR is merged and that passes the other checks.

The unscoped shell `--prune` now refuses deletion. For a released, verified submodule worktree, use the
targeted procedure above. An old branch with no PR, a tip different from its recorded creation commit, and no
commits ahead of the locally recorded `origin/master` is listed as `CONFIRM`, not `RETIRE-CANDIDATE`.
Verify each such branch with the targeted cleanup procedure above; `retire-worktree` still requires a merged PR.

The audit only lists `.tmp/<task>/` directories. It skips a marker's PR lookup if any of its listed worktrees is
still registered and checks the other markers' PRs only after branch PR lookups. A valid marker with no listed
worktree still registered and a PR verified merged online yields `CONFIRM` for the owner to review. Marked
directories with offline or unknown PR state stay `KEEP`. If `.tmp/` itself cannot be inspected (for example,
if it is a link), the audit lists it as one `KEEP` entry and continues listing Git worktrees and branches.
Guarded retirement refuses instead because it cannot verify ownership. Only the owner applies the cleanup policy.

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
