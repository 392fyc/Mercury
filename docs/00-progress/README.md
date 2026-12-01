# Current progress

Updated 2026-12-01 (#833). GitHub Issues hold the detail; this page lists what is open and what comes next. A pull
request that starts, finishes or redirects one of these updates this page in the same change.

## Open tracking Issues

| Issue | Goal | State | Next step |
|---|---|---|---|
| #831 | Paseo trial as the session and orchestration layer, Mercury as the downstream adapter | In progress | Delivered: decision record and principle M2, dispatch rules, `paseo.json`, Paseo command rules, `git-safe commit -MessageFile`, branch names with an optional agent suffix (#835), a Paseo reviewer accepted by the merge gate when created with the dispatch template, and the local guards' threat model (mistakes, not attacks) in the PR procedure (#836). To apply tool catalog changes, the user runs `paseo reload`, then the user starts or reloads the affected peer. A running session keeps the catalog it received at launch ([MCP reference](https://paseo.sh/docs/mcp)). Not delivered: isolating the Paseo daemon from agents with host shell access; Paseo's MCP reference says the tool catalog is not a security boundary for shell access. Whether Paseo caps the mode of agents created through its tools is **unverified**. Enabling Paseo's MCP tools for agents remains the user's decision. The Mercury changes for phases 3 and 5 retire the lanes pack and define direct YAML messages, a per-agent address book, and the user-created peer model. Next: coordinated SoT and Poke migration with the user (#833) |
| #833 | Retire content superseded by the Paseo work mode (phased) | In progress | Phase 1 done (#834); phase 2 (Paseo rules, principle M2, dispatch instructions) done (#835); phase 4 and the open-gate corrections are delivered together: `Open:` is required by `pre-merge`, in-scope issues and review findings finish in the same PR, `docs/04-research/` joins the review-exempt paths, this procedure does not request another Argus review for later commits that change only review-exempt files (instruction files and dot-segment paths excepted) and include no merge commit, and empty `params` uses the default integration branch. The dot-link pack is retired. Phases 3 and 5 retire the lanes pack, add direct YAML messages and a per-agent address book to the Paseo pack, and migrate the handoff skill. SoT and Poke migration with the user remains open |
| #821 | API credit pilots: Argus dual review, image visual check, SoT batch jobs | In progress | Argus dual review deployed (Argus repository); image visual check added to the image-api skill; SoT batch jobs: proposal only |
| #736 | KB: kb pack, merge gate and a readable `docs/` | In progress | Mercury, Poke and SoT all use the kb pack; check the remaining items and close the Issue |
| #779 | Scenario gate: research, design and implement checks as user-level hooks | Installed on Claude Code; on Codex without the block on modifications | Live Codex test of read recording, then enable the block there; downstream projects add `.mercury/gate.json`; review false triggers after some use |
| #777 | Context continuity: 400K compact window and briefs re-injected after compaction, on both hosts (user-level) | Done, observing | Downstream projects write their briefs; after one or two batches of work, check the transcripts for the same errors |
| #735 | Reply language reminder and check for Claude Code (user-level) | Done, observing | Watch whether the Stop hook keeps replies in Chinese |
| #657 | Native bidirectional Dot and source Codex wake-up | Paused | Paused: no reliable Dot transport; the local event gateway and the dot-link pack were removed in #833 (recover from the fixed commit in DEC-2026-12-01-dot-link-retirement.md if work resumes) |

Automated tracking Issue, not a work item: the open Issue labeled `upstream-drift`, which the monthly drift check
opens when an upstream changed after its last accepted review (decisions: `docs/02-guides/upstream-drift-routine.md`).
None is open after #549 was closed.
