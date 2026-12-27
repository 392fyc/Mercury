# DEC-2026-12-01: direct messages between Paseo peer agents

Decided by the user on 2026-12-01 (#833). Changed by the user on 2026-12-27 (#910, #911).

## User decisions

- Peers of a team send each other complete messages directly. The user assigns each peer's host, model and roles.
- Integration is per pull request. Prefer native helpers on the same host, and create a Paseo helper only for a clear
  cross-host benefit. Read-only work stays within model, cost and source permissions. Writers get explicit paths.
- 2026-12-27: use Paseo's own way of working as the baseline and reduce Mercury's protocol and tools (“优先以paseo的样式为基准，
  我们的过度协议和过耦合工具做改进”). This replaces the address file, the YAML header, the request ID and the team tool.
- 2026-12-27: after a usage limit resets, send the limited session one message, check that it works again and otherwise
  report. Send nothing before the reset. Do not pass other agents' questions to the leading agent.
- 2026-12-27: a team works on one unit at a time, normally one pull request in one shared worktree, unless it is blocked
  or has to be postponed. Otherwise “和我平行开一堆代理没有什么区别，根本谈不上team” (#911). A unit is not the smallest
  possible part of an Issue. It is one direction or one stage of the work: “保证每一个PR能有足够成果的同时，不会因为一个PR塞入
  过多不同方向的内容而难以审核或合并”. The guide's “One unit at a time” has the rules. Sources: the
  [observed cases](https://github.com/392fyc/Mercury/issues/911) and the
  [confirmed decision](https://github.com/392fyc/Mercury/issues/911#issuecomment-8115983644).

The [record before the
change](https://github.com/392fyc/Mercury/blob/5ff0c55e49d81a0b2ca31924c5ae474630cf5b16/docs/03-decisions/DEC-2026-12-01-peer-agents.md)
has the earlier decisions.

## Why Paseo's own messages are enough

- Paseo adds the sender's agent ID to every agent message, keeps the messages in order and saves them until delivery.
  The agent ID survives a new session, and the next message reopens a closed or errored peer. The sources are in
  `packs/paseo/docs/paseo-notes.md`.
- In real use since 2026-12-02 most refusals of the team tool came from its own format, options and address files. Two
  agents searched the records separately and found no case in which it stopped a message to the wrong peer, a repeated
  merge or a repeated paid call. Its two refusals for a wrong recipient happened while reading: one message was for the
  seat's own earlier session, and once an agent had opened its own outgoing message.
- The tool also held messages that Paseo would have delivered: to idle peers listed as `closed` (#867), and to a peer
  whose usage limit had already reset (#910).

## User authorization

[The finding for #885](https://github.com/392fyc/Mercury/issues/885#issuecomment-7838768654) explains why a transcript,
exact quote and turn locator cannot prove authorship. An unidentified CLI send can appear as user input, and a peer
cannot grant authority. Apply the guide's “User authorization” section for standing approvals and direct confirmation.
