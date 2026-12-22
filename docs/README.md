# Mercury knowledge base

Pick a task, then check the authority for your answer. GitHub Issues track current work.

| Task | First read | Authority |
|---|---|---|
| Decide whether Mercury should own a capability | [Principles](01-rules/principles.md) | [Decisions](03-decisions/README.md) and user constraints |
| Scope, track or close a task | [Issue workflow](02-guides/issue-workflow.md) | Issue, linked PR and Git |
| Change a pack, role or generated instruction | [Architecture](02-guides/architecture.md) | `packs/`, `mercury.json`, `tools/mercury.py`, project `.mercury/config.json` |
| Find an optional Superpowers spec or plan | [Working documents](superpowers/README.md) | Issue, approved document and project rules |
| Start a peer, send a `mercury-message` or confirm authorization | [Peer decision](03-decisions/DEC-2026-12-01-peer-agents.md) | User instructions and `packs/paseo/docs/mercury-dispatch.md` |
| Check subscription limits or balance work between peers | [Quota decision](03-decisions/DEC-2026-12-23-quota-balance.md) | `packs/paseo/docs/quota.md` and the user's exceptions |
| Assign or retire a workspace | [Worktrees](02-guides/worktree-workflow.md) | `AGENTS.md` and `scripts/codex/git-safe.ps1` |
| Commit, review or merge | [Git flow](02-guides/git-flow.md) | `packs/git-safe/docs/pr-procedure.md`, guard and GitHub checks |
| Import or update a dependency | [Import protocol and exceptions](02-guides/cherry-pick-carve-out.md) · [Drift](02-guides/upstream-drift-routine.md) | `packs/README.md` (External integrations), import guide and upstream records |
| Diagnose checks or lost instructions | [Scenario gate](02-guides/scenario-gate.md) · [Compaction](02-guides/context-continuity.md) | Host, project `.mercury/gate.json` and user settings |
| Change the KB or trace references | [KB structure](02-guides/kb-structure.md) | `packs/kb/docs/kb-conventions.md` and [framework decision](03-decisions/DEC-2026-12-20-kb-framework.md) |
| Evaluate agent lookup or monitoring | [Measurements](04-research/README.md) | Cited samples and `tools/harness_monitor/` |

Browse [rules](01-rules/README.md), [guides](02-guides/README.md), [decisions](03-decisions/README.md)
and [evidence](04-research/README.md). Each index records status. Only current documents govern work.
Keep private project details, credentials and machine paths out of this public Obsidian vault.
