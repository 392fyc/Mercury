# PR procedure

How a task branch becomes a merged pull request, in every project that installs the git-safe pack. A project's own rules
may add conditions but do not remove these.

`git-safe.ps1` and `guard.ps1` are in `.mercury/packs/git-safe/scripts/`. Run them as
`powershell -ExecutionPolicy Bypass -File <script> <action>`, or through the entry the project names instead. Each acts
on the Git worktree that holds it, not on your current directory, so call the copy in the task worktree. The integration
branch is `params.integration_branch` in `.mercury/config.json`, or `master` when that is unset.

## Who does what

- **The integrating agent** has integration and Git writes assigned in its starting prompt. It integrates the pull
  requests it opened or was handed. Any other pull request is integrated by the user-facing session that owns it. The
  integrating agent carries its pull request through review, repairs, Argus and merge, and reports the result.
- **Handover.** The integrating agent finishes or closes its open pull requests before it hands over the role. An open
  one changes hands only when the user explicitly hands it over. The successor then confirms its current head, obtains a
  fresh independent review receipt for that head, and passes every gate before merging.
- **Subagents** implement or review. They never merge. A subagent that produced a pull request hands it back to the
  integrating agent with its branch, head commit and evidence.
- **Argus** is an advisory review bot: its reviews are GitHub comments and never approve or block a merge. In the
  documented Mercury deployment it runs only on request, and every run costs money ([sources](argus-notes.md)). In
  another repository, verify its actual Argus deployment and repository settings before you rely on that. Where Argus is
  not installed on the repository, the pull request says so, and step 3 counts as a review that did not come.

## Branch, commits and push

### Branch name

`<type>/<purpose>[-<team>][-<agent>]`, for example `feature/TASK-703`, or `fix/guard-premerge-guard-codex` for team
`guard` and agent `codex`.

- `type` is `feature`, `feat`, `fix`, `hotfix`, `docs`, `chore`, `refactor`, `test`, `perf`, `ci` or `build`.
- `purpose` is the task or direction. It starts with a letter or digit and holds letters, digits, `.`, `_` and `-`, with
  no further `/`. Keep it short. There is no length limit.
- Team and agent are optional suffixes, team first, never prefixes: `codex/`, `claude/` and `lane/` are not used.
  `mercury/` is reserved for the update bot.
- Existing branches keep their names, and the guard still accepts the older forms `feature/TASK-<id>` and
  `lane/<lane>/...`. New branches use the form above.

The guard refuses other names. Select an accepted branch before you stage or commit, and do not bypass the guard to use
another name. A tool that creates a branch with another name, such as an automatic worktree, must rename it before the
first commit.

### Commit

1. Stage explicit files, with paths relative to the worktree root: `git-safe.ps1 add <file> [<file>...]`.
2. Inspect the final staged diff and run the required checks.
3. Record the staged snapshot: `guard.ps1 mark-review`. Changed staged content needs a fresh mark. The mark is a
   snapshot, not review evidence.
4. Commit: `git-safe.ps1 commit -Message "<message>"`. For a multi-line message, write a UTF-8 file and use
   `-MessageFile <file>`, which gets the same check. A relative path is taken from the worktree root.

### Push

Local commits may come before the independent review. Before a push, the review that the task's risk and the task contract
(`.mercury/packs/core/docs/mercury-task-contract.md`, "Review and completion") require must cover the complete
`base..head` being pushed, with material findings resolved. Content changed after that review needs renewed review,
except files under the review-exempt paths (step 1).

The first push names the remote and the branch: `git-safe.ps1 push -u origin <branch>`.

### Bring in other commits

| Run | When |
|---|---|
| `git-safe.ps1 sync` | The branch needs the latest `origin/<integration branch>`: the pull request conflicts with it, or the work depends on it. It takes no other base. |
| `git-safe.ps1 pull` | The remote copy of this branch has commits the worktree lacks: a helper pull request merged into it, or a second session's push. It fast-forwards when the local branch has no commits of its own. |
| `git-safe.ps1 merge <branch>` | Another local task branch belongs in this one, such as a helper branch. Write `origin/<branch>` for one on origin. It takes neither the integration branch (use `sync`) nor the current branch (use `pull`). |

All three refuse protected branches, a detached HEAD, uncommitted changes to tracked files and an operation in progress.
They leave a merge uncommitted for you to conclude, and never push or rebase.

1. On conflicts the command lists the files and exits 1. Resolve each one, keeping the intent of both sides, and stage
   it with `git-safe.ps1 add`.
2. Review the merge result, mark it and conclude it with `git-safe.ps1 commit`.
3. If the conflicts cannot be resolved, `git-safe.ps1 abort-sync` abandons the merge and restores the branch. It discards
   everything staged since the merge began, conflict resolutions included, and keeps unstaged edits and untracked files.
   It acts only on a task branch and only on a merge that one of these three commands started.

