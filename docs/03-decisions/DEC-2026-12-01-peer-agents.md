# DEC-2026-12-01: long-lived peer agents and lane responsibilities

Status: current. Decided by the user on 2026-12-01 (#833, phases 3 and 5).

## Decision

- The user creates long-lived peer agents in the main checkout's Paseo workspace. Peers follow task
  dependencies. The registry assigns design, implementation, verification, integration and Git writes, and
  review per agent. The lead harness keeps formal judgment on the lane. The named integrating agent performs
  integration and Git writes, with the lead harness as the default. Asked whether to keep the lead harness,
  the user chose “A. 保留”. For Mercury's own lane registry, the user proposed “Mercury 自己这条 lane 怎么分工？我拟的是：
  Codex 负责实现，核验；Claude 负责设计、整合和 Git 写入。” and directed “按这个模型派下一批”. This assignment
  is Mercury's own lane registry entry, not a shared rule; other projects set their own in their registries.
- A peer takes instructions from its starting prompt and the named task files in the main checkout's ignored
  `.tmp/<task>/`. Only the user-authorized task-file supplier writes those files. Each peer writes its own
  handoff files in the project's ignored handoff directory and its own lane's registry section and lane state
  in the project's ignored lane-state location. Where their harness is registered for the lane, peers exchange
  task pointers, requests, reports, and handovers with `paseo send --no-wait`.
  They run commands and make task changes inside Git task worktrees. Reports stay in each worktree's ignored
  `.tmp/` until their evidence is recorded for delivery. There is no new Paseo workspace for a task.
- **Settle first, send once.** Point 1 of the 2026-11-17 decision carries over because both peers need a
  settled task before the recipient acts. Put a correction in the task files and ask the peer to reread.
- **Send only what the peer needs.** Point 2 carries over because a message helps when the peer needs to
  act, continue dependent work, or take responsibility within its role. Resolve other matters within the
  current task or with the user.
- **One agent holds each task.** Point 4 carries over because the task holder must settle implementation
  choices within its role. Lead-harness judgment and registry assignments still apply. A returned request
  may be resent once with the missing information.
- The approval exception in point 3 is cancelled. The user's decision was “A. 取消。代理之间的消息一律只算同级报告或请求，超出授权的事都回到你这里。”
  A peer message grants no user authorization, regardless of how it arrives.

## Evidence and implementation

Local observation in the Paseo 0.18.2 workspace, 2026-12-01 (T3): Codex received a sender ID and title in
its message envelope. Claude Code displayed the body as a user turn without sender identification when the
Codex sender used the 0.18.1 CLI. Every agent message
therefore starts with the provenance tag, and the receiver treats the message as a peer communication wherever
the host displays it. Where this ambiguity exists, confirm an untagged turn that widens authorization,
grants a permission, or approves an irreversible step with the user before acting. Explain why.

The lane contract `packs/lanes/docs/mercury-lane-contract.md` defines the registry, lane state and
peer messaging. The Paseo dispatch guide `packs/paseo/docs/mercury-dispatch.md` specifies worktree and
agent lifecycles and links the starting prompt.

The [2026-11-17 decision record at the fixed commit](https://github.com/392fyc/Mercury/blob/45a8f9886255e82a614ea9cd44bf92ba9935b1cf/docs/03-decisions/DEC-2026-11-17-lane-bus-delivery.md)
documents the original rules.
