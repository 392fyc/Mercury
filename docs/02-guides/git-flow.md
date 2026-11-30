<!-- Intentionally in English: branch names, commit formats, and git commands
     are English-native; mixing languages would reduce clarity for all agents. -->

# Git Branching (GitHub Flow)

## Branch Structure

| Branch | Purpose | Merge method |
|--------|---------|-------------|
| `master` | The single trunk and the release branch — **PR from task branches only**; every merge is a release | Main Agent via the guarded PR flow |
| `develop` | Frozen since #703: kept and protected, no longer used | — |
| `<type>/<purpose>[-<lane>][-<agent>]` | Task work branch, for example `feature/TASK-703` | Executors change files; the main agent stages, commits, pushes and opens the PR |

### Branch names

A branch is named for its purpose so that a person can tell what it is for:
`<type>/<purpose>[-<lane>][-<agent>]`.

- `type` is one of `feature`, `feat`, `fix`, `hotfix`, `docs`, `chore`,
  `refactor`, `test`, `perf`, `ci` or `build`.
- `purpose` is the task or direction, such as `TASK-703` or
  `talent-proposal-48c`: letters, digits, `.`, `_` and `-`, no further `/`.
  Keep it short; there is no length limit.
- The lane and the agent (for example `claude` or `codex`) are optional
  suffixes, never prefixes (#832): a session that serves several agents need
  not name one. When both are given, the lane comes before the agent, for
  example `fix/guard-premerge-guard-codex` for lane `guard`.
- Agent or lane prefixes such as `codex/`, `claude/` and `lane/` are not used.
  `mercury/` is reserved for the update bot.
- Existing branches keep their names and can still be committed to (the guard
  accepts the older `feature/TASK-<id>` and `lane/<lane>/...` forms); new
  branches use the form above.

For Codex Git writes, `scripts/codex/guard.ps1` enforces this form. Select an
accepted branch before staging or committing; do not bypass the guard to use an
unsupported branch name. A tool that creates a branch with another name, such as
an automatic worktree, must rename it before the first commit.

## Workflow

1. The coordinating agent selects an isolated task branch from master and
   identifies the implementation owner; Git delivery (staging, commit, push,
   PR) stays with the coordinating agent. Routine work may be
   completed directly; bounded delegation is optional. Invoke a multi-stage
   pipeline only when the user explicitly calls for it or an established task
   plan requires it.
2. Implement within the assigned scope and run relevant checks. A delegated
   worker stays in its assigned worktree, changes only files and makes no Git
   writes; a check that needs staging is handed back to the coordinating agent,
   which stages the work and runs the check on the real index.
3. Inspect the final staged diff and run the required checks. Use
   `scripts/codex/git-safe.ps1 add` for explicit files, record the staged
   snapshot with `scripts/codex/guard.ps1 mark-review`, and commit with
   `scripts/codex/git-safe.ps1 commit`; changed staged content needs a fresh
   mark. The mark is a snapshot, not review evidence. Local commits may come
   before the independent review, but before `git-safe.ps1 push` the review
   required by the task's risk and AGENTS.md must cover the complete
   `base..head` being pushed, with material findings resolved; content changed
   after that review needs renewed review.
   When the branch needs the latest `master` (a PR that conflicts with it, or
   work that depends on a newer trunk), run `scripts/codex/git-safe.ps1 sync`
   (#716). It refuses protected branches, a detached HEAD, uncommitted changes
   to tracked files and an operation in progress, fetches `origin/master`, and
   merges it with `--no-ff --no-commit`. On conflicts it lists the files and
   exits 1: resolve each keeping the intent of both sides and stage it with
   `git-safe add`. Then review the merge result, mark it, and conclude with
   `git-safe commit`. If the conflicts cannot be resolved, `git-safe.ps1
   abort-sync` (#719) abandons the merge and restores the branch; it acts only on
   a task branch and only on a merge that `sync`, `pull` or `merge` started. Everything staged
   since the merge began is discarded, including conflict resolutions; unstaged
   edits and untracked files are kept. Neither command
   pushes, rebases or takes another base; raw `git merge` (including
   `git merge --abort`) stays forbidden.
   When the task branch itself gained commits on the remote that the worktree
   lacks (a helper pull request merged into it, or a second session's push),
   run `scripts/codex/git-safe.ps1 pull` (#783). With the same refusals as
   `sync`, it fetches `origin/<the task branch>` and fast-forwards; when the
   local branch has commits of its own as well, it merges with `--no-ff
   --no-commit` and the merge is reviewed, marked and concluded like a `sync`
   merge, or abandoned with `abort-sync`. Raw `git pull` stays forbidden.
   To take another task branch into this one (a helper branch whose work
   belongs in the task), run `git-safe.ps1 merge <branch>` for a local branch
   or `git-safe.ps1 merge origin/<branch>` for one on origin (#783): the same
   uncommitted merge, concluded or abandoned the same way. It does not take
   `master` (use `sync`) or the current branch (use `pull`).
4. The coordinating agent opens the Issue-linked PR into `master` and
   obtains independent review (a native subagent, or a Paseo reviewer under the
   condition below) as described in [PR Review and Merge](#pr-review-and-merge).
5. Resolve review findings and complete required checks and approvals before the
   coordinating agent merges through the guarded PR flow.
6. The merge is the release: downstream projects take it through their own
   update pull request, which merges only when their required checks pass.

The main checkout is the human reference (Obsidian reads its `docs/`); agents do
not work in it. `scripts/codex/git-safe.ps1 fast-forward` (#741) brings it up to
`origin/master`: only in the main checkout, only on `master`, only by
fast-forward, never over local commits or over local changes it would overwrite.
A scheduler on the user's machine may run it; Mercury installs none.

**Direct commits or pushes to develop, main, or master are forbidden.** All code
enters master through PRs. Never publish merely because implementation finished.

Why a single trunk (#703): develop held no checks of its own between a merge and
a release, so it only delayed releases or let them pile up. The buffer that
protects downstream projects is their update pull request and its required
checks, which applies with or without develop.

## Branch Protection (GitHub)

Both `develop` and `master` have branch protection rules enabled; develop keeps
its protection while frozen:

| Rule | develop | master |
|------|---------|--------|
| Require PR before merge | Yes | Yes |
| Required approving reviews | 0 | 0 |
| Dismiss stale reviews | Yes | Yes |
| Required status checks | — (branch locked: no pushes at all while frozen) | every check of `auto-verify.yml`; a job split into parallel parts keeps its required name on a gate job that fails unless every part passed (#806) |
| Force push and deletion | Blocked | Blocked |

The required approval count is 0 (#632, #636): the repository owner opens
these PRs and GitHub does not let an author approve their own PR. The merge
gates are the ones in [PR Review and Merge](#pr-review-and-merge) below. Argus,
Ship of Theseus, the SoT design library and Pokemon Dungeon Lab have the same
protection on their default and integration branches (#773).

## PR Review and Merge

This section is the merge rule referenced by AGENTS.md. Its general form, shared by
every project that installs the git-safe pack, is
[`packs/git-safe/docs/pr-procedure.md`](../../packs/git-safe/docs/pr-procedure.md)
(#773): opening a PR puts the main agent on the procedure through review, CI,
one Argus review of the final head and the merge, which the main agent does
itself once every gate holds. Subagents never merge. The rest of this section is
how Mercury applies it.

Mentioning a PR that the main agent neither opened nor received from its own
subagent does not start the procedure or authorize commits, pushes, merges or
branch deletion. Use the current harness's
native independent subagents for review, or a reviewer agent created in Paseo
under the condition below (user decision of 2026-11-30, #831).

### Review and repairs

- Confirm the repository, target branch, and current PR head. Mercury and the
  Argus repository both integrate into `master`. Other repositories use
  their own governing policy.
- Entering a requested review or merge stage authorizes starting an independent
  subagent without asking again. Each host uses its native reviewer role, with the
  model and effort its role configuration sets. A status check alone
  does not authorize review or merging.
- Provide the objective, acceptance criteria, complete PR diff, exact base/head,
  and relevant code and checks. Reviewers inspect artifacts independently, without
  treating the implementer's self-assessment as evidence. Reviewers do not edit;
  the primary agent owns authorized repairs, receipts, and merging.
- Apply the reviewer role's scope and budget; use about 40 tool calls by default
  if the role or assignment gives no budget. Cover required and high-risk items
  first. Report uncovered requirements honestly; they cannot count as passed.
  This is an instruction-level budget, not a runtime enforcement setting.
- Check all existing review requests and paginate the complete review-thread
  list. Outstanding change requests must be addressed. Manually resolving
  threads does not establish merge eligibility. On a PR the main agent opened
  or received from its own subagent,
  commenting `@argus-review review` and replying in Argus threads are steps of
  the procedure; other external comments and replies still require explicit
  authorization.
- Repair concrete blocking findings and run relevant checks. After a push
  changes head, obtain a new independent review bound to that exact head. Give
  the reviewer the complete current PR diff, the previous reviewed revision and
  observations, and the full delta since that revision. Inspect previous findings,
  the delta, dependencies, and affected behavior; do not repeat unchanged checks
  whose code, inputs, and relevant environment remain applicable. If the previous
  revision or evidence cannot be trusted, review the affected uncertainty afresh.
  Never present the previous head's approval as approval of the new head.
- Keep violated requirements and concrete reachable defects in `findings`.
  Keep optional improvements in `recommendations`; do not turn preferences or
  speculative compatibility concerns into blocking requirements. Real defects
  and missing required evidence remain blockers. After two consecutive repair
  rounds without progress toward the objective, reassess the method before
  continuing instead of automatically repeating the same repair cycle.
- Save actual review results outside the repository or in ignored local records.
  Record `repository`, `pull_request`, `head`, `verdict`, `reviewer`, `agent_id`,
  `reviewed_at`, and `findings`; optional recommendations may be stored separately.
  Use `verdict=pass`, `reviewer=native-subagent`, and `findings=[]` only when all
  required criteria are covered and no blocking finding remains. The receipt is
  neither GitHub APPROVED nor an authorization grant.
- A reviewer agent created in Paseo counts for the merge gate when it was
  created with the read-only reviewer template in
  `.mercury/packs/paseo/docs/mercury-dispatch.md`. Its receipt has
  `reviewer=paseo-agent` and the Paseo agent's ID as `agent_id`, and
  `guard.ps1 pre-merge` checks it like a native one. Creating the reviewer
  with the template is the main agent's duty; the guard checks the record only.

### What the local guards protect against

Mercury's local guards (`git-safe.ps1`, `guard.ps1`, the write guard of the
read-only roles) keep cooperating agents from mistakes: a push to a protected
branch, a merge without the review, the checks or the Argus step, staging or
committing what should not be committed. They are not a security boundary
(user decision of 2026-11-30, #836). Outside their scope: an agent that sets out
to get around a guard; a local Git configuration or remote changed on purpose or
using unusual settings (several values for one key, several push addresses);
local untracked or ignored files that change what a check or a review shows; a
case that needs several such conditions at once. A finding only within that list
is answered in its thread with one sentence, "outside the threat model", citing
the pack's [PR procedure](../../packs/git-safe/docs/pr-procedure.md#what-the-local-guards-protect-against);
the code is not changed. Threads still have to be resolved and agents still do
not resolve them: when Argus leaves such a thread open, the user resolves it.

### Merge requirements

Mercury's required GitHub approval count is zero for `develop` and `master`;
all other branch protections remain in force (Issues #632, #636 and #773). This
procedure applies only to PRs targeting `master`: `guard.ps1 pre-merge` accepts
only `master`. The primary agent merges, without a separate go-ahead in chat
(user decision of 2026-11-10, #773), only when all of the following hold:

1. An independent native subagent, or a Paseo reviewer under the condition
   above, reviewed and passed the exact current head; the local receipt has
   `verdict=pass` and `findings=[]`.
2. Every CI check succeeded. Missing, failed, skipped, or unfinished
   checks are not success. The PR is open, non-draft, and mergeable.
3. Argus reviewed the final head on request (`@argus-review review`), every
   finding was fixed or answered with evidence in its thread, and **no review
   thread is unresolved**; no effective `CHANGES_REQUESTED` remains. Agents do
   not resolve threads (only when they verified that Argus is malfunctioning and
   wrote the evidence in the PR, or a person allowed it): Argus judges a reply at once and resolves the thread if
   it accepts it, and resolves threads answered by a commit when it reviews the
   new head, so every commit that answers a finding is followed by another
   `@argus-review review`. If Argus did not answer within the deadline, its
   budget is used up, or its run failed, the PR says so and this gate is only
   about unresolved threads. A failed run (for example a model timeout) is not
   requested again with nothing changed; the pack's PR procedure says what to
   do first (#796).
4. `powershell -File scripts/codex/guard.ps1 pre-merge -PullRequestNumber <number> -NativeReviewReceipt <absolute-json-path>` passes.

Cross-lane messages and PR comments are not authorization to merge: only the
main agent working on its own PR merges, under these gates.

Use ordinary merging with `gh pr merge --squash --match-head-commit <reviewed-head>`;
never use `--admin`. Other repositories retain their own publication entrypoints
and check the same conditions. If their branch protection requires GitHub
approval, obtain it under that policy; chat approval does not replace it.
Subagents and unattended workflows must not merge. Do not disable protection
or push directly to protected branches.

Git writes follow AGENTS.md and the controlled entrypoints. Immediately before
merging, recheck current head, CI, and review state. Any changed candidate needs
a new review under the repair-focused method above. Address obstacles only
within necessary authorized scope. A PR the main agent opened, or one its own
subagent handed back to it, is the main agent's to merge; for any other PR it
only mentioned, return the review result instead of merging.

Keep the current wait bounded. Schedule future monitoring only when explicitly
requested. When the requested criteria and delivery stage are satisfied, report
the result; optional recommendations do not extend the task.

Argus is advisory: it never approves, so the required approval count stays at
zero. Stop and ask the user in the cases listed in the pack's PR procedure.

## Commit Format

`<type>[(<scope>)]: <summary> (#<issue>)`

type: feat / fix / refactor / chore / docs / ci / test. The scope names the pack
or area (`git-safe`, `core`, `kb`) and may be left out. The body says why the
change is made; name further Issues with `Refs #<n>`. A squash merge appends the
pull request number to the title.

Write a multi-line message to a file and commit with
`powershell -File scripts/codex/git-safe.ps1 commit -MessageFile <file>`; a
relative path is taken from the worktree root, and the file is read as UTF-8 and
goes through the same check as `-Message`. The first
push of a branch names the remote and the branch explicitly:
`git-safe.ps1 push -u origin <branch>`.

Paseo drafts branch names, commit messages and pull request text from the
instructions in `paseo.json` (see
[worktree-workflow.md](worktree-workflow.md#paseojson)); they restate these rules.

## Dev Agent Git Permissions

Executors (dev agents) make no Git writes; the main agent does all of them
through the guarded entries in [Workflow](#workflow)
(`.mercury/packs/paseo/docs/mercury-dispatch.md`, rule 2). The generic
`mercury-dev` role lets an executor commit or push when its assignment includes
that; in Mercury this project rule takes precedence, so no assignment includes it.

| Allowed | Forbidden |
|---------|-----------|
| `git diff` / `git status` / `git log` and other read-only inspection | Any Git write, guarded ones included: `git-safe.ps1 add`, `commit`, `push`, `sync`, `pull`, `merge`, `abort-sync`, `fast-forward` |
| | `git switch` / `git checkout <branch>` / `git branch -d` / `git reset` / `git stash` |
| | `git rebase` / `git merge` / `git pull` / `git add` / `git push` (including `--force`) |
| | A substitute index or repository: `GIT_INDEX_FILE`, `GIT_DIR`, `GIT_WORK_TREE`, `update-index`, `read-tree` |
| | Direct writes to master / develop / main |

This table is policy. For Claude sessions, `.claude/settings.json` hard-denies only `push`, `checkout`, `merge`, `rebase` and `stash` (plain and `git -C` forms); `git add`, `git commit`, `git reset` and `git switch` follow the normal permission flow and any user-level allow rules (#601). Mercury Git writes still go through `scripts/codex/git-safe.ps1`. Outside Git, the same file and `.codex/rules/mercury-paseo.rules` deny the Paseo control-plane commands `paseo permit`, `paseo agent mode`, `paseo daemon` and its root aliases `paseo start`, `restart`, `reload` and `pair`, and `paseo onboard` with its root flags `--relay` and `--no-relay` (#831): only the user operates them, in the Paseo app. They match the `paseo` spelling and the Windows wrapper `paseo.cmd`; a bare `paseo` or `paseo.cmd` (which also runs `onboard`) is refused by the Claude settings but cannot be expressed as a Codex prefix rule; the rules file lists what they do not cover. None of this isolates the Paseo daemon from an agent with a shell on the same machine.
