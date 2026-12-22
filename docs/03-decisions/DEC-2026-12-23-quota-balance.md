# DEC-2026-12-23: a light look at subscription quota

Decided by the user on 2026-12-23 ([#896](https://github.com/392fyc/Mercury/issues/896)).

- Peers can look at the subscription quota, for example before large tasks, so that a limit does not cut them off and new
  work goes to the subscription with room. The user need not name a leader each time.
- It is a reference: Mercury gives an example and a suggestion, and the agent decides (“额度阅读更像是一个参考……执行靠agent自己”).
- The mark for a nearly empty window is on trial at less than 5% remaining. Pi credit is out of scope.
- One-time wishes, such as using up a promotion or sparing one subscription, are the user's free-text note in
  `~/.mercury/quota-note.md`. The agent that hears one from the user writes it there. The note grants no roles or Git writes.
- It stays light: “如果使用这个额度阅读功能本身就是负担，那做这个功能的意义也就没有了”. One command, three lines of
  text, no guide, and a failure never holds up work.

An earlier candidate of the same pull request had a long guide, a structured exceptions file, a refresh command and
handling for many hypothetical inputs. It was dropped for that reason. Extend this only for a problem seen in real use.
