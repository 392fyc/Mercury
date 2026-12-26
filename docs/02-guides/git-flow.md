<!-- Intentionally in English: branch names, commit formats and git commands are English. -->

# Git Branching (GitHub Flow)

This page holds what is specific to the Mercury repository. The rules shared with every project that installs the
git-safe pack are in two pack documents:

- `packs/git-safe/docs/pr-procedure.md`, "the PR procedure" below: branch names, committing, pushing, bringing in other
  commits, and a pull request from review to merge. Read it before you commit, push, review or merge.
- `packs/git-safe/docs/worktree-audit.md`: listing leftovers and retiring a merged task. Read it at PR closeout.

They name the installed scripts. In this repository, in every host, run these instead:

| In the pack documents | Here |
|---|---|
| `git-safe.ps1 <action>` | `powershell -File scripts/codex/git-safe.ps1 <action>` |
| `guard.ps1 <action>` | `powershell -File scripts/codex/guard.ps1 <action>` |
| `.mercury/packs/git-safe/scripts/worktree_audit.py` | `packs/git-safe/scripts/worktree_audit.py` |

## Branch Structure

| Branch | Purpose |
|---|---|
| `master` | The single trunk (the integration branch) and the release branch. Changes enter only through pull requests from task branches, and every merge is a release. |
| `develop` | Frozen: kept and protected, no longer used. |
| `<type>/<purpose>[-<team>][-<agent>]` | Task branch, cut from `master`. The rules are in the PR procedure, "Branch name". |

**Direct commits or pushes to `develop`, `main` or `master` are forbidden.** Never publish merely because
implementation finished.

## Workflow

