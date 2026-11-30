# Current progress

Updated 2026-11-30 (#831). GitHub Issues hold the detail; this page lists what is open and what comes next. A pull
request that starts, finishes or redirects one of these updates this page in the same change.

## Open tracking Issues

| Issue | Goal | State | Next step |
|---|---|---|---|
| #831 | Paseo trial as the session and orchestration layer, Mercury as the downstream adapter | In progress | Decision record and principle M2, dispatch rules, `paseo.json`, Paseo command rules, `git-safe commit -MessageFile` and branch names without an agent suffix are in the #831 pull request. Not delivered, from the stage 2 plan: isolating the Paseo daemon from agents, narrowing the Paseo MCP tools agents get, checking whether Paseo caps the mode of agents created through its tools, and verifying these in a real session; until then whether agents get Paseo's MCP tools is the user's decision. These come before the downstream migration: next, together with the user, these items, then the lanes shrink with the SoT and Poke migration to Paseo (#833 phases 3 and 5 as one step) |
| #833 | Retire content superseded by the Paseo work mode (phased) | In progress | Phase 1 done (#834); phase 2 (Paseo rules, principle M2, dispatch instructions) in the #831 pull request, its Paseo tools part not delivered yet (see #831); phases 3 and 5 (lanes shrink with the SoT and Poke migration) later as one step |
| #821 | API credit pilots: Argus dual review, image visual check, SoT batch jobs | In progress | Argus dual review deployed (Argus repository); image visual check added to the image-api skill; SoT batch jobs: proposal only |
| #736 | KB: kb pack, merge gate and a readable `docs/` | In progress | Mercury, Poke and SoT all use the kb pack; check the remaining items and close the Issue |
| #779 | Scenario gate: research, design and implement checks as user-level hooks | Installed on Claude Code; on Codex without the block on modifications | Live Codex test of read recording, then enable the block there; downstream projects add `.mercury/gate.json`; review false triggers after some use |
| #777 | Context continuity: 400K compact window and briefs re-injected after compaction, on both hosts (user-level) | Done, observing | Downstream projects write their briefs; after one or two batches of work, check the transcripts for the same errors |
| #735 | Reply language reminder and check for Claude Code (user-level) | Done, observing | Watch whether the Stop hook keeps replies in Chinese |
| #657 | Native bidirectional Dot and source Codex wake-up | Paused | Find a reliable dot transport (the local event gateway was deleted in #833) |

Automated tracking Issue, not a work item: the open Issue labeled `upstream-drift`, which the monthly drift check
opens when an upstream changed after its last accepted review (decisions: `docs/02-guides/upstream-drift-routine.md`).
None is open after #549 was closed.
