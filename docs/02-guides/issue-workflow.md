# GitHub Issues workflow

GitHub Issues hold Mercury's task state. What the Issue, its comments, the PR and a closing comment must record is in
`packs/kb/docs/kb-conventions.md` (“Task record”). This page adds Mercury's own steps. A sentence is enough where it
suffices.

1. **Find or open the Issue** before changing the repository. Search for an existing one first. Start a new one from
   `.github/ISSUE_TEMPLATE/task.md`.
2. **Label it** with one priority (P0 urgent, P1 blocking, P2 scheduled, P3 backlog) and an applicable type such as bug,
   enhancement, strategic, workflow or research.
3. **Before starting,** verify the scope, authority and prerequisites, and cite sources for material assumptions. Name the
   KB documents to read and the expected KB impact. Link any detailed [spec and plan](../superpowers/README.md) from the
   short plan.
4. **During longer work,** comment on milestones, plan updates and decisions: what changed, why and what remains. Keep
   sensitive data out.
5. **For the PR,** follow [Git flow](git-flow.md) for the branch, review, checks and merge. Start from
   `.github/pull_request_template.md` and complete `KB:` and `Open:` as it describes. Reference the Issue in the body with
   `Closes`, `Fixes`, `Resolves` or `Refs` followed by its number including the hash sign. Name skipped checks and
   limitations. Guard checks the format of these entries. Reviewers compare the evidence with the Issue.
6. **After the merge,** verify the Issue state. `Refs` never closes an Issue. If it is still open, record the result. Close
   only completed work within your authority and leave unresolved work open. Keep lasting knowledge in the
   [KB](kb-structure.md).

Mercury's automatic update PRs instead use deploy's release, changed paths and check results, described in
`packs/deploy.md`.
