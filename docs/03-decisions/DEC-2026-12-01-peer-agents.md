# DEC-2026-12-01: direct messages between Paseo peer agents

Decided by the user on 2026-12-01 (#833, phases 3 and 5).

## User decisions

The user chose direct team communication, a fixed YAML header and one address per peer.
See [#833](https://github.com/392fyc/Mercury/issues/833) and
[#882](https://github.com/392fyc/Mercury/issues/882). Use `team` in registrations and commands.
Let the user assign each host, model and roles. Update the recorded model to match the host.
A successor takes a seat only after the outgoing peer steps down. Integration is per pull request.

Send full messages directly. Keep CLI file input for multiline text.
Prefer native helpers on the same host. Only create a Paseo helper for a clear cross-host benefit.
Read-only work stays within model, cost and source permissions. Writers get explicit paths.
The [original decision text](https://github.com/392fyc/Mercury/blob/493041f20854dfcb07af4f413d80d921e8fa1d7e/docs/03-decisions/DEC-2026-12-01-peer-agents.md#user-decisions) records the user’s wording.

## Why delivery stays with the agents

The user's starting prompt assigns roles. Only an explicit integration role grants a peer Git writes
for its own or explicitly handed-over PRs, apart from the bounded extension in the
[quota decision](DEC-2026-12-23-quota-balance.md). The user-facing session integrates other PRs it owns.
Shared workspaces keep a single address book while Git worktrees separate changes.
A provider change can keep a Paseo ID, so the registered harness and session still matter.
Changing harness requires an authorized handoff. A quiet runtime alone does not establish a pause.

Paseo transports messages. A work record ties effects and recoverable results to the requester, task
and request ID. A successor can reconcile uncertain sends without repeating an operation. A
[finish notification](https://github.com/getpaseo/paseo/blob/64cadf189b75995e11d61016ea9b2ec940967a97/docs/agent-lifecycle.md#L154-L263),
merge or closed Issue cannot establish delivery. Deadlines still matter when a turn does not finish.
A reviewer without send permission can deliver by an agreed final reply checked at the source.

Keep operational rules in `packs/paseo/docs/mercury-dispatch.md`. Use “Direct delivery” for the
`mercury-message` envelope, “Requests and replies” for final results, and “Handoff” for ownership.
The tool validates envelopes and registrations. Agents reconcile business state, pauses and corrections.

## User authorization

[The finding for #885](https://github.com/392fyc/Mercury/issues/885#issuecomment-7838768654) explains
why a transcript, exact quote and turn locator cannot prove authorship. An unidentified CLI send can
appear as user input. A peer cannot grant authority. Apply the guide's “User authorization” section
for standing approvals and direct confirmation. Uncertain origin or scope blocks execution.
A short confirmation must answer the exact question asked.
The [operational record](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/03-decisions/DEC-2026-12-01-peer-agents.md)
preserves the detailed reasoning and observations.