Raw `git merge` (also `git merge --abort`) and raw `git pull` stay forbidden. History is not rewritten, and there is no
force push.

## PR description and scope

Every pull request has exactly one `Open:` entry. Write `Open: none`, or put `Open:` on its own line and list the
out-of-scope items below it, one line each:

```text
Open:
- <item> — <Issue reference>; out of scope because <reason>.
```

- An Issue reference is `#<number>`, `owner/repo#<number>` or a full `https://github.com/owner/repo/issues/<number>`
  URL.
- In-scope items never go in `Open:`. Finish known in-scope issues and in-scope review findings in the same pull request,
  and join problems with the same root cause to it. If an in-scope item needs a user decision, stop before merge and
  ask. After the decision, finish it in the same pull request.
- The guard checks every item up to the first nonblank line that does not start with `- `. It ignores blank lines and
  HTML comments. A line in a code block that starts with `Open:` counts as an entry too. The guard does not look up
  whether `#<number>` is an Issue or a pull request. Both cases are outside its threat model.

Projects that select `kb` also record the actual changes, deviations from the Issue plan and a result for each
acceptance criterion, as the installed KB conventions describe. There `pre-merge` also requires the Issue reference and
the `KB:` line. Automatic Mercury update pull requests use the deploy workflow and its own verification instead.

## Steps

1. **Independent review.** An independent native subagent (`mercury-reviewer` on Claude Code) reviews the exact head
   with the complete pull request diff. Repair blocking findings. A repair changes the head, so the new head gets a new
   review focused on the delta.

   Record the result as a JSON receipt outside the repository, or in local records that Git ignores. Use `verdict=pass`
   and `findings=[]` only when no blocking finding remains. A receipt is not an approval and grants nothing.

   ```json
   {"repository": "owner/repo", "pull_request": 123, "head": "<full commit ID>", "verdict": "pass",
    "reviewer": "native-subagent", "agent_id": "<reviewer ID>", "reviewed_at": "<time>", "findings": []}
   ```

   **Paseo reviewer.** Where the project uses the `paseo` pack, a reviewer agent created in Paseo may give this review
   instead. The integrating agent creates it with the read-only reviewer template in
   `.mercury/packs/paseo/docs/mercury-dispatch.md`. The receipt then has `reviewer=paseo-agent` and the Paseo agent's ID
   as `agent_id`. The guard checks only the record.

   **Review-exempt paths.** A project may list directory prefixes in `params.review_exempt_paths` of
   `.mercury/config.json`. The default is none, and then every commit needs a review of the new head. Commits after a
   passing review need no new one, and `pre-merge` accepts the earlier receipt and prints the changed files, when:
   - the reviewed head is an ancestor of the current head, with no merge commit in between;
   - every file that any commit since then changed lies under a prefix listed in the reviewed commit's
     `.mercury/config.json`. A change that a later commit undoes still counts, and so does a submodule pointer.

   Never exempt, even under a listed prefix: an instruction file (`AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`,
   `CLAUDE.local.md`) and any path with a segment that starts with a dot, such as `.claude/` or `.gitattributes`.
   Anything else, including any sync with the integration branch, needs a review of the new head. List only tests and
   documents that are not rule text. Code, scripts, guards, CI workflows and rule text always get the review.
2. **CI.** Every check on the head has succeeded. Missing, skipped, failed or unfinished checks are not success.
   Locally, run the project's quick checks and the tests related to the change. The full suites run in CI and must pass
   in full. Run a full suite locally only for what CI does not cover.
