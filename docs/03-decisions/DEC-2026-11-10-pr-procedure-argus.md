# DEC-2026-11-10: PR procedure with Argus, merged by the integrating agent

Decided by the user on 2026-11-10 (#773, Argus #56).

## Decision

1. The documented Mercury Argus deployment reviews on request with `@argus-review review`; its
   [README](https://github.com/392fyc/Argus) says opening a PR or pushing does not start a review, while a repository
   setting can enable a push trigger. The same README describes Argus as advisory and says its owner sets the monthly
   spend cap on the deployment host. These are deployment facts, not a guarantee for every Argus installation.
2. The PR procedure applies to every project that installs the git-safe pack, with no difference between
   repositories. The session responsible for integration carries its own pull request through merge once every gate holds,
   without a separate go-ahead in chat. The starting prompt assigns this role, per pull request (#833, 2026-12-02): an agent with it integrates the pull requests it opened or was handed, and any other pull request is integrated by the user-facing session that owns it.
   The [quota decision](DEC-2026-12-23-quota-balance.md) adds one bounded extension of this role.
   Subagents hand their pull requests back and never merge. An open pull request passes to a successor only
   by explicit user handover. The successor confirms its head, obtains a fresh independent review receipt for
   that head, and passes every gate before merging.
3. The procedure requests an Argus review of the final head and after a repair that changes logic. The current
   Mercury deployment is on request, so a push does not itself start that review. A human reply is not itself a
   request for another review under this procedure; the trigger and timing of reply judging are unverified (see item
   4). A small pull request (only
   indexes or typos, or documentation whose rules mean the same) may skip Argus and says why in its
   body; code, scripts, guards, CI workflows and rule text always get Argus (decided by the user on 2026-11-30, #833:
   every run costs budget, the documentation-only #837 drew no Argus finding, and rule text keeps the one reviewer
   from another model family).
4. The [Argus README](https://github.com/392fyc/Argus/blob/master/README.md) says it does not repeat a finding when a person replies in its thread or Argus judges a reply;
   it also says Argus closes its own threads when fix-detection or outdated-line rules apply. The public documentation
   does not specify whether a human reply alone starts reply judging or how quickly it happens, so that trigger and
   timing are **unverified**. Agents do not resolve threads unless they verified that Argus is malfunctioning or a
   person allowed it. `guard.ps1 pre-merge` counts only unresolved threads.
5. On 2026-12-01, authenticated GitHub API queries verified that Mercury's `master` required zero approving reviews
   and seven status checks, set `enforce_admins=false`, and had applicable `deletion` and `non_fast_forward` rules.
   The [Git flow guide](../02-guides/git-flow.md#branch-protection-github) lists the checks and query commands.
   Current settings for Mercury's `develop` and the other repositories recorded in #773 are **unverified**.
   Agents never use `--admin`.
6. Speeding up a pull request (decided by the user on 2026-12-01, #833, after #838 took about an hour of fixed
   per-PR cost: two local full test runs of over ten minutes each, a new review after every change, then CI and
   Argus):
   - Locally only the quick checks and the tests related to the change run; the full suites run in CI, which must
     pass in full.
   - Commits after a passing independent review that change only tests or documents that are not rule text need no
     new review, and the guard enforces it: `guard.ps1 pre-merge` accepts the earlier receipt when its head is an
     ancestor of the current head and every changed file lies under `params.review_exempt_paths` (none by default; Mercury lists `tests/`
     and `docs/04-research/`) and is neither an instruction file nor a path with a dot-leading
     segment. The user chose to relax the guard over a rule without a guard.
     Code, scripts, guards, CI workflows and rule text always get a review of the new head, and so does a head with a
     merge commit since the review (a sync), because a merge can drop the integration branch's changes without them
     showing in the diff.

7. Every pull request using git-safe has exactly one `Open:` entry: `Open: none`, or single-line out-of-scope items, each with an Issue link and a reason. In-scope work never goes there. Known in-scope issues and review findings are completed in the same PR; problems with the same root cause join it. If an in-scope item needs a user decision, stop before merge and ask, then complete it in the same PR.
8. Once Argus has reviewed a head, this procedure does not request another run when every later commit changes only
   review-exempt files as the PR procedure's step 1 defines them; the pull request states that reason in one
   sentence. A commit that changes any other file, or a merge commit since the reviewed head, needs a new Argus review. A separately configured automatic trigger is outside this procedure.

## What it replaces

The merge rule of #632, #636 and #672: a user confirmation in chat for every merge, Argus excluded from review, and
a native-review merge that required zero review threads, resolved ones included.

## Where it lives

The procedure is `packs/git-safe/docs/pr-procedure.md`; Mercury applies it in
[git-flow.md](../02-guides/git-flow.md#pr-review-and-merge). Argus's side (comment-triggered reviews, spend cap,
reply judgement and thread resolution) is described in the [Mercury Argus repository](https://github.com/392fyc/Argus).
