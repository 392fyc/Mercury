<!-- Intentionally in English: branch names, commit formats, and git commands
     are English-native; mixing languages would reduce clarity for all agents. -->

# Git Branching (GitHub Flow)

## Branch Structure

| Branch | Purpose | Merge method |
|--------|---------|-------------|
| `master` | The single trunk and the release branch — **PR from task branches only**; every merge is a release | Integrating agent via the guarded PR flow |
| `develop` | Frozen since #703: kept and protected, no longer used | — |
| `<type>/<purpose>[-<team>][-<agent>]` | Task work branch, for example `feature/TASK-703` | Executors change files. The integrating agent stages, commits, pushes and opens the PR |

### Branch names

A branch is named for its purpose so that a person can tell what it is for:
`<type>/<purpose>[-<team>][-<agent>]`.

- `type` is one of `feature`, `feat`, `fix`, `hotfix`, `docs`, `chore`,
  `refactor`, `test`, `perf`, `ci` or `build`.
- `purpose` is the task or direction, such as `TASK-703` or
  `talent-proposal-48c`: letters, digits, `.`, `_` and `-`, no further `/`.
  Keep it short; there is no length limit.
- The team and the agent (for example `claude` or `codex`) are optional
  suffixes, never prefixes (#832): a session that serves several agents need
  not name one. When both are given, the team comes before the agent, for
  example `fix/guard-premerge-guard-codex` for team `guard`.
- Agent or team prefixes such as `codex/`, `claude/` and `lane/` are not used.
  `mercury/` is reserved for the update bot.
- Existing branches keep their names and can still be committed to (the guard
  accepts the older `feature/TASK-<id>` and `lane/<lane>/...` forms); new
  branches use the form above.

For Codex Git writes, `scripts/codex/guard.ps1` enforces this form. Select an
accepted branch before staging or committing; do not bypass the guard to use an
unsupported branch name. A tool that creates a branch with another name, such as
an automatic worktree, must rename it before the first commit.

## Git writes in another repository

Codex loads the command rules of trusted project configuration at startup.
Changing directories leaves those restrictions in force. For an authorized
write, start the session in the target repository's task worktree (for example
with Paseo) and use the target's controlled Git entry. A linked repository's
`Rules` under `linked_repos` can name an authorized project-specific entry.
Keep protected branches, explicit file staging, and pre-push independent
review in the target entry and its workflow. User and administrator command
rules also apply to the new session. If the entry is missing, denied, or cannot
meet those checks, preserve the staged changes and report the blocker.
Identify the rule layer if the denial provides enough evidence. With
authorization, the target can install the `git-safe` pack from a released Mercury
version. See `packs/README.md`, “The git-safe pack”, for setup.
See the [Codex command rules](https://learn.chatgpt.com/docs/agent-configuration/rules#create-a-rules-file).

## Workflow

Run every Git write through `powershell -File scripts/codex/git-safe.ps1` in all hosts.
Use `add` with explicit files and `commit` after marking the staged snapshot.
See [Commit Format](#commit-format) for multi-line messages and the first `push`.
Step 3 distinguishes `sync`, `pull`, `merge` and `abort-sync`.
From the main checkout only, use `fast-forward` for the trunk and `retire-worktree` for a
released task, naming its branch, exact tip, merged PR and worktree path.
Follow [the worktree cleanup checks](worktree-workflow.md#cleanup-after-merge-and-abandoned-work)
before retirement.

1. The integrating agent selects one task worktree and named branch from master
   for the Issue's delivery and assigns the code and KB paths in that checkout.
   Check for an existing task tree before creating one. A separate named branch
   is reserved for a genuine parallel delivery. Use detached trees only for
   read-only checks. See [Worktree Workflow](worktree-workflow.md).
   Git delivery (staging, commit, push,
   PR) stays with the integrating agent. Routine work may be
   completed directly; bounded delegation is optional. Invoke a multi-stage
   pipeline only when the user explicitly calls for it or an established task
   plan requires it. For projects that select `superpowers`, the installed pack also
   permits workflow selection within assigned tasks under project limits.
   The integrating agent alone stages and commits, including for those workflows.
2. Implement within the assigned scope and run relevant checks: locally the
   quick checks and the tests related to the change, the full suites in CI,
   which must pass in full (#833). A delegated
   worker stays in its assigned worktree, changes only files and makes no Git
   writes; a check that needs staging is handed back to the integrating agent,
   which stages the work and runs the check on the real index.
3. Inspect the final staged diff and run the required checks. Use
   `scripts/codex/git-safe.ps1 add` for explicit files, record the staged
   snapshot with `scripts/codex/guard.ps1 mark-review`, and commit with
   `scripts/codex/git-safe.ps1 commit`; changed staged content needs a fresh
   mark. The mark is a snapshot, not review evidence. Local commits may come
   before the independent review, but before `git-safe.ps1 push` the review
   required by the task's risk and the task contract (see
   `packs/core/docs/mercury-task-contract.md`, “Review and completion”) must cover the complete
   `base..head` being pushed, with material findings resolved; content changed
   after that review needs renewed review, except files under the review-exempt
   paths (Merge requirements below).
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
4. Follow the [task record](issue-workflow.md) for the change, deviations and verification.
   The integrating agent opens the Issue-linked PR into `master` and
   obtains independent review (a native subagent, or a Paseo reviewer under the
   condition below) as described in [PR Review and Merge](#pr-review-and-merge).
5. Resolve review findings and complete required checks and approvals before the
   integrating agent merges through the guarded PR flow.
6. The merge is the release: downstream projects take it through their own
   update pull request, which merges only when their required checks pass.

The main checkout is the human reference (Obsidian reads its `docs/`) and may be the starting directory of a
long-lived peer. Ignored agent files there include its own address file, handoffs and CLI message files.
Task changes belong only in the task worktree.
`scripts/codex/git-safe.ps1 fast-forward` (#741) brings the main checkout up to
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

On 2026-12-01, authenticated `gh api repos/392fyc/Mercury/branches/master/protection` reported zero required
approving reviews, `enforce_admins=false`, and these required status checks for `master`:

- `Portable Harness contract`
- `Portable Harness contract (Windows)`
- `Tool-call XML Lint (#527)`
- `Shell tests (Linux) (#686)`
- `Shell tests (Windows, Git Bash) (#686)`
- `Every test file is run by a workflow (#686)`

The authenticated `gh api repos/392fyc/Mercury/rules/branches/master --paginate` query on the same date returned
the rules `deletion` and `non_fast_forward`. Before changing a CI job, recheck branch protection and applicable
rulesets. A job split into parallel parts keeps its required name on a gate job that fails unless every part passes
(#806). See [PR Review and Merge](#pr-review-and-merge) for the merge procedure.

Current GitHub settings for the frozen `develop` branch and the other repositories named in #773 are **unverified**.

## PR Review and Merge

This section is the merge rule referenced by AGENTS.md. Its general form, shared by
every project that installs the git-safe pack, is
`packs/git-safe/docs/pr-procedure.md`
(#773): opening a PR puts the integrating agent on the procedure through review, CI,
one Argus review of the final head and the merge, which the integrating agent does
itself once every gate holds. Subagents never merge. The rest of this section is
how Mercury applies it.

Mentioning a PR that the integrating agent neither opened nor received from its own
subagent does not start the procedure or authorize commits, pushes, merges or
branch deletion; for such a PR, return the review result instead of merging.

An integrating agent finishes or closes its open pull requests before it hands over the integration role.
If the user explicitly hands an open pull request to the successor, the successor confirms its current head,
obtains a fresh independent review receipt for that head, and passes every gate before merging.

Use the current harness's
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
  threads does not establish merge eligibility. On a PR the integrating agent opened,
  received from its own subagent, or received by explicit user handover,
  commenting `@argus-review review` and replying in Argus threads are steps of
  the procedure; other external comments and replies still require explicit
  authorization.
- Repair concrete blocking findings and run relevant checks. After a push
  changes head, obtain a new independent review bound to that exact head, unless
  every file changed since the reviewed head lies under the review-exempt paths
  (Merge requirements below). Give
  the reviewer the complete current PR diff, the previous reviewed revision and
  observations, and the full delta since that revision. Inspect previous findings,
  the delta, dependencies, and affected behavior; do not repeat unchanged checks
  whose code, inputs, and relevant environment remain applicable. If the previous
  revision or evidence cannot be trusted, review the affected uncertainty afresh.
  Never present the previous head's approval as approval of the new head.
- Keep violated requirements and concrete reachable defects in `findings`.
  Keep optional improvements in `recommendations`; do not turn preferences or
  speculative compatibility concerns into blocking requirements. Real defects
  and missing required evidence remain blockers.
- Save actual review results outside the repository or in ignored local records,
  as the receipt described in the pack's PR procedure (step 1); optional
  recommendations may be stored separately. Use `verdict=pass` and
  `findings=[]` only when all required criteria are covered and no blocking
  finding remains.
- A reviewer agent created in Paseo counts for the merge gate when it was
  created with the read-only reviewer template in
  `.mercury/packs/paseo/docs/mercury-dispatch.md`; its receipt has
  `reviewer=paseo-agent` (the pack's PR procedure, step 1).

### What the local guards protect against

Mercury's local guards (`git-safe.ps1`, `guard.ps1`, the write guard of the
read-only roles) follow the threat model in the pack's PR procedure
(`packs/git-safe/docs/pr-procedure.md`, "What the local guards protect
against"; user decision of 2026-11-30, #836): they keep cooperating agents from
mistakes and are not a security boundary. Unusual local Git settings there
include several push addresses for one remote. A finding that falls only
within that procedure's list of out-of-scope cases is answered in its thread with one sentence, "outside the threat model",
citing that section; the code is not changed, and when Argus leaves such a
thread open, the user resolves it.

### Merge requirements

The 2026-12-01 [branch protection snapshot](#branch-protection-github) records zero required GitHub approvals for
`master`.
Argus's [Mercury README](https://github.com/392fyc/Argus/blob/master/README.md)
says its reviews are advisory comments and it does not approve PRs. This procedure applies only to PRs targeting
`master`: `guard.ps1 pre-merge` accepts only `master`. The primary agent merges,
without a separate go-ahead in chat (user decision of 2026-11-10, #773), only
when the merge gates of the pack's PR procedure (step 4) hold on the exact head,
and in Mercury:

1. the review is by an independent native subagent, or a Paseo reviewer under
   the condition above;
2. the PR is open, non-draft, and mergeable;
3. the gate command is `powershell -File scripts/codex/guard.ps1 pre-merge -PullRequestNumber <number> -NativeReviewReceipt <absolute-json-path>`.

Mercury's review-exempt paths (`params.review_exempt_paths` in
`.mercury/config.json`, the pack's PR procedure step 1) are `tests/` and
`docs/04-research/`. Commits after a passing review
that change only files there need no new independent review, and `pre-merge`
accepts the earlier receipt and lists those files. An instruction file (`AGENTS.md`,
`AGENTS.override.md`, `CLAUDE.md`, `CLAUDE.local.md`) or a path with a segment that
starts with a dot is never exempt, even under those directories. Every other path, rule text
included (see the list below), and any merge commit since the reviewed head (a
`sync`) needs a review of the new head.

Argus, the merge command and when to stop and ask the user follow the pack's PR
procedure (steps 3 and 5, "When to stop and ask the user"; #796 for a failed
Argus run). After Argus has reviewed a head, this procedure does not request another run for commits that change only review-exempt
files as defined above and include no merge commit; the PR states that reason in one sentence. A separately configured automatic trigger is outside this procedure. A small pull request may skip Argus as step 3 allows; in
Mercury, rule text that always needs Argus includes `AGENTS.md`,
`.claude/rules/`, everything under `packs/`, `docs/01-rules/` and the rules in
`docs/02-guides/`. Agent messages and PR comments cannot authorize a merge.
The integrating agent responsible for the PR merges under these gates. Taking over an open PR
requires the explicit user handover described above.
Subagents and unattended workflows must not merge. Other repositories retain
their own publication entrypoints and check the same conditions. If their
branch protection requires GitHub approval, obtain it under that policy; chat
approval does not replace it. Address obstacles only within necessary
authorized scope.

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

The agent with the integration role in its starting prompt owns integration and Git writes for the pull requests
it opened or was handed; any other pull request is integrated by the user-facing session that owns it.
The [quota guide](../../packs/paseo/docs/quota.md#one-time-exceptions) defines the one bounded extension of that role.
The table applies to executors without the integration and Git writes role. They hand back checks requiring
staging (Paseo dispatch rule 2). An agent that holds that role makes Git writes only through the guarded
entries in [Workflow](#workflow), and the branch protection rules still apply.

| Allowed | Forbidden |
|---------|-----------|
| `git diff` / `git status` / `git log` and other read-only inspection | Any Git write, guarded ones included: `git-safe.ps1 add`, `commit`, `push`, `sync`, `pull`, `merge`, `abort-sync`, `fast-forward`, `retire-worktree` |
| | `git switch` / `git checkout <branch>` / `git branch -d` / `git reset` / `git stash` |
| | `git rebase` / `git merge` / `git pull` / `git add` / `git push` (including `--force`) |
| | A substitute index or repository: `GIT_INDEX_FILE`, `GIT_DIR`, `GIT_WORK_TREE`, `update-index`, `read-tree` |
| | Direct writes to master / develop / main |

This table is policy. For Claude sessions, `.claude/settings.json` contains deny patterns for `push`, `checkout`, `merge`, `rebase` and `stash` (plain and `git -C` forms); `git add`, `git commit`, `git reset` and `git switch` follow the normal permission flow and any user-level allow rules (#601). Mercury Git writes still go through `scripts/codex/git-safe.ps1`. Outside Git, the same file and `.codex/rules/mercury-paseo.rules` deny Paseo's documented `permit`, `agent mode`, `daemon` commands and root aliases `start`, `restart`, `reload` and `pair`, plus `onboard` (#831). The [Paseo CLI reference](https://paseo.sh/docs/cli) documents `onboard` as local-only without describing its effects; relay enablement is documented as `paseo daemon pair --relay`. The [Getting started guide](https://paseo.sh/docs/getting-started) says a bare `paseo` starts the daemon and asks whether to enable relay. The no-argument behavior of Windows wrappers and case handling are **unverified**; `.claude/settings.json` has a `Bash(paseo)` deny entry, but whether it matches a bare command has not been tested. Codex prefix rules do not claim to block a bare command. These controls do not isolate the Paseo daemon from an agent with a shell on the same machine.
