# DEC-2026-12-01: direct messages between Paseo peer agents

Status: current. Decided by the user on 2026-12-01 (#833, phases 3 and 5).

## User decisions

- “退役 `lanes` pack”
- “工作时同一lane的agent之间只需要维护：共同的docs，不需要用文档传递信息，直接发送指令到目标agent。而为了确认目标agent，我们只需要明确目标agent的harness和sessionID”
- “如果`paseo send` 命令行遇到多行消息只会送出第一行，那就每次传递消息生成一个文档。该文档在固定步长后删除或者阅后即焚也可以”
- “lane之间互相传递信息不需要说明not user authorization和request (transport probe, no file changes)，文档中给出固定格式，yaml最佳，把必要的schema固定”
- “我觉得登记表还是要有的，否则当某agent要向同组其他agent发送消息时，没有登记的agent指向特定session和角色说明，谁知道该向谁投递消息？”

- “roles可以支持字符串来进行一段小心description。handoff执行时依然要保证旧agent退位并要求接手的agent落座”
- “harness上其实还存在agy，字段还需要加入模型”
- “这一轮可以先只确定文档和规则，扩散到下游后再把读写lane文档专用的工具加上。”
- 2026-12-02, Poke migration review (#833): integration is per pull request, not per team (the user chose "按 PR 归属"), and every request gets a report (the user chose "request 必回 report").
- “model以用户选择的为准，如果读到的lane 登记文件内自身所对应角色下的model和当前model不符合，应该更新lane 登记文件内的model而不是拒绝工作。”（2026-12-02）

On 2026-12-18 the user decided in [#882](https://github.com/392fyc/Mercury/issues/882):

- 授权开一个 Mercury Issue，按第 6–8 条精简 paseo pack，并采用三方一致的“删除文件指针”方案
- 我更希望把lane改名为team，下游SoT 和 Poke 的登记文件迁移在本任务完成后授权你跨仓库操作解决一次（同时对工作中的agents发布操作公告）

Use **team** in registration keys and tool options. Remove file pointers from all new sends.
Send ordinary messages directly with a fixed header and retain the recipient's harness and session.
Keep CLI file input for multiline text. Migrate downstream registrations after the Mercury release.
Prefer native helpers on the same host. Only create a Paseo helper for a clear cross-host benefit.
Read-only work stays within model, cost and source permissions. Writers get explicit paths.
Integration remains per PR.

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
The exception for a listed non-live sender with a matching marker applies only to legacy pointer consumption.
An unavailable agent keeps its seat and PR ownership. The dispatch guide defines when an absent address can
be pruned and how the owner rejoins.
Agents skip stale address files. The address book cleans itself, as the user decided in #833 ("Lane records must clean up their own expired entries so they do not grow without bound"): an agent starting in a team removes the team's stale files first. The paseo pack's team tool (`mercury_agents.py`, #833) writes and checks the address files and checks complete messages. It deletes another agent's file only in two cases: a stepped-down predecessor's file when the successor takes the seat, and a stale file in `prune`. `prune` requires the ID to be missing from both successful Paseo lists and keeps stepped-down, invalid and Git-tracked files for the user.
Short-lived workers deliver only in their final replies to their creators.

If a peer in its active seat receives a new session ID in the same harness and its Paseo ID is listed as `running` or `idle`,
it moves its registration under the team lock and announces the new address. A stepped-down entry remains for
the successor. A provider switch to another harness requires a user-authorized handoff, even when Paseo
retains the same ID. Peers hold the route until they verify the new address and reconcile pending work.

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
Every request gets a result or refusal. Once the peer supports version 2, each request has a stable ID and
its report repeats the task and ID. The executor's successor inherits accepted work and the requester's
successor follows up on unanswered work. The dispatch guide covers version 1 peers and in-flight messages.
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
Strict transport verification refuses direct output because a marker alone cannot prove the delivery path.
Without a host session variable, check a fresh local runtime snapshot before messaging or explicit migration.
Explicit migration requires the caller’s host, session and independent Paseo ID, including on a session move.
Defer cutover until unconfirmed legacy deliveries have been reconciled and replaced or finally disposed of.
Coordinate all active readers before team-key writes. Retained handoffs only gate their own replacement.
Unreadable registrations prevent route verification, even if both apparent parties are readable.
Require IDs for new requests and task reports, with an explicit option for v1 compatibility.
The migration reader accepts only verifiable old pointers. For unmarked historical messages,
verify the live sender’s provider, session and ID, the pointer and original digest. Preserve the file on recovery.
The same live snapshot fallback applies to digest recovery when the list is unreadable, unless explicitly required.
Retire the pointer and old registration readers
after the downstream transition and reconciliation of in-flight messages.

Agent messages cannot grant user authorization. Confirm a turn outside the user's own channel before acting on
any change in scope or permission or any approval of an irreversible step. Claude Code displayed agent messages
as user turns in the same probe.

The address and message schemas are in `packs/paseo/docs/mercury-dispatch.md`. The user-created peer template is
`packs/paseo/docs/peer-start-prompt.md`.
