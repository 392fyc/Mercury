# Working with Superpowers

Use the [pinned native plugin](../UPSTREAM.md). Read applicable rules, decisions and the project's KB entry if present.
Carry forward earlier results and requirements added in conversation. Check
external facts against their sources. These rules take precedence over conflicting skill steps.
Where a project has no issue tracker and no Issue requirement, use its approved local task
record wherever this guide says Issue, including approval status and verification results.

## If the skills are missing

The host may still be downloading the plugin, or the project is not trusted there yet. Claude Code also
lacks the skills when it is started below the project root, because it
[reads the project settings only from the folder it starts in](https://code.claude.com/docs/en/settings).
Tell the user which host lacks the skills and ask them to check again in a resumed or new session at the
project root. Until then follow this workflow manually. A subagent or short-lived worker says so in its
final reply. Do not start another session yourself, skip the rules silently, or change settings or permissions
to load the plugin. The user of that computer handles installation and repair.

On Claude Code, Mercury's read-only roles (reviewer, acceptance, design, research) have no skill tool.
They follow their role file and do not report missing skills.

## Who does the work

- A user assignment or approved plan defines team work. Missing labels do not cancel assignments.
  Check the Issue, plan and request records. Hold only the unclear part. For individual work use
  the native workflow within the same authorization, Git and project limits.
- Assign work to the responsible seats first. Before starting their own tasks, seats and their
  subagents must check Superpowers and load all applicable skills. They may use native helpers,
  including subagent-driven development and parallel investigation. A skill grants no new task, permission, model budget or background work.
  Use approved models. Offer the visual companion the way the skill describes. Telemetry stays off through
  `SUPERPOWERS_DISABLE_TELEMETRY=1`. The installer sets it for Claude Code. Set it in the environment
  on other hosts before starting the companion.
- Each child inherits at most the intersection of the seat's roles, the parent's current assignment,
  its named task and paths, and project and host limits. Pass these limits and the checks explicitly.
  Give it only its part of a shared plan. An assignment to verify does not authorize implementation.
  Respect stricter roles, including no further dispatch where required.
- With Paseo, use the project's dispatch guide for peer requests, deadlines and final reports. Do not
  send to yourself. Leave blocked work with its owner and report it. Never silently reassign a
  seat or model. Internal checks (including builder checks and final skill reviews) cannot replace
  an assigned reviewer, blind acceptance or independent PR review.
  Reviewer seats inspect the diff and existing logs and must not run test fixtures that write Git.

## Written design and plan

If no spec was requested and the user saw and accepted the complete actual edits in one message,
skip the spec. A summary does not qualify. A single seat can then skip the plan too. When work
needs several seats, still write the plan and assignment below. Include the accepted edits or
link to the exact text where all assignees can read it. For work beyond those edits, return to
the normal approval process. Assignment boundaries, Git limits and independent review of
the full range before push still apply.

Keep drafts under review unchanged until feedback arrives or you withdraw the request.
For an individual task needing a spec, present the draft directly to the user for approval
before marking it `current` and planning. All required independent reviews still apply.

Only team specs use the following seat review. Name a non-author reviewer before brainstorming.

1. Chat approval allows writing the spec. Record it as `draft` and send the written version to the
   reviewer seat. Stop here. Resolve required changes and get the revised text reviewed.
2. Present the written spec and review together for user approval. Only an explicit advance
   instruction may make a clean review with no required changes sufficient. New requirements,
   substantive decisions not shown in chat or substantive revisions still need the user's approval.
3. Mark the approved spec `current` before writing the plan.

Register each plan as `draft`, get user approval, then mark it `current`. Confirm implementation
is authorized before starting. For team tasks, insert the assignment directly below the native
plan header. Omit the spec review field when the spec was waived.

> **Mercury assignment** (takes precedence over REQUIRED SUB-SKILL above).
> Issue: project task link. Integrator: owning seat. Spec review: non-author seat.
>
> | Task | Seat | Skill | Files | Checks | Dependencies |
> |---|---|---|---|---|---|
> | 1. Implement | Builder | test-driven-development | Named write paths | Targeted tests | Approved plan |
> | 2. Review | Reviewer | none (read-only role) | Frozen diff | Acceptance criteria | Task 1 committed |

After the user approves the plan, the integrator hands each task that belongs to another seat to that seat
and names the skill, files, checks and starting commit. With Paseo, send one request per task.
Start Claude Code seats at the root of the main checkout or a worktree, not in a subfolder, so they
load the project settings.
The integrator does its own tasks locally. Tasks may run at the same time when their dependencies are met
and their files do not overlap. Freeze a candidate while it is reviewed or accepted. The seat returns its
result, evidence and the plugin's own task record. The integrator checks them, commits changes or settles
a read-only result, updates the plan and sends the next task. A result that fails goes back to its seat.

Keep the short plan, progress and decisions in the Issue. Keep private content out of public documents.

- Without `kb`, the Issue is the source of truth for specs, plans and their status. Even with the
  plugin installed, perform steps requiring a local spec or plan manually from the approved Issue text
  and record checks there.
- With `kb`, link the detailed specs and plans from the Issue to `docs/superpowers/specs/` and
  `docs/superpowers/plans/`. In the same commit link each document in its directory's README with
  status and when to read it. Link subdirectories from parent indexes. Fold durable conclusions into
  the KB with limits and a fixed source link. Remove spent plans and stale links in the same PR.

On resume or takeover reread the Issue and assignment, reconcile requests and corrections, and
do not dispatch work already in flight.

## Git and handback

Only the task's PR integrator writes Git, including local commits for specs, plans and fixes.
Before edits the integrator prepares or confirms the assigned branch and worktree at the location
required by user and project rules (under `.worktrees/` in Mercury).
Use the project's controlled entry. Do not let skills create nested worktrees, switch branches,
merge locally, discard a branch or publish. Follow the project PR and worktree procedures.

- Pass each implementer its files, starting commit and checks. Explicitly exclude Git writes.
  At a commit step return paths and results to the integrator. Wait for the corresponding commit
  range before generating a review package. Reject a range containing unrelated changes.
- On return or interruption reconcile the ledger, test logs, reported commits, actual diff,
  index and `git log base..HEAD`. Reviewers spot-check these records. Confirm the previous writer
  stopped and handed back before reassigning files. Quiet files alone prove nothing.
- Preserve mixed edits and unrelated staging. Pause the affected commit and coordinate with the owner.
  Stage explicit files only, inspect the complete staged diff, run required checks and any pre-commit
  review, then use the project entry. With `git-safe`, mark that snapshot before committing the whole
  index. Obtain independent review of the full publishing range before push.
- If a helper or seat exceeded scope, stop the affected work and withhold publication. Preserve and
  assess each commit with its owner, including content hidden by later fixes. Never reset or rewrite
  history. Corrections use new controlled commits and renewed review. A late review cannot satisfy
  a missed pre-commit gate. Use authorized recovery or report the block to the project owner.
  Record deviations in the PR, improve the instructions and follow existing reporting duties.
  Preserve handoff evidence before retiring local `.superpowers/` records.

## Helper scripts

Use only the six [verified paths](../UPSTREAM.md#helper-permissions) in the approved worktree.
Keep outputs inside this plan's ignored workspace. Use `task-done` only for the plan's authorized
check command. Verify the actual arguments first. A host may see only the outer command.
Never route a forbidden command through a helper. If denied, report the missing check and keep
the original evidence. Do not bypass a refusal or count a ledger entry alone as verification.
