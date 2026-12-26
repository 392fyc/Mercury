# Working with Superpowers

Use the [pinned native plugin](../UPSTREAM.md). These rules take precedence over conflicting skill steps. Read the
applicable rules, decisions and the project's KB entry if it has one. Check external facts against their sources, and
carry forward earlier results and requirements added in conversation.

A seat is a team role (builder, reviewer, integrator) and the agent that holds it. Where a project has no issue tracker
and no Issue requirement, use its approved local task record wherever this guide says Issue, including approval status
and verification results.

## Who does the work

- A user assignment or approved plan defines team work, and missing labels do not cancel it. Check the Issue, plan and
  request records and hold only the unclear part. Individual work uses the native workflow within the same
  authorization, Git and project limits.
- Assign work to the responsible seats first. Every seat and subagent must check Superpowers before its own task and load
  all applicable skills. They may use native helpers, including subagent-driven development and parallel investigation. A
  skill grants no new task, permission, model budget or background work. Use approved models.
- A child agent may do only what the seat's roles, the parent's current assignment, its named task and paths, and project
  and host limits all allow. Give it these limits, the checks and only its part of a shared plan. An assignment to verify
  does not authorize implementation. Respect stricter roles, including no further dispatch.
- With Paseo, follow the project's dispatch guide for peer requests, deadlines and final reports. Do not send to yourself.
- Leave blocked work with its owner and report it. Never silently reassign a seat or model.
- Internal checks, such as builder checks and final skill reviews, cannot replace an assigned reviewer, blind acceptance
  or independent PR review. Reviewer seats inspect the diff and existing logs and must not run test fixtures that write
  Git.
- Offer the visual companion the way the skill describes. Telemetry stays off with `SUPERPOWERS_DISABLE_TELEMETRY=1`. The
  installer sets it for Claude Code. On other hosts set it in the environment before starting the companion.

## Written design and plan

**No spec needed.** Skip the spec when none was requested and the user saw and accepted the complete actual edits in one
message. A summary does not qualify. A single seat can then skip the plan too. Several seats still need the plan and
assignment below, with the accepted edits included or linked where all of them can read the exact text. Work beyond those
edits returns to normal approval. Assignment boundaries, Git limits and independent review of the full range before push
still apply.

**Individual spec.** Present the draft directly to the user for approval before marking it `current` and planning. All
required independent reviews still apply.

**Team spec.** Name a reviewer who is not the author before brainstorming.

1. Chat approval allows writing the spec. Record it as `draft`, send the written version to the reviewer seat and stop
   here. Resolve required changes and get the revised text reviewed.
2. Present the written spec and review together for user approval. A clean review with no required changes suffices only
   under an explicit advance instruction. New requirements, substantive decisions not shown in chat and substantive
   revisions still need the user's approval.
3. Mark the approved spec `current` before writing the plan.

Keep drafts under review unchanged until feedback arrives or you withdraw the request.

**Plan.** Register it as `draft`, get user approval, then mark it `current`. Confirm implementation is authorized before
starting. For team tasks, insert the assignment directly below the native plan header. Omit the spec review field when
the spec was waived.

> **Mercury assignment** (takes precedence over REQUIRED SUB-SKILL above).
> Issue: project task link. Integrator: owning seat. Spec review: non-author seat.
>
> | Task | Seat | Skill | Files | Checks | Dependencies |
> |---|---|---|---|---|---|
> | 1. Implement | Builder | test-driven-development | Named write paths | Targeted tests | Approved plan |
> | 2. Review | Reviewer | none (read-only role) | Frozen diff | Acceptance criteria | Task 1 committed |

**Running the plan.** After the user approves the plan, the integrator does its own tasks locally and hands each other
task to its seat, naming the skill, files, checks and starting commit. With Paseo, send one request per task. Tasks may
run at the same time when their dependencies are met and their files do not overlap. Freeze a candidate while it is
reviewed or accepted. Start Claude Code seats at the root of the main checkout or a worktree, not in a subfolder, so they
load the project settings.

The seat returns its result, evidence and the plugin's own task record. The integrator checks them, commits changes or
settles a read-only result, updates the plan and sends the next task. A failed result goes back to its seat. On resume or
takeover, reread the Issue and assignment, reconcile requests and corrections, and do not dispatch work already in
flight.

**Records.** Keep the short plan, progress and decisions in the Issue, and private content out of public documents.

- Without `kb`, the Issue is the source of truth for specs, plans and their status. Even with the plugin installed, do
  steps that need a local spec or plan manually from the approved Issue text and record the checks there.
- With `kb`, link detailed specs and plans in `docs/superpowers/specs/` and `docs/superpowers/plans/` from the Issue.
  Index each one in the same commit. Later fold its conclusions into the KB and remove it.
  `.mercury/packs/kb/docs/kb-conventions.md` describes both steps.

## Git and handback

Only the task's PR integrator writes Git, including local commits for specs, plans and fixes. Before edits it prepares or
confirms the assigned branch and worktree where user and project rules require (under `.worktrees/` in Mercury). Use the
project's controlled entry and its PR and worktree procedures. Do not let skills create nested worktrees, switch
branches, merge locally, discard a branch or publish.

- **Hand out.** Pass each implementer its files, starting commit and checks. Explicitly exclude Git writes.
- **Commit step in a skill.** Return paths and results to the integrator. Wait for the corresponding commit range before
  generating a review package. Reject a range containing unrelated changes.
- **Return or interruption.** Reconcile the ledger, test logs, reported commits, actual diff, index and
  `git log base..HEAD`. Reviewers spot-check these records. Before reassigning files, confirm the previous writer stopped
  and handed back. Quiet files alone prove nothing.
- **Commit and push.** Stage explicit files only, inspect the complete staged diff, run required checks and any
  pre-commit review, then use the project entry. With `git-safe`, mark that snapshot before committing the whole index.
  Preserve mixed edits and unrelated staging: pause the affected commit and coordinate with the owner. Before push,
  obtain independent review of the full publishing range.
- **Exceeded scope.** When a helper or seat exceeded its scope, stop the affected work and withhold publication. Preserve
  and assess each commit with its owner, including content hidden by later fixes. Never reset or rewrite history. Correct
  with new controlled commits and renewed review. A late review cannot satisfy a missed pre-commit gate: use authorized
  recovery or report the block to the project owner. Record deviations in the PR, improve the instructions and follow
  existing reporting duties.
- Preserve handoff evidence before retiring local `.superpowers/` records.

## Helper scripts

Use only the six [verified paths](../UPSTREAM.md#helper-permissions), in the approved worktree, with outputs inside this
plan's ignored workspace. Use `task-done` only for the plan's authorized check command, and verify the actual arguments
first, because a host may see only the outer command. Never route a forbidden command through a helper. If denied, report
the missing check, keep the original evidence and do not bypass the refusal. A ledger entry alone is not verification.

## If the skills are missing

Tell the user which host lacks the skills and ask them to check again in a resumed or new session at the project root.
Until then follow this workflow manually. A subagent or short-lived worker says so in its final reply. Do not start
another session yourself, skip the rules silently, or change settings or permissions to load the plugin. The user of that
computer handles installation and repair.

Likely causes: the host is still downloading the plugin, the project is not trusted there yet, or Claude Code was started
below the project root ([it reads project settings only from the folder it starts in](https://code.claude.com/docs/en/settings)).

On Claude Code, Mercury's read-only roles (reviewer, acceptance, design, research) have no skill tool. They follow their
role file and do not report missing skills.
