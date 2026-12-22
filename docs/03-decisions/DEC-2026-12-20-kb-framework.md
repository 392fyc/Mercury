# DEC-2026-12-20 · Find knowledge by task and keep task history in Issues

## User requirements

[Issue #888](https://github.com/392fyc/Mercury/issues/888) records the user's requirements in English:

> Concrete classification rules that fit the project, high agent readability, and high recall when an agent looks something up.

> For each task, the purpose, goal, conditions, plan, research, execution and tests can be traced. AI-native in direction, but light: agents must not have to maintain a large set of documents on every task, which would slow work and raise token use.

> The framework radiates to downstream projects. Decide what Mercury provides as the base, how a downstream project adds its own small framework or extra layers on top, and how upstream updates keep working without overwriting those extensions.

The same Issue records the 2026-12-20 decision to delete Mercury's progress page. GitHub Issues
hold progress. Do not replace the page with a query link.

## Decision and trade-offs

- Start from a task, its first read and its authority. Use rules for constraints, guides for steps,
  decisions for reasons and evidence for repeatable observations. Keep evidence only while cited by
  an active rule or decision and still checkable. A short retirement can live in the register with
  the user's words and a fixed source. History takes a further lookup but cannot compete in local search.
- Keep the plan, constraints and research with the goal in the Issue. Put actual work, deviations and
  checks in the PR or closing comment. A long task updates the Issue as decisions change.
  The automatic update PR carries the released source and checks through deploy. See [Issue workflow](../02-guides/issue-workflow.md).
- The pack owns shared conventions, checks and examples. Projects own their additional rules, directory
  names and copied templates. This preserves local workflows at the cost of checking template changes
  during adoption. Use an opt-in warning for uncited evidence. Human review still decides relevance.

The [optional plugin decision](https://github.com/392fyc/Mercury/issues/893#issuecomment-7941288497)
adds [working specs and plans](../superpowers/README.md) for projects selecting `superpowers`.
Link the reviewed document versions from the short Issue plan. This lets native skills read files
without moving progress out of Issues or creating a fifth durable class. The project owns the
indexes and retires spent plans. Preparing these directories does not activate the plugin.

## Basis

[The comparison and verdict](../04-research/kb-framework-2026-12.md) explain why a single map, small
task record and project-owned extensions fit the observed repositories.
[The lookup trial](../04-research/agent-lookup-measurement-2026-11.md) distinguishes finding a page
from using the right answer. [Monitor validation](../04-research/harness-monitor-validation-2026-11.md)
bounds what recorded tool calls can prove. Check both before claiming a recall improvement.
The [research discussion](https://github.com/392fyc/Mercury/issues/888#issuecomment-7883294434) leaves
broader AGENTS.md trimming to a separate decision after testing the entry.
