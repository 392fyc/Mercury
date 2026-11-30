# DEC-2026-11-10: PR procedure with Argus, merged by the main agent

Status: current. Decided by the user on 2026-11-10 (#773, Argus #56).

## Decision

1. Argus reviews only when someone comments `@argus-review review`; opening a pull request or pushing to it starts
   nothing, because every run costs money from a monthly budget.
2. The PR procedure applies to every project that installs the git-safe pack, with no difference between
   repositories. Opening a pull request puts the main agent on it; the main agent merges once every gate holds,
   without a separate go-ahead in chat. Subagents hand their pull requests back and never merge.
3. Argus reviews the final head once before the merge; after a repair that changes logic it reviews again. Because
   Argus closes a thread answered by a commit only when it reviews again, the procedure asks for another review after
   any commit that answers a finding; a reply alone is judged at once and needs none. A small pull request (only the
   progress page, indexes or typos, or documentation whose rules mean the same) may skip Argus and says why in its
   body; code, scripts, guards, CI workflows and rule text always get Argus (decided by the user on 2026-11-30, #833:
   every run costs budget, the documentation-only #837 drew no Argus finding, and rule text keeps the one reviewer
   from another model family).
4. Argus resolves its own review threads. Agents do not resolve them unless they verified that Argus is
   malfunctioning or a person allowed it. `guard.ps1 pre-merge` counts only unresolved threads.
5. On GitHub, the default and integration branches of Mercury, Argus, Ship of Theseus, the SoT design library and
   Pokemon Dungeon Lab block force pushes and deletion, require a pull request (zero approvals) and require the CI
   checks that run on every pull request. Administrators are not bound (`enforce_admins` off); agents never use
   `--admin`.
6. Speeding up a pull request (decided by the user on 2026-12-01, #833, after #838 took about an hour of fixed
   per-PR cost: two local full test runs of over ten minutes each, a new review after every change, then CI and
   Argus):
   - Locally only the quick checks and the tests related to the change run; the full suites run in CI, which must
     pass in full.
   - Commits after a passing independent review that change only tests or documents that are not rule text need no
     new review, and the guard enforces it: `guard.ps1 pre-merge` accepts the earlier receipt when its head is an
     ancestor of the current head and every changed file lies under `params.review_exempt_paths` (none by default;
     Mercury lists `tests/` and `docs/00-progress/`). The user chose to relax the guard over a rule without a guard.
     Code, scripts, guards, CI workflows and rule text always get a review of the new head, and so does a head with a
     merge commit since the review (a sync), because a merge can drop the integration branch's changes without them
     showing in the diff.

## What it replaces

The merge rule of #632, #636 and #672: a user confirmation in chat for every merge, Argus excluded from review, and
a native-review merge that required zero review threads, resolved ones included.

## Where it lives

The procedure is `packs/git-safe/docs/pr-procedure.md`; Mercury applies it in
[git-flow.md](../02-guides/git-flow.md#pr-review-and-merge). Argus's side (comment-triggered reviews, thread
resolution) is described in the Argus repository's README.
