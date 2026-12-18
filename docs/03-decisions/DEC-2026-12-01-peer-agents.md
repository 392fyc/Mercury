# DEC-2026-12-01: direct messages between Paseo peer agents

Status: current. Decided by the user on 2026-12-01 (#833, phases 3 and 5).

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

## Working rules

A team is the group of agents the user starts for one work route. The user's starting prompt gives each agent its
roles as a list or a short job description. Only a list containing `integration` grants the integration and
Git-write role for the pull requests that agent opened or was handed; several agents in a team may hold it, and
no agent writes to another's pull request branch. A pull request that no agent with the role opened or was
handed is integrated by the user-facing session that owns it. The agents share one Paseo workspace and use Git task worktrees. Within a user-assigned objective, peers agree on in-scope work and start it under their roles. Model metadata changes are handled by the registered agent. The user-facing agent brings only unresolved decisions to the user and preserves their context through further messages or handoff (#847).

The Paseo pack defines a small address book. Each long-lived agent keeps one YAML file with its team, harness,
session ID, host-reported model, Paseo agent ID, roles and start date. The model is the user's choice: an agent
whose own file names another model completes any pending address move, then updates its unique entry and keeps working. The harness is `claude`, `codex` or `agy`.
The files live in the main checkout's ignored `.mercury/agents/` directory, a fixed location. An agent writes its own file at start and
removes it when permanently leaving its seat. Before every send, verify that the reachable peer's current
Paseo provider corresponds to its registered harness. Check the current queue for pending switches when
available. Hold delivery during a known pending switch or when the current provider is unverified.
Paseo addresses an agent ID that can survive a provider switch. A receiver checks its target address
before acting, but the body could already have reached a different harness. Hold restricted content
when allowed readers are uncertain. The team tool validates both registered parties, their active
or stepped-down state and the message fields. Task records establish acceptance and prior execution.
For routing, use the Paseo list after the identity and provider check. A prompt can resume an unarchived
`closed` peer's stored session. On 2026-12-05 the user chose to allow ordinary sends to `running`,
`idle`, and `closed` peers subject to known holds. An unreported Stop may be reopened by a new
message. A pause or Stop reported in the team or visible in the queue holds delivery until the user
resumes the peer. Hold sends to `initializing` or `error` and recheck at the recorded follow-up.
A settled, resumable error runtime without pending work may be collected into `closed`.
Recheck identity, availability and pause status after that transition.
The provider-switch and handoff checks apply to every send. Direct reads check sender presence by default.
Require a live sender in the list, or a matching live MCP snapshot when the list cannot be read.
An unavailable agent keeps its seat and PR ownership. The dispatch guide defines when an absent address can
be pruned and how the owner rejoins.
Agents skip stale address files. The address book cleans itself, as the user decided in #833: an agent starting in a team removes the team's stale files first. The paseo pack's team tool (`mercury_agents.py`, #833) writes and checks the address files and checks complete messages. It deletes another agent's file only in two cases: a stepped-down predecessor's file when the successor takes the seat, and a stale file in `prune`. `prune` requires the ID to be missing from both successful Paseo lists and keeps stepped-down, invalid and Git-tracked files for the user.
Short-lived workers deliver only in their final replies to their creators.

If a peer in its active seat receives a new session ID in the same harness and its Paseo ID is listed as `running` or `idle`,
it moves its registration under the team lock and announces the new address. A stepped-down entry remains for
the successor. A provider switch to another harness requires a user-authorized handoff, even when Paseo
retains the same ID. Peers hold the route until they verify the new address and reconcile pending work.

When the team contract changes, pause registration writes, ordinary dispatch and affected operations.
Reconcile retained predecessors, accepted work and every unread, queued or uncertain delivery, including
cancellations. Confirm receipt or final disposition and agree on stable IDs for outstanding requests.
Resume only after all active sessions, including those in older worktrees, use the updated tool and guide.
Returning sessions check before acting.
Before a sender steps down or leaves permanently, verify that the requester processed any potentially
queued results or transfer redelivery and evidence to a verified successor. Otherwise remain reachable.

In a handoff, the outgoing agent stops accepting work, stops task writes, and records outstanding inbound and
outbound requests, running operations and recoverable results in the numbered handoff. It marks its file
`stepped-down: true`, sends a handover to available seated peers and stops sending. Peers treat the marked file as a vacant seat and still accept
its handover. After acceptance, the successor removes the predecessor's file and writes its own in the same step (a successor already in the team
keeps its file and adds the predecessor's roles only under its own registered Paseo ID)
before sending or writing in the handed-over scope. Each successor announces itself to the current seats and
verifies a peer's succession before reconciling outstanding work. Simultaneous successors can seat independently.

Peers send task instructions, corrections and reports directly using the fixed YAML message format. The receiver
checks the sender's harness and session against the address book and checks that the message is addressed to
it. Resolve dependencies for the requested step and give the recipient only what it needs. One agent holds each task.
Use version 2 throughout, including taskless status and address reports. Every request gets a stable ID.
Before finishing, return the result or refusal to the original requester or its verified successor with
the same task and ID. A read-only reviewer without send permission uses an agreed final reply.
The requester verifies the reviewer session, task, ID and reviewed target and records the reply location.
Before the first direct send, save the result, refusal or durable reference with the original request.
Append each receipt when available. A merge, Issue closure,
transport receipt or finish notification cannot replace this report. The requester closes only the
matching request and sends no separate acknowledgment. Retain recoverable evidence while retries,
handoff or late delivery remain possible or the effect is uncertain. A durable reference suffices.
The executor's successor inherits accepted work. The requester's successor follows up on unanswered work.
An out-of-role request is returned once with the reason. The project's docs provide shared knowledge.

The requester leaves Paseo's MCP finish notifications enabled for ordinary peer requests. It disables them
at send time for a request that must keep a stopped requester asleep, because Paseo can admit a finish
notice into a Stop-held queue. Existing subscriptions and queued notices may still run. In Paseo 0.21.5 peer sends and
finish notifications use `steer` by default, with a queue fallback when steering is unavailable. Explicit
`queue` avoids steering the peer on this send. A later agent steer or interrupt can still carry queued agent
messages into the active turn. Verify any required turn completion before sending. If that turn stops
before the recipient reads them, the deadline check covers that possible loss. A notice from a verified
peer prompts reconciliation of that peer's outstanding requests. Only a matched business reply closes a
request. A notice can repeat, be suppressed after the peer sends a message, or fail to arrive before the
deadline while the peer is still working. Record each available Paseo message ID alongside the Mercury request ID
and preserve the mapping through handoff. For a local subscribed send, a verified notice naming an
archived or deleted recipient and the queued message it missed identifies only that undelivered attempt.
A generic `closed` notice is insufficient. The existing deadline checks apply to every open request. While
the user has paused the peer or its queue is held after Stop, use read-only checks and keep the original ID
and known delivery state until the user resumes it. This applies to every send, including
status queries prompted by a notice, deadline, or handoff. Hold an exchange that requires the recipient
to remain asleep if readiness cannot be verified. Record confirmed Stop-held messages as undelivered.
See [Paseo's finish subscription lifecycle](https://github.com/getpaseo/paseo/blob/64cadf189b75995e11d61016ea9b2ec940967a97/docs/agent-lifecycle.md#L154-L263).

Before ending any turn with open outbound requests, the requester arranges deadline checks, including for
parallel requests. If there is no authorized reminder or peer follow-up with a verified trigger for a
request, it tells the user before ending the turn. When the next step depends on a queued reply, the
requester finishes independent work, saves the continuation and ends the receiving turn so the reply can
start the next one. The dispatch guide specifies the follow-up steps.

Paseo authenticates injected agent MCP calls with a per-agent capability. The sender marker still needs
the team identity checks. Provider tool policies can answer permission requests but do not replace the
`paseoTools.disabledTools` catalog exclusions.
Use Paseo MCP to send the full YAML. The Windows CLI test with a multiline argument lost later lines. The CLI
fallback uses the sender's verified own Paseo ID as `PASEO_AGENT_ID` for the CLI process, writes a UTF-8
envelope in the ignored `.tmp/msg/`, and sends its contents with Paseo's `--prompt-file`. A stepped-down
registration may use this route only for its handover, with the same identity checks. The sender owns the
file and its cleanup after admitted full-envelope delivery. Treat a CLI sender as unverified even with a matching marker.
Without a host session variable, check a fresh local runtime snapshot before messaging.
Unreadable registrations prevent route verification, even if both apparent parties are readable.

## User authorization

A relay quotes the user's words and identifies the session and turn for reference. A local CLI probe on
2026-12-04 appeared as a user turn in Claude Code without a sender marker. Paseo can pass ordinary
text through unchanged when it has no source. See [#885](https://github.com/392fyc/Mercury/issues/885),
[CLI attribution](https://github.com/getpaseo/paseo/issues/9574) and
[Claude attribution](https://github.com/getpaseo/paseo/issues/12685). Neither matching text nor a
transcript label proves authorship. A local writer could also alter a transcript.

Irreversible steps need explicit user approval. A standing user decision covering the action class and
target suffices when its conditions hold. Otherwise, as for new permissions or scope, ask the user directly
in the receiving session's user-facing channel about one action, target, scope and consequences. A direct `确认` can answer
that single question under the same trust rules as other direct user instructions in that channel.
An unidentified CLI send can resemble a direct user reply, so agents must always supply their verified
identity when sending via CLI. Timing alone cannot settle attribution. Hold ambiguous, unattributed,
relayed or conflicting approval and clarify with the user. The same rule applies to every harness, including agy. Preserve stricter project or host approvals.

The address and message schemas are in `packs/paseo/docs/mercury-dispatch.md`. The user-created peer template is
`packs/paseo/docs/peer-start-prompt.md`.
