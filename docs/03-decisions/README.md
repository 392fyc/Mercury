# Decisions

The decision register: one row per decision in force, newest first. A new decision adds its row here; when it
overturns an earlier one, that row and its record are deleted in the same pull request. The rules that follow from
these decisions are in [01-rules](../01-rules/README.md). Records of retired systems were deleted in #736 and remain
in Git history.

| Document | Status | Content |
|---|---|---|
| [DEC-2026-11-30-agents-md-single-entry.md](DEC-2026-11-30-agents-md-single-entry.md) | current | Mercury writes no CLAUDE.md: `AGENTS.md` is the one entry file for Claude Code and Codex; the Claude Code part is the generated `.claude/rules/mercury-claude.md`; an update removes the old CLAUDE.md section and keeps the project's bytes, leaving an `@AGENTS.md` import |
| [DEC-2026-11-30-paseo-orchestration-upstream.md](DEC-2026-11-30-paseo-orchestration-upstream.md) | current | Paseo is the one orchestration upstream (sessions, parallel agents, messages, notifications, workspaces) and Mercury the downstream adapter; no primary host among Claude Code, Codex and Pi, with the protections verified per host; shared rules name no models; Paseo reviewers count for the merge gate; the local guards protect against mistakes, not attacks; Codex enforcement layers as measured in 2026-08 |
| [DEC-2026-11-17-lane-bus-delivery.md](DEC-2026-11-17-lane-bus-delivery.md) | current | Lane-bus messages between a lane's two seats: settle with the user before sending and send once; send only what the other seat needs; a wake line the user pastes approves that one message; one seat holds each task, with no second round trip. |
| [DEC-2026-11-12-downstream-feedback.md](DEC-2026-11-12-downstream-feedback.md) | current | Agents in projects that install Mercury report harness problems as Mercury Issues themselves; a standing authorization limited to opening and commenting on such Issues; Mercury's main agent works from them. |
| [DEC-2026-11-10-pr-procedure-argus.md](DEC-2026-11-10-pr-procedure-argus.md) | current | Argus reviews only on request; the main agent merges its own PR once every gate holds (one Argus review of the final head, skipped only by small pull requests, no unresolved thread, agents never resolve threads); locally only the tests related to the change, the full suites in CI; no new review for commits under `params.review_exempt_paths`, enforced by `pre-merge`; protected default and integration branches in all five repositories. |
| [DEC-2026-11-05-harness-monitor.md](DEC-2026-11-05-harness-monitor.md) | current | `tools/harness_monitor/` is the named exception to M1: a run-once report on whether agents use what the harness configures |

Some decisions are recorded as ADR-style research reports in [04-research](../04-research/README.md), for
example the context strategy (2026-05) and settings permissions versus hooks (2026-06).
