# Current progress

Updated 2026-12-18 (#882). GitHub Issues hold the detail; this page lists what is open and what comes next. A pull
request that starts, finishes or redirects one of these updates this page in the same change.

## Open tracking Issues

| Issue | Goal | State | Next step |
|---|---|---|---|
| #882 | Simplify Paseo team messages | Downstream migration | After release, migrate SoT and Poke registrations and notify active agents in the separately assigned operation. Reconcile outstanding old messages before removing the temporary registration and pointer readers. |
| #833 | Retire content superseded by Paseo and verify the downstream transition | Downstream verification | Mercury delivered direct YAML messaging and the team tool (#842, #844) and [retired the user-level handoff copies](https://github.com/392fyc/Mercury/issues/833#issuecomment-7376442877). Request continuity, autonomous work and queue handling landed in #846, #848 and #855. Finish notifications and the off-hour update default shipped in #858 for #857. Confirm that each downstream project installs a release containing #858. After each upgrade, record a long-running session to check in-scope autonomy, decision context and idle-peer wakeup. Track the SoT legacy lane cleanup report separately. [Closeout conditions](https://github.com/392fyc/Mercury/issues/833#issuecomment-7378339654) |
| #821 | API credit pilots: Argus dual review, image visual check, SoT batch jobs | In progress | Argus dual review built, then turned off on 2026-11-29 (Argus #75): Argus reviews with the GPT line alone; image visual check added to the image-api skill; SoT batch jobs: proposal only |

Automated tracking Issue, not a work item: the open Issue labeled `upstream-drift`, which the monthly drift check
opens when an upstream changed after its last accepted review (decisions: `docs/02-guides/upstream-drift-routine.md`).
None is open after #549 was closed.
