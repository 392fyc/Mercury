# Task and evidence contract

Installed by Mercury (pack `core`) at `.mercury/packs/core/docs/mercury-task-contract.md`; do not edit the installed copy.

The project chooses its execution and publication policy. The starting prompt names each agent's roles. A single
executor may handle routine work. The integration role includes Git writes. An agent with it integrates the pull
requests it opened or was handed. Any other pull request is integrated by the user-facing session that owns it.

Before starting, check the Superpowers skills and load each one that applies, in subagents too. Follow
`.mercury/packs/superpowers/docs/workflow.md`. Project and host limits still apply.

## Task input

State the objective, acceptance criteria, relevant contracts, allowed write paths and required verification. Add:

- for delegated repository work, the target repository, branch or worktree, and starting revision;
- when relevant, forbidden paths, protected state and dependencies;
- a task identifier when the project or coordinating agent requires one;
- when the project keeps a knowledge base (KB), the KB documents that govern the task.

Read those KB documents before editing. In the same change, update the affected rules, guides, decisions and evidence
and delete outdated content and its links, or explain why there is no KB impact. Where the project selects `kb`, follow
“Task record” in `.mercury/packs/kb/docs/kb-conventions.md`.

Resolve routine details from the repository. Report an ambiguity, or a changed branch, HEAD or governing contract, when
it can materially change the result, and pause dependent writes until it is resolved. Preserve concurrent work.

Commit or publish only when the assignment explicitly includes that action and its review and guarded Git requirements
are met (“Review and completion” says when the review is due). A passed review is not permission to publish.

### Questions to the user

Look for the answer first in the project's rules, decision record, brief and the KB page for the subject.

- Apply an answer that exists. Do not ask again.
- What the user said to do later stays deferred. Record the user's words and the condition for taking it up, and do not
  raise it before that condition holds.
- Decide what the rules leave to you, and label it as your inference.
- Another agent's statement that no decision exists is a claim to check. When you rewrite or hand over notes, check old
  open items against the record first and do not turn them into new questions.
- A question that remains names the work it blocks and the places searched.

Keep each genuine choice in the task record with its owner and the affected work. The agent speaking to the user
presents the current behavior, why the choice matters now, the options and consequences, its recommendation, which step
waits and which work can proceed meanwhile. Later reminders and handoffs carry that context and any changed facts. Peer
updates need not repeat it. Apply the answer once, record it against the choice and remove the pending question.

## Explanation and reasoning

These rules bind the main agent and every subagent, in Codex and Claude Code. Restate both when delegating to an agent
that does not load them, including one that works in another repository or directory with its own instructions.

- **Explain for a reader outside the task,** in explanations, reports, reviews and handoffs. Use plain words, define
  each unfamiliar term, start from what the reader already knows, and back each point with a concrete example or the
  actual evidence. A point you cannot explain simply is a gap: close it from the source or mark it unresolved.
- **Reason from first principles** in research, design and investigation. Start from the goal, the hard constraints and
  facts verified in primary sources or by direct observation. Conventions, analogies, existing implementations, earlier
  conclusions and other agents' claims are hypotheses. State the assumptions a conclusion depends on, check them in
  proportion to risk and label what rests on unverified ones. Evidence that still applies counts as verified fact. User
  decisions and authorization are constraints, not hypotheses.

## Scope, verification, and completion

- Derive acceptance criteria, allowed write paths and required checks from the user's objective and governing contracts.
  Do not invent criteria to justify speculative hardening. A short task needs no separate plan file.
- An improvement that the user did not ask for must solve a problem from real use: the problem happened, or you can
  reproduce it in the way the project is really used, inside its threat model. “This could go wrong” is not enough.
  Prefer deleting something or using an existing setting to adding code. Before you add a feature, setting or module
  that the user did not ask for, get the user's decision and give the reason and the cost.
- Organize work into coherent, independently verifiable outcomes, not one delegation or review cycle per line, field or
  assertion.
- Add tests only for a stated requirement, a reproduced defect, or a concrete failure reachable through the changed
  behavior. For reversible, low-impact edits, avoid tests that merely mirror the implementation. Existing required
  checks and relevant security or data-integrity tests remain mandatory.
- Run the quick checks and the tests related to the change locally. Where the project has CI, the full suites run there
  and must pass in full; run a full suite locally only for what CI does not cover.
- Once required checks pass, repeat or broaden them only for changed inputs, failures or an unresolved concern backed by
  evidence. Reuse a result only while its code, inputs and relevant environment still apply. Recheck mutable publication
  state at the required delivery gate.
- Record out-of-scope observations without investigating or implementing them. If one prevents the authorized objective,
  explain the dependency and the smallest scope decision needed, and continue work that does not depend on it.
- Judge progress by the requested outcome, not by the number of tests, receipts, hashes or review rounds. After two
  consecutive repair rounds without progress, reassess the approach before continuing. Use a simpler in-scope approach
  when justified. Request a decision only when authorization, a governing contract or a material missing choice prevents
  sound progress.
- Run provenance or hash checks when an import, installation, upgrade, synchronization, publication or evidence-backed
  drift investigation requires them. Use the governing verifier and its stated threat model. Without a task-relevant
  reason, do not rebuild an equivalent verifier, broaden compatibility guarantees or re-audit unchanged layers. Preserve
  required exact-byte checks, review-to-candidate binding and shared-file write preconditions.