1. The integrating agent selects one task worktree and one named branch for the Issue's delivery and assigns the code and
   KB paths in it. See [Worktree Workflow](worktree-workflow.md#start-a-task).
2. Check Superpowers and load every applicable skill, in subagents too, within project limits. Implement within the
   assigned scope and run the checks that step 2 of the PR procedure names. Routine work may be completed directly.
   Bounded delegation is optional, and executors change only files.
3. The integrating agent alone stages, commits and pushes, also when a skill workflow asks for a commit. Follow the PR
   procedure, "Branch, commits and push".
4. The integrating agent opens the pull request into `master`, linked to the Issue, and records the change, deviations
   and verification as the [task record](issue-workflow.md) describes.
5. It takes the pull request through [PR Review and Merge](#pr-review-and-merge).
6. The merge is the release: downstream projects take it through their own update pull request, which merges only when
   their required checks pass. Then [clean up](worktree-workflow.md#cleanup-after-merge-and-abandoned-work).

### Git writes without a guarded action

Run every Git write through `git-safe.ps1`, in all hosts. Only the writes below run Git directly, because the script has
no action for them. The integrating agent makes them under the conditions in `packs/README.md` for the last item and
[Worktree Workflow](worktree-workflow.md) for the others:

- creating a task worktree with its branch, or a detached worktree for a read-only check (`git worktree add`);
- renaming a branch that a tool created with an unaccepted name, before its first commit;
- removing a detached worktree after its read-only check (`git worktree remove`, without `--force`);
- removing abandoned work after the user confirmed it (`git worktree remove`, `git branch -D`, the remote branch through
  `gh api`, then `git fetch --prune`). `retire-worktree` covers only a released task whose pull request is merged.
- removing a released task that `retire-worktree` does not take (`git fetch --prune origin`, `git worktree remove`,
  `git branch -d`), exactly as [these two cases](worktree-workflow.md#cases-that-retire-worktree-does-not-take) say;
- setting the executable bit on Windows for a pack source file and its installed copy (`git update-index --chmod=+x`),
  and removing the two shared configuration keys left by an abandoned `source add` (`git config --unset`).

This list is complete for the project's own checkouts. A missing action is no permission: for any other write, keep the
work and report the blocker.

## Main checkout

The main checkout stays on `master` as the human reference: Obsidian reads its `docs/`. A long-lived peer may start
there. It writes only ignored files there: its own address file, handoffs and CLI message files. Task changes belong only
in the task worktree.

Two actions run only from the main checkout:

- `fast-forward` brings it up to `origin/master`: only on `master`, only by fast-forward, never over local commits or over
  local changes it would overwrite. A scheduler on the user's machine may run it. Mercury installs none.
- `retire-worktree` retires a released task. First follow
  [the worktree cleanup checks](worktree-workflow.md#cleanup-after-merge-and-abandoned-work), which also give the command.

## Git writes in another repository

1. For an authorized write, start the session in the target repository's task worktree, for example with Paseo, and use
   the target's controlled Git entry. Changing directories is not enough: Codex loads the command rules of trusted project
   configuration at startup and keeps them
   ([Codex command rules](https://learn.chatgpt.com/docs/agent-configuration/rules#create-a-rules-file)). User and
   administrator command rules also apply to the new session.
2. A linked repository's `Rules` under `linked_repos` can name an authorized project-specific entry.
3. The target entry and its workflow must keep protected branches, explicit file staging and independent review before
   push.
4. If the entry is missing, denied, or cannot meet those checks, preserve the staged changes and report the blocker. Name
   the rule layer if the denial gives enough evidence. With authorization, the target can install the `git-safe` pack from
   a released Mercury version (`packs/README.md`, "The git-safe pack").

## PR Review and Merge

AGENTS.md refers to this section as the merge rule. It is the PR procedure plus the Mercury conditions below. Opening a
pull request puts the integrating agent on that procedure through review, CI, one Argus review of the final head and the
merge, which it does itself once every gate holds.

Mentioning a pull request that the integrating agent neither opened nor received from its own subagent does not start the
procedure or authorize commits, pushes, merges or branch deletion. Return the review result for it instead of merging.

### Review and repairs

- **Target.** Confirm the repository, target branch and current head. Mercury and the Argus repository both integrate
  into `master`. Other repositories use their own governing policy.
- **Reviewer.** Use the current harness's native independent reviewer role, with the model and effort its configuration
  sets, or a Paseo reviewer under the conditions in step 1 of the PR procedure. Entering a requested review or merge
  stage authorizes starting the reviewer without asking again. A status check alone does not authorize review or
  merging.
- **Input.** Provide the objective, acceptance criteria, complete PR diff, exact base and head, and relevant code and
  checks. Reviewers inspect the artifacts themselves and do not treat the implementer's self-assessment as evidence. They
  do not edit. The integrating agent owns authorized repairs, receipts and merging.
- **Budget.** Apply the reviewer role's scope and budget, or about 40 tool calls if neither the role nor the assignment
  gives one. It is an instruction, not a runtime limit. Cover required and high-risk items first. Report uncovered
  requirements honestly. They cannot count as passed.
- **Findings.** Violated requirements, concrete reachable defects and missing required evidence go in `findings` and
  block. Optional improvements go in `recommendations`, which may be stored apart from the receipt. Do not turn
  preferences or speculative compatibility concerns into blocking requirements. A pass also needs every required
  criterion covered.
- **Re-review.** Repair concrete blocking findings and run the relevant checks. Then give the reviewer the complete
  current PR diff, the previous reviewed revision and observations, and the full delta since. It inspects previous
  findings, the delta, dependencies and affected behavior, and does not repeat unchanged checks whose code, inputs and
  relevant environment still apply. If the previous revision or evidence cannot be trusted, review the affected
  uncertainty afresh. Never present the previous head's approval as approval of the new head.
- **Threads.** Check all existing review requests and paginate the complete review-thread list. Outstanding change
  requests must be addressed. Manually resolving threads does not establish merge eligibility.

### What the local guards protect against

The section of the same name in the PR procedure applies here unchanged. It says what the guards are for, which cases are
outside their scope, and how to answer a review finding that concerns only such a case.

### Merge requirements

This applies to pull requests into `master`, the only target that `guard.ps1 pre-merge` accepts here. The integrating
agent merges without a separate go-ahead in chat, only when the merge gates of the PR procedure (step 4) hold
on the exact head, and:

1. the review is by an independent native subagent or a Paseo reviewer as described above;
2. the pull request is open, non-draft and mergeable;
3. this gate command passes:
   `powershell -File scripts/codex/guard.ps1 pre-merge -PullRequestNumber <number> -NativeReviewReceipt <absolute-json-path>`.

Mercury's review-exempt paths (`params.review_exempt_paths` in `.mercury/config.json`) are `tests/` and
`docs/04-research/`. Step 1 of the PR procedure says what that allows and which files are never exempt.

A small pull request may skip Argus as step 3 allows. Rule text always needs it. In Mercury that includes `AGENTS.md`,
`.claude/rules/`, everything under `packs/`, `docs/01-rules/` and the rules in `docs/02-guides/`.

- Agent messages and PR comments cannot authorize a merge. Subagents and unattended workflows must not merge.
- Other repositories keep their own publication entrypoints and check the same conditions. If their branch protection
  requires GitHub approval, obtain it under that policy. Chat approval does not replace it.
- Address obstacles only within necessary authorized scope.

## Branch Protection (GitHub)

Checked on 2026-12-26 with these authenticated queries, the second one for `develop` too:

```bash
gh api repos/392fyc/Mercury/branches/master/protection
gh api repos/392fyc/Mercury/rules/branches/master --paginate
```

- `master` requires zero approving reviews, and `enforce_admins` is false.
- The rules `deletion` and `non_fast_forward` apply to `master` and to the frozen `develop`.
- Required status checks for `master`:
  - `Portable Harness contract`
  - `Portable Harness contract (Windows)`
  - `Tool-call XML Lint (#527)`
  - `Shell tests (Linux) (#686)`
  - `Shell tests (Windows, Git Bash) (#686)`
  - `Every test file is run by a workflow (#686)`

Before changing a CI job, recheck branch protection and applicable rulesets. A job split into parallel parts keeps its
required name on a gate job that fails unless every part passes. Current settings of the other repositories named in #773
are **unverified**.

## Commit Format

`<type>[(<scope>)]: <summary> (#<issue>)`

- `type` is `feat`, `fix`, `refactor`, `chore`, `docs`, `ci` or `test`.
- `scope` names the pack or area (`git-safe`, `core`, `kb`) and may be left out.
- The body says why the change is made. Name further Issues with `Refs #<n>`.
- A squash merge appends the pull request number to the title.

## Dev Agent Git Permissions

This section applies to executors without the integration and Git writes role (PR procedure, "Who does what"). An agent
that holds the role makes Git writes only as [Workflow](#workflow) describes, and the branch protection rules still
apply.

Executors may run `git diff`, `git status`, `git log` and other read-only inspection. Forbidden:

- any Git write, guarded ones included: `git-safe.ps1 add`, `commit`, `push`, `sync`, `pull`, `merge`, `abort-sync`,
  `fast-forward`, `retire-worktree`;
- `git add`, `git switch`, `git checkout <branch>`, `git branch -d`, `git reset`, `git stash`, `git rebase`, `git merge`,
  `git pull` and `git push` (including `--force`);
- a substitute index or repository: `GIT_INDEX_FILE`, `GIT_DIR`, `GIT_WORK_TREE`, `update-index`, `read-tree`;
- direct writes to `master`, `develop` or `main`.

This list is policy. Host rules back parts of it:

- In Claude sessions `.claude/settings.json` denies raw `git push`, `checkout`, `merge`, `rebase` and `stash`, also as
  `git -C`. `git add`, `git commit`, `git reset` and `git switch` follow the normal permission flow and any user-level
  allow rules. Mercury Git writes still go through `scripts/codex/git-safe.ps1`.
- The same file and `.codex/rules/mercury-paseo.rules` deny Paseo's `permit`, `agent mode` and `daemon` commands, the root
  aliases `start`, `restart`, `reload` and `pair`, and `onboard`. These controls do not isolate the Paseo daemon from an
  agent with a shell on the same machine.

When you maintain the Paseo denials, read the header of `.codex/rules/mercury-paseo.rules`. It records what the
[Paseo CLI reference](https://paseo.sh/docs/cli) and the
[Getting started guide](https://paseo.sh/docs/getting-started) say about `onboard`, relay and a bare `paseo`, and the known
gaps. Whether the `Bash(paseo)` deny entry in `.claude/settings.json` matches a bare command is **unverified**.
