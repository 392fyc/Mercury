# Decisions

The decision register: one row per decision in force, newest first. A new decision adds its row here; when it
overturns an earlier one, that row and its record are deleted in the same pull request. The rules that follow from
these decisions are in [01-rules](../01-rules/README.md). Records of retired systems were deleted in #736 and remain
in Git history.

| Document | Status | Content |
|---|---|---|
| [DEC-2026-12-01-peer-agents.md](DEC-2026-12-01-peer-agents.md) | current | User-created peer agents, registry-assigned roles, one Paseo project workspace, Git task worktrees, and provenance-tagged messages. A peer message is never user authorization. Anything beyond the current authorization goes to the user. |
| [DEC-2026-12-01-dot-link-retirement.md](DEC-2026-12-01-dot-link-retirement.md) | current | The dot-link pack is retired. Recover the previous implementation from the fixed Git commit if work resumes. |
| [DEC-2026-11-30-agents-md-single-entry.md](DEC-2026-11-30-agents-md-single-entry.md) | current | Mercury writes no CLAUDE.md: `AGENTS.md` is the one entry file for Claude Code and Codex; the Claude Code part is the generated `.claude/rules/mercury-claude.md`; an update removes the old CLAUDE.md section and keeps the project's bytes, leaving an `@AGENTS.md` import |
| [DEC-2026-11-30-paseo-orchestration-upstream.md](DEC-2026-11-30-paseo-orchestration-upstream.md) | current | Paseo is the one orchestration upstream (sessions, parallel agents, messages, notifications, workspaces) and Mercury the downstream adapter; no primary host among Claude Code, Codex and Pi, with the protections verified per host; shared rules name no models; Paseo reviewers count for the merge gate; the local guards protect against mistakes, not attacks; Codex enforcement layers as measured in 2026-08 |
| [DEC-2026-11-12-downstream-feedback.md](DEC-2026-11-12-downstream-feedback.md) | current | Agents in projects that install Mercury report harness problems as Mercury Issues themselves; a standing authorization limited to opening and commenting on such Issues; Mercury's main agent works from them. |
| [DEC-2026-11-10-pr-procedure-argus.md](DEC-2026-11-10-pr-procedure-argus.md) | current | The documented Mercury Argus deployment reviews on request. The integrating agent merges the PR it owns after the required gates, including a completed `Open:` entry. An explicit user handover of an open PR requires a fresh independent review receipt for its current head. Agents leave review threads unresolved unless the procedure's exceptions apply. The procedure does not request another Argus review for commits that change only review-exempt files as the PR procedure's step 1 defines them and include no merge commit. Run related tests locally and full suites in CI. |
| [DEC-2026-11-05-harness-monitor.md](DEC-2026-11-05-harness-monitor.md) | current | `tools/harness_monitor/` is the named exception to M1: a run-once report on whether agents use what the harness configures |

Some decisions are recorded as ADR-style research reports in [04-research](../04-research/README.md), for
example the context strategy (2026-05) and settings permissions versus hooks (2026-06).