- When the task is complete (“Review and completion”), perform the authorized delivery steps and report the result.
  Optional improvements do not extend the task.

## Waiting on long-running work

Give every wait a deadline, about twice the expected duration, and state it. The host may not end a wait for you
(Mercury #706). Claude Code limits background commands only in unattended sessions (`-p`, Agent SDK, CI, cloud). A
foreground command that reaches its timeout continues in the background. A waiting subagent uses no turns, so `maxTurns`
does not stop it.

Bounded forms:

- Bash: put `timeout <seconds>` (not 0, which means no limit) directly in front of the command that waits, as in
  `timeout 900 bash -c 'until [ -f out/done ]; do sleep 5; done'`. Commands that run until stopped need it too, such as
  `tail -f`, `docker logs -f` and `gh run watch`. Or write a loop whose condition compares `$SECONDS`,
  `date +%s`, `date +%H%M` or `date +%H:%M` with an end time.
- PowerShell: `$end = (Get-Date).AddMinutes(15); while (-not (Test-Path out/done) -and (Get-Date) -lt $end) { Start-Sleep 5 }`,
  or `-Timeout` on `Wait-Job` and `Wait-Process`. There `timeout` is Windows' `timeout.exe`, which bounds nothing.
- Claude Code `Monitor` with `timeout_ms`, at most 30 minutes.

Rules while waiting:

- A command started in the background reports its own exit. Wait for that notice; do not poll its output file for a
  pattern. When a separate wait is unavoidable, its end condition includes the command's exit (for example the host's
  `exited with code` line) and every failure state, never only a count of success lines.
- At the deadline, stop and report that the work did not finish, with the last output. Wait again or longer only for a
  stated reason.
- A delegation that may wait states the deadline. Before reporting completion, list the background tasks you and your
  subagents started, stop each one that is past its deadline or no longer needed, and report what was stopped.

**Guard.** In every Claude role Mercury generates, a hook refuses Bash and PowerShell waits without a bound and says how
to rephrase them. It accepts a loop whose condition reads the clock, counts up to a number or reads input. It only sees
text: it also refuses quoted text that looks like a wait, and it misses a wrong deadline or an unusual form, such as a
wait inside `python -c`. Mercury does not install it for the main session, other agents or Codex, and it lets everything
through when it cannot run, for example without Python 3.8+. The rules above apply there too. The header of
`.mercury/packs/core/hooks/wait_guard.py` lists what it refuses.

## Evidence

Each criterion needs a reproducible observation: a command and its result, a file-and-line citation, or a runtime
observation. Identify the candidate revision or diff examined. Include the exit status of commands, and the collection
time when the underlying state is mutable. Distinguish direct evidence from inference. Keep failures, skipped checks and
limitations visible.

Never copy credentials, secret-matching text or private content into evidence. In portable records use logical
repository identities and repository-relative paths, without machine paths, tokens, ports or transient process state.

## Implementation receipt

For a routine bounded task, return changed files, criterion-specific evidence, commands and results, the KB documents
read and updated (or “no KB impact”) and limitations. Include branch and commit identifiers when relevant; an
uncommitted candidate is valid.

Use the full receipt for cross-repository work, changes requiring independent review, or a task that explicitly requests
structured exchange:

```json
{
  "task_id": "stable identifier",
  "status": "completed|blocked|failed",
  "target_repository": "logical repository identity",
  "target_branch": "assigned task branch",
  "target_head_before": "full commit identifier",
  "candidate_head": "full commit identifier or null for an uncommitted candidate",
  "contract_summary": [
    {"contract": "path or identifier", "summary": "governing points"}
  ],
  "changed_files": ["repository-relative path"],
  "verification": [
    {"command": "reproducible command", "result": "pass|fail|skipped", "evidence": "concise observation"}
  ],
  "criteria_evidence": [
    {"criterion": "criterion text", "result": "pass|fail|partial", "evidence": ["citation or command result"]}
  ],
  "protected_state": [
    {"subject": "protected path or repository", "result": "unchanged|changed|unverified", "evidence": "concise observation"}
  ],
  "residual_risks": [],
  "escalation_reason": null
}
```

## Review and completion

Finish known in-scope issues and in-scope review findings in the same PR. A concrete problem with the same root cause
joins the existing PR; “no scope widening” does not mean deferring it. If an in-scope item needs a user decision, stop
before merge and ask. Once decided, finish it in the same PR.

Choose the review depth from the task's risk and repository policy. Substantial behavior changes, cross-repository
writes, security or permission changes, and agent instructions or rules require independent review. The task may choose
change review, blind acceptance or both, according to the uncertainty involved. A workflow the user explicitly invokes
or an established task plan requires may specify additional reviewers.

- Independent reviewers inspect the exact candidate and gather fresh evidence. The implementer's self-assessment cannot
  substitute for their evaluation.
- Blind acceptance receives the objective, criteria, candidate, changed files and verification evidence, without
  implementation reasoning.
- A candidate may be committed locally before its review. The review before publication covers the complete base..head
  being published. Content changed after it needs renewed review, except files under the review-exempt paths that the
  git-safe pack's PR procedure allows.

A task is complete when its criteria are satisfied, required verification succeeded, required independent review is done
and its material findings are resolved, and protected state is preserved. If a budget, missing access or an unresolved
requirement prevents that, disclose the gap. Never count a failed, blocked, skipped or unexamined item as passed.
