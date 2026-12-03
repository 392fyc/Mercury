# Current progress

Updated 2026-12-03 (#833). GitHub Issues hold the detail; this page lists what is open and what comes next. A pull
request that starts, finishes or redirects one of these updates this page in the same change.

## Open tracking Issues

| Issue | Goal | State | Next step |
|---|---|---|---|
| #831 | Paseo trial as Mercury's orchestration upstream | Pending closeout decision | Paseo selected in [#829](https://github.com/392fyc/Mercury/issues/829) (closed). Subscription paths and live tool narrowing verified (#835, #836 and the trial record). The user accepted the remaining local isolation risks. Decide whether to verify or remove the Anthropic and OpenAI API billing paths and the Antigravity provider check from the trial. [Closeout conditions](https://github.com/392fyc/Mercury/issues/831#issuecomment-7378344463) |
| #833 | Retire content superseded by Paseo and verify the downstream transition | Downstream verification | Mercury delivered direct YAML messaging and the lane tool (#842, #844) and [retired the user-level handoff copies](https://github.com/392fyc/Mercury/issues/833#issuecomment-7376442877). Request continuity, autonomous work and queue handling landed in #846, #848 and #855. Finish notifications and the off-hour update default shipped in #858 for #857. Confirm that each downstream project installs a release containing #858. After each upgrade, record a long-running session to check in-scope autonomy, decision context and idle-peer wakeup. Track the SoT legacy lane cleanup report separately. [Closeout conditions](https://github.com/392fyc/Mercury/issues/833#issuecomment-7378339654) |
| #821 | API credit pilots: Argus dual review, image visual check, SoT batch jobs | In progress | Argus dual review built, then turned off on 2026-11-29 (Argus #75): Argus reviews with the GPT line alone; image visual check added to the image-api skill; SoT batch jobs: proposal only |
| #657 | Native bidirectional Dot and source Codex wake-up | Paused | Paused: no reliable Dot transport; the local event gateway and the dot-link pack were removed in #833 (recover from the fixed commit in DEC-2026-12-01-dot-link-retirement.md if work resumes) |

Automated tracking Issue, not a work item: the open Issue labeled `upstream-drift`, which the monthly drift check
opens when an upstream changed after its last accepted review (decisions: `docs/02-guides/upstream-drift-routine.md`).
None is open after #549 was closed.
