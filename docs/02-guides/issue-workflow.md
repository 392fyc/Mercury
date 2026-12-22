# GitHub Issues workflow

Use GitHub Issues for Mercury task state. Search for an existing Issue before opening one.
Keep the trace together, from the reason for the work to its observed outcome.

## From intention to result

| Location | Record | Check before moving on |
|---|---|---|
| Issue | Why the problem matters, the goal, observable acceptance criteria, conditions and exclusions, KB to read, expected impact, short plan and key evidence | Verify scope, authority and prerequisites. Cite sources for material assumptions. |
| Issue comments | Milestones, plan updates and decisions during longer work | Identify what changed, why and what remains. Keep sensitive data out. |
| Linked PR | Actual changes, departures from plan and the observation or test result for each criterion | Name skipped checks and limitations. Update affected KB text and links in the same PR. |
| Closing comment if no PR | What was done, deviations, results per criterion and evidence location | Leave unresolved work open. |

Use a sentence when it suffices. A task needs no separate log or seven prescribed headings.
Projects selecting the optional Superpowers pack link the detailed [spec and plan](../superpowers/README.md)
from the Issue. Keep the short plan and progress in the Issue.
Start with `.github/ISSUE_TEMPLATE/task.md` and `.github/pull_request_template.md`. Example:

> Issue — Agents find conflicting setup steps. Keep one authoritative procedure, with no user configuration
> changes. Find both references, consolidate them and verify both entry links. The failure was reproduced
> by following the two README paths.
>
> PR — Consolidated the steps in the guide as planned. Both entry links reach it and the KB checker passed.

## Delivery

1. Associate the work with an Issue before repository changes. Use one priority (P0 urgent, P1 blocking,
   P2 scheduled, P3 backlog) and an applicable type such as bug, enhancement, strategic, workflow or research.
2. Follow [Git flow](git-flow.md) for the branch, review, checks and merge. Reference the Issue in the PR
   body with `Closes`, `Fixes`, `Resolves` or `Refs` followed by its number including the hash sign.
3. Complete `KB:` and `Open:` as the template describes. Guard checks their format. Reviewers compare
   the evidence with the Issue. Mercury's automatic update PRs instead use deploy's release, changed
   paths and check results, described in `packs/README.md`.
4. Verify the Issue state after merge. For a reference without automatic closure, record the result
   and close only completed work within your authority. Keep lasting knowledge in the [KB](kb-structure.md).
