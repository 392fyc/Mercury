# Current progress

Updated 2026-11-30 (#832). GitHub Issues hold the detail; this page lists what is open and what comes next. A pull
request that starts, finishes or redirects one of these updates this page in the same change.

## Open tracking Issues

| Issue | Goal | State | Next step |
|---|---|---|---|
| #831 | Paseo trial as the session and orchestration layer, Mercury as the downstream adapter | In progress | Sessions enter at the main checkout and keep Mercury's per-task worktrees; branch names without an agent suffix (#832); then a decision record, API provider tests and the lanes retirement plan |
| #832 | Branch names without an agent suffix; no extra worktrees for small tests | In progress | Collected with the rest of the Paseo adaptation before one pull request |
| #821 | API credit pilots: Argus dual review, image visual check, SoT batch jobs | In progress | Argus dual review deployed (Argus repository); image visual check added to the image-api skill; SoT batch jobs: proposal only |
| #736 | KB: kb pack, merge gate and a readable `docs/` | In progress | Mercury, Poke and SoT all use the kb pack; check the remaining items and close the Issue |
| #712 | Lanes: in-lane message box between Codex and Claude Code (prototype) | In progress | End-to-end wake test optional |
| #779 | Scenario gate: research, design and implement checks as user-level hooks | Installed on Claude Code; on Codex without the block on modifications | Live Codex test of read recording, then enable the block there; downstream projects add `.mercury/gate.json`; review false triggers after some use |
| #777 | Context continuity: 400K compact window and briefs re-injected after compaction, on both hosts (user-level) | Done, observing | Downstream projects write their briefs; after one or two batches of work, check the transcripts for the same errors |
| #735 | Reply language reminder and check for Claude Code (user-level) | Done, observing | Watch whether the Stop hook keeps replies in Chinese |
| #651 | AO pilot: trust configuration, credential isolation, recovery entry | Paused | #650 (pilot C) open |
| #657 | Native bidirectional Dot and source Codex wake-up | Paused | See the Issue |

Automated tracking Issue, not a work item: the open Issue labeled `upstream-drift`, which the monthly drift check
opens when an upstream changed after its last accepted review (decisions: `docs/02-guides/upstream-drift-routine.md`).
None is open after #549 was closed.
