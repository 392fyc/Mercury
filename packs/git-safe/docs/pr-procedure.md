# PR procedure

How a pull request goes from opened to merged in a project that installs the git-safe pack (Mercury #773, user
decision of 2026-11-10). It applies to every such project; a project's own rules may add conditions but do not
remove these.

## Who does what

- **The main agent** is the session working with the user. Opening a pull request puts it on this procedure: it
  carries the pull request through review, repairs, the Argus review and the merge without asking for a separate
  go-ahead, and reports the result afterwards.
- **Subagents** implement or review. They never merge. A subagent that produced a pull request hands it back to the
  main agent with its branch, head commit and evidence.
- **Argus** is an advisory reviewer: it comments, never approves or requests changes, and reviews only when someone
  comments `@argus-review review`. Each run costs money from a monthly budget. Where Argus is not installed on the
  repository, the pull request says so and step 3 is treated as a review that did not come.

## Steps

1. **Independent review.** An independent native subagent (`mercury-reviewer` on Claude Code) reviews the exact head
   with the complete pull request diff. Repair blocking findings; a repair changes the head, so the changed head gets
   a new review focused on the delta. Record the result outside the repository, or in local records Git ignores, as a
   receipt with `repository`,
   `pull_request`, `head`, `verdict`, `reviewer`, `agent_id`, `reviewed_at` and `findings`; `verdict=pass` and
   `findings=[]` only when no blocking finding remains. A receipt is not an approval and grants nothing.
   - Where the project dispatches agents through Paseo (the `paseo` pack), a reviewer agent created in Paseo may
     give this review instead (Mercury #831). The main agent creates it with the pack's read-only reviewer template
     (`mercury-dispatch.md`); its receipt has `reviewer=paseo-agent` and the Paseo agent's ID as `agent_id`, and
     `pre-merge` checks it like a native one: the guard checks the record only. Otherwise `reviewer=native-subagent`.
   - **Review-exempt paths** (Mercury #833, user decision of 2026-12-01). A project may list directory prefixes in
     `params.review_exempt_paths` of `.mercury/config.json` (none by default, which keeps the rule above for every
     commit). Commits made after a passing review that change only files under those prefixes need no new review:
     `pre-merge` accepts the earlier receipt when its head is an ancestor of the current head and every file changed
     since then (`git diff --name-only --no-renames`, submodule pointers included) lies under a prefix that the
     reviewed commit's `.mercury/config.json` lists, with no merge commit in between, and prints those files.
     Anything else, including any sync with the integration branch, needs a review of the new head, and so does an
     instruction file (`AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `CLAUDE.local.md`) or a path with a
     segment that starts with a dot (such as `.claude/` or `.gitattributes`), even under a listed prefix. List
     only tests and documents that are not rule text; code, scripts, guards, CI workflows and rule text always get
     the review.
2. **CI.** Every check on the head has succeeded. Missing, skipped, failed or unfinished checks are not success.
   - Locally, run the project's quick checks and the tests related to the change; the full suites run in CI, which
     must pass in full (Mercury #833, user decision of 2026-12-01). Run a full suite locally only for what CI does
     not cover.
3. **Argus on the final head.** When steps 1 and 2 hold, comment `@argus-review review` once. Wait for Argus's review
   of that head with a deadline (15 minutes); if it does not arrive, or Argus reports that its budget is used up,
   say so in the pull request and continue: Argus is advisory.
   - **A small pull request may skip Argus** (Mercury #833, user decision of 2026-11-30): one that changes only the
     progress page, indexes or typos, or only documentation without changing what any rule says. Its body says in
     one sentence that Argus was skipped and why. A pull request that changes code, scripts, guards or CI workflows,
     or rule text (the instruction files such as `AGENTS.md`, `CLAUDE.md` and `.claude/rules/`, role files, pack
     documents) always runs Argus.
   - When Argus reports that a run failed (for example that the model call timed out), do not comment
     `@argus-review review` again with nothing changed: the same run can fail the same way, and a failed run may
     still be billed (Mercury #796). Find the cause first, for example the size of the diff or a limit of Argus itself.
     If you can change something that addresses the cause, change it and run once more. If nothing can be changed,
     or when that run fails too, write the failure and its cause in the pull request and continue as for a review
     that did not arrive, or, when the review matters for this pull request, ask the user whether to pay for another
     run.
   - For a model call that timed out, the change can be one of two settings Argus takes for a single run in the
     trigger comment: `@argus-review review --config.ai_timeout=<seconds>` (60 to 900; a longer timeout reserves more
     of the budget) or `--config.reasoning_effort=<level>` with a lower level the deployment allows, for example
     `medium`. Use one of them for that rerun and say in the pull request which. Argus refuses any other setting in
     the comment before it calls the model.
   - Handle every finding: fix it, or reply in its thread with the evidence why it does not apply. A finding
     outside the local guards' threat model is answered as "What the local guards protect against" below says.
   - A reply is judged at once: Argus answers in the thread and resolves it if it accepts the reply. Wait for that
     answer (with the same deadline); do not start another review for a reply.
   - A finding fixed by a commit is resolved only when Argus runs again: after any commit that answers a finding,
     comment `@argus-review review` once more on the new head. A commit that changes logic first goes back to
     step 1 for an independent review of the new head.
   - Never resolve a review thread yourself. The only exceptions: you verified that Argus is malfunctioning and
     wrote the evidence in the pull request, or a person allowed it.
4. **Merge gates.** All of these hold on the head to be merged:
   - the receipt from step 1 is for this exact head, or for an earlier one under the review-exempt paths of step 1,
     with `verdict=pass` and `findings=[]`;
   - Argus reviewed this exact head, or the pull request says why it did not (deadline passed, budget used up,
     the run failed, not installed, or a small pull request that step 3 lets skip Argus). Any change of head after step 3, for whatever reason (a repair, a sync with
     the integration branch), goes back to step 3;
   - every CI check succeeded;
   - no review thread is unresolved, and no `CHANGES_REQUESTED` review is in effect;
   - `guard.ps1 pre-merge -PullRequestNumber <n> -NativeReviewReceipt <absolute path>` passes;
   - the branch protection is satisfied without `--admin`.
5. **Merge.** `gh pr merge <n> --squash --match-head-commit <head checked in step 4>` (a release into a default branch that
   is not the integration branch is merged differently, see the next section). Never `--admin`, never auto-merge, never
   a force push, never a change to branch protection to get a merge through. Recheck head, checks and threads right
   before merging. Then clean up the worktree and branch under the project's worktree rules and report.

## What the local guards protect against

The local guards (`git-safe.ps1`, `guard.ps1`, and the write guard of read-only roles where the project installs
them) keep cooperating agents from mistakes: pushing to a protected branch, merging without the review, the checks or
the Argus step, staging or committing what should not be committed. They are not a security boundary
(Mercury #836, user decision of 2026-11-30). Outside their scope:

- an agent that sets out to get around a guard;
- a local Git configuration or remote that someone changed on purpose, or that uses unusual settings such as several
  values for one key;
- local untracked or ignored files that change what a check or a review shows;
- a case that needs several such abnormal conditions at once.

A review finding (from Argus or any other reviewer) that falls only within this list is answered in its thread with
one sentence saying it is outside the threat model, citing this section; no code changes. That counts as handling
the finding. The rules of step 3 still hold: every thread must be resolved, and agents do not resolve threads
themselves; when Argus does not resolve such a thread after the reply, ask the user to resolve it.

## Pull requests into a default branch that is not the integration branch

A project may integrate on one branch and keep another as the repository's default branch; GitHub reads workflow
schedules only from the default branch, so such a project releases there from time to time. The same steps and gates
apply, with these differences (Mercury #793):

- `guard.ps1 pre-merge` with a receipt accepts the integration branch and the repository's default branch as the base
  of a pull request, and no other branch.
- The pull request's branch is cut from the integration branch, so that it carries the installed scripts: `pre-merge`
  checks the work tree that holds it against the pull request's head. A branch cut from a default branch that does not
  carry the pack cannot be checked; release the integration branch instead of patching the default branch.
- When the default branch has commits the integration branch lacks, `git-safe.ps1 merge origin/<default branch>` brings
  them into the release branch (uncommitted, concluded like `sync`).
- Merge a release of the integration branch with `gh pr merge <n> --merge --match-head-commit <checked head>`, not
  `--squash`: a squash would leave the default branch without the integration branch's commits, so a later release
  can conflict with content an earlier one already delivered. The repository must allow merge commits for this.

## When to stop and ask the user

- A gate can only pass by changing protection, rules or the procedure itself.
- A finding needs a product, design or rule decision that the project reserves for the user.
- The pull request does something the project's rules require explicit authorization for (credentials, external or
  production writes, publication, spending beyond an agreed budget), or a project rule reserves its merge for the
  user (for example an emergency-escalation pull request under the lanes pack, which the user decides).
- Argus threads stay unresolved after two further review runs, Argus's budget is used up while threads are still
  unresolved, or two repair rounds made no progress.

Commenting `@argus-review review` and replying in Argus threads on a pull request the main agent opened, or one its
own subagent handed back, are steps of this procedure and need no separate authorization; other external comments
still do.