3. **Argus on the final head.** When steps 1 and 2 hold:
   1. Request one review with the configured trigger. In the documented Mercury deployment, comment
      `@argus-review review` on the pull request.
   2. Wait for Argus's review of that head with a deadline of 15 minutes. If it does not arrive, or Argus reports that
      its budget is used up, say so in the pull request and continue.
   3. Read every review, review comment and pull request comment. Use `gh api --paginate`, because these endpoints
      return 30 items per page by default. Do not filter by author: a wrong login filter silently finds nothing.
   4. Handle every finding: fix it, or reply in its thread with the evidence why it does not apply. For a finding
      outside the guards' threat model, see [below](#what-the-local-guards-protect-against).

   **Threads.** Never resolve a review thread yourself. The only exceptions: you verified that Argus is malfunctioning
   and wrote the evidence in the pull request, or a person allowed it. If a thread stays open, stop before merge and ask
   the user to resolve it or authorize its resolution. A human reply is not itself a request for another review. Wait
   for an answer to a reply with the same deadline. If none arrives, the merge gate and the stop rules still apply.

   **Another run.**
   - Any later commit that changes a file that is not review-exempt (step 1), and any merge commit since the
     Argus-reviewed head (a sync), needs an Argus review of the new head. A finding fixed by such a commit counts as
     handled after that review. A commit that changes logic goes back to step 1 first.
   - When every later commit changes only review-exempt files and none is a merge commit, do not request another run.
     State that reason in one sentence in the pull request. This procedure cannot stop an automatic trigger that
     someone configured separately.
   - When Argus reports that a run failed, do not request it again with nothing changed. Follow
     [When a run fails](argus-notes.md#when-a-run-fails).

   **Skipping Argus.** A small pull request may skip Argus: one that changes only indexes or typos, or only
   documentation without changing what any rule says. Its body says in one sentence that Argus was skipped and why. A
   pull request that changes code, scripts, guards, CI workflows or rule text always runs Argus. Rule text is the
   instruction files such as `AGENTS.md`, `CLAUDE.md` and `.claude/rules/`, role files and pack documents.
4. **Merge gates.** All of these hold on the head to be merged:
   - the receipt from step 1 is for this exact head, or for an earlier one that the review-exempt paths allow, with
     `verdict=pass` and `findings=[]`;
   - one of these is true of Argus: it reviewed this exact head; or it reviewed an earlier head and the pull request
     states in one sentence that every later commit changed only review-exempt files, with no merge commit since; or
     the pull request says why it did not review (deadline passed, budget used up, the run failed, not installed, or a
     small pull request that step 3 lets skip it);
   - the description has the `Open:` entry, and every item meets the format and scope rule above;
   - every CI check succeeded;
   - no review thread is unresolved, and no `CHANGES_REQUESTED` review is in effect;
   - `guard.ps1 pre-merge -PullRequestNumber <n> -NativeReviewReceipt <absolute path>` passes. It does not check
     whether Argus reviewed, so check that gate yourself;
   - the branch protection is satisfied without `--admin`.
5. **Merge.** Recheck head, checks and threads right before merging. Then run
   `gh pr merge <n> --squash --match-head-commit <head checked in step 4>`. A release into a default branch that is not
   the integration branch is merged [differently](#pull-requests-into-a-default-branch-that-is-not-the-integration-branch).
   Never use `--admin`, auto-merge or a force push, and never change branch protection to get a merge through.

   Close out: run the read-only worktree audit, with the PR lookup when available. After the owners have released the
   exact checkout and branch tip, retire them through the project's guarded entry. Keep unreleased, dirty or unverified
   work and report why. Record the owner of temporary task evidence and apply the project's archive and cleanup rules to
   those directories. See [Worktree and task directory inventory](worktree-audit.md).

## When to stop and ask the user

- A gate can only pass by changing protection, rules or the procedure itself.
- A finding needs a product, design or rule decision that the project reserves for the user.
- The pull request does something the project's rules require explicit authorization for (credentials, external or
  production writes, publication, spending beyond an agreed budget), or a project rule reserves its merge for the user.
- Argus threads stay unresolved after two further review runs, Argus's budget is used up while threads are still
  unresolved, or two repair rounds made no progress.

On a pull request that the integrating agent opened, received from its own subagent or received by explicit user
handover, commenting `@argus-review review` and replying in Argus threads are steps of this procedure and need no
separate authorization. Other external comments still do.

## What the local guards protect against

The local guards are `git-safe.ps1`, `guard.ps1` and, where installed, the write guard of read-only roles. They keep
cooperating agents from mistakes: pushing to a protected branch, merging without the review, the checks or the Argus
step (of which they see only unresolved threads), staging or committing what should not be committed. They are not a
security boundary. Outside their scope:

- an agent that sets out to get around a guard;
- a local Git configuration or remote that someone changed on purpose, or that uses unusual settings such as several
  values for one key or several push addresses for one remote;
- local untracked or ignored files that change what a check or a review shows;
- a case that needs several such abnormal conditions at once.

Answer a review finding, from Argus or any other reviewer, that falls only within this list with one sentence in its
thread: it is outside the threat model, citing this section. Change no code. That counts as handling the finding. The
thread must still be resolved, and not by you (step 3): when Argus does not resolve it after the reply, ask the user to.

## Pull requests into a default branch that is not the integration branch

A project may integrate on one branch and keep another as the repository's default branch. GitHub reads workflow
schedules only from the default branch, so such a project releases there from time to time. The same steps and gates
apply, with these differences:

- `guard.ps1 pre-merge` with a receipt accepts the integration branch and the repository's default branch as the base,
  and no other branch.
- Cut the pull request's branch from the integration branch, so that it carries the installed scripts. `pre-merge`
  checks the worktree that holds it against the pull request's head, so a branch cut from a default branch without the
  pack cannot be checked. Release the integration branch instead of patching the default branch.
- When the default branch has commits that the integration branch lacks, `git-safe.ps1 merge origin/<default branch>`
  brings them into the release branch. Conclude it like `sync`.
- Merge a release of the integration branch with `gh pr merge <n> --merge --match-head-commit <checked head>`, not
  `--squash`. A squash would leave the default branch without the integration branch's commits, so a later release can
  conflict with content an earlier one already delivered. The repository must allow merge commits for this.
