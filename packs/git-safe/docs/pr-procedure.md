# PR procedure

How a pull request goes from opened to merged in a project that installs the git-safe pack (Mercury #773, user
decision of 2026-11-10). It applies to every such project; a project's own rules may add conditions but do not
remove these.

## Who does what

- **The integrating agent** is the agent assigned integration and Git writes in its starting prompt or, where
  a project rule allows it, directly by the user in its own session for one task before its first Git write. It integrates the pull requests it opened or was handed; any other pull request is integrated by the user-facing session that owns it.
  The integrating agent carries its pull request through review, repairs, Argus, and merge and reports the result.
  It finishes or closes its open pull requests before handing over the role. If the user explicitly hands an open
  pull request to the successor, the successor confirms its current head, obtains a fresh independent review
  receipt for that head, and passes every gate before merging.
- **Subagents** implement or review. They never merge. A subagent that produced a pull request hands it back to the
  integrating agent with its branch, head commit and evidence.
- **Argus** is advisory: the [Mercury Argus README](https://github.com/392fyc/Argus/blob/master/README.md) says its
  reviews are GitHub comments and never approve or block a merge. It documents on-request reviews with
  `@argus-review review`; opening a PR or pushing starts nothing in that deployment, although a repository setting
  can enable a push trigger. The same README says every run costs money and describes a monthly spend cap set by the
  deployment owner. These details describe the documented Mercury deployment, not every
  Argus installation. Where Argus is not installed on the repository, the pull request says so and step 3 is treated
  as a review that did not come.

## PR description and scope

Projects that select `kb` record actual changes, deviations from the Issue plan and a result for
each acceptance criterion in task PRs, as described in the installed KB conventions.
Automatic Mercury update PRs use the deploy workflow and its own verification procedure.

Every pull request using this pack has exactly one `Open:` entry. Use either `Open: none`, or put `Open:` on its own line followed by one or more single-line bullets in this form:

```text
Open:
- <item> — <Issue reference>; out of scope because <reason>.
```

An Issue reference is `#<number>`, `owner/repo#<number>`, or a full `https://github.com/owner/repo/issues/<number>` URL. In-scope items never go in `Open:`. Finish known in-scope issues and in-scope review findings in the same PR; join problems with the same root cause to that PR. If an in-scope item needs a user decision, stop before merge and ask; after the decision, finish the item in the same PR. `Open:` is only for genuinely out-of-scope items, each with an Issue reference and the reason it is out of scope.

Blank lines between `Open:` list items are ignored; the list ends at the first nonblank line that is not a `- ` item. Every item before that boundary is checked.

The guard strips HTML comments and matches `Open:` at the start of a line. A matching line inside a fenced code
block also counts. The guard accepts `#<number>` without looking up whether it names an Issue or a pull request.
Checking fenced examples or looking up references is outside the local guard's threat model.

## Steps

1. **Independent review.** An independent native subagent (`mercury-reviewer` on Claude Code) reviews the exact head
   with the complete pull request diff. Repair blocking findings; a repair changes the head, so the changed head gets
   a new review focused on the delta. Record the result outside the repository, or in local records Git ignores, as a
   receipt with `repository`,
   `pull_request`, `head`, `verdict`, `reviewer`, `agent_id`, `reviewed_at` and `findings`; `verdict=pass` and
   `findings=[]` only when no blocking finding remains. A receipt is not an approval and grants nothing.
   - Where the project dispatches agents through Paseo (the `paseo` pack), a reviewer agent created in Paseo may
     give this review instead (Mercury #831). The integrating agent creates it with the pack's read-only reviewer template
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
3. **Argus on the final head.** When steps 1 and 2 hold, request a review using the configured Argus trigger (in the
   documented Mercury deployment, comment `@argus-review review`) once. Wait for Argus's review of that head with a
   deadline (15 minutes). Read every review, review comment and pull request comment on the pull request without
   filtering by author: the pull request is the project's own, and a wrong login filter silently finds nothing (in the
   documented deployment Argus writes as `argus-review[bot]`). Use `gh api --paginate`, because these endpoints
   return 30 items per page by default.
   If the review does not arrive, or Argus reports that its budget is used up,
   say so in the pull request and continue: Argus is advisory. After Argus has reviewed a head, do not run it again
   for later commits when every file those commits change is review-exempt as step 1 defines it (an instruction
   file or a path with a segment that starts with a dot never is); state in one sentence in
   the pull request that this procedure did not request another Argus run because those commits changed only
   review-exempt files. This procedure cannot prevent a separately configured Argus automatic trigger. Any later commit
   that changes a file that is not review-exempt, and any merge commit since the Argus-reviewed head (a sync), needs
   an Argus review of the new head.
   - **A small pull request may skip Argus** (Mercury #833, user decision of 2026-11-30): one that changes only
     indexes or typos, or only documentation without changing what any rule says. Its body says in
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
   - A human reply is not itself a request for another review under this procedure. The Argus README says a prior
     finding is not repeated when a person replies or Argus judges a reply; the public documentation does not say
     whether a reply alone starts that judging path or how quickly it responds. Those trigger and timing details are
     **unverified**.
     Wait with the stated deadline; if no answer arrives, the thread stays subject to the merge gate and the stop rules.
   - This procedure treats a finding fixed by a commit as handled after Argus reviews the resulting head, unless every
     changed file is review-exempt as step 1 defines it and no merge commit follows the Argus-reviewed head; for an exempt commit, do not request another Argus run and state
     the reason in one sentence in the pull request. The merge gate still requires no unresolved thread; if one stays
     open, stop before merge and ask the user to resolve it or authorize its resolution. A commit that changes logic
     first goes back to step 1 for an independent review of the new head.
   - Never resolve a review thread yourself. The only exceptions: you verified that Argus is malfunctioning and
     wrote the evidence in the pull request, or a person allowed it.
4. **Merge gates.** All of these hold on the head to be merged:
   - the receipt from step 1 is for this exact head, or for an earlier one under the review-exempt paths of step 1,
     with `verdict=pass` and `findings=[]`;
   - Argus reviewed this exact head, or reviewed an earlier head and the pull request states in one sentence that every
     later commit changed only review-exempt files, or the pull request says why Argus did not review (deadline passed,
     budget used up, the run failed, not installed, or a small pull request that step 3 lets skip Argus). A later commit
     that changes a file that is not review-exempt as step 1 defines it, or any merge commit since the Argus-reviewed
     head, needs an Argus review of the new head;
   - the pull request description has the `Open:` entry and every listed item meets the format and scope rule above;
   - every CI check succeeded;
   - no review thread is unresolved, and no `CHANGES_REQUESTED` review is in effect;
   - `guard.ps1 pre-merge -PullRequestNumber <n> -NativeReviewReceipt <absolute path>` passes;
   - the branch protection is satisfied without `--admin`.
5. **Merge.** `gh pr merge <n> --squash --match-head-commit <head checked in step 4>` (a release into a default branch that
   is not the integration branch is merged differently, see the next section). Never `--admin`, never auto-merge, never
   a force push, never a change to branch protection to get a merge through. Recheck head, checks and threads right
   before merging. Run the git-safe read-only worktree audit at closeout, including the PR lookup when available.
   After the owners have released the exact checkout and branch tip, use the project's guarded retirement entry
   for eligible Git worktrees and branches. Keep unreleased, dirty or unverified work and report why. Record
   the owner of temporary task evidence and apply the project's archive and cleanup rules to those directories.
   See [Leftover inventory](worktree-audit.md).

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
  user.
- Argus threads stay unresolved after two further review runs, Argus's budget is used up while threads are still
  unresolved, or two repair rounds made no progress.

Commenting `@argus-review review` and replying in Argus threads on a pull request the integrating agent opened,
received from its own subagent, or received by explicit user handover are steps of this procedure and need no separate authorization; other external comments
still do.
