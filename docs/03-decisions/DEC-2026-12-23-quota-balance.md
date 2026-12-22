# DEC-2026-12-23: peers balance new work by subscription quota

Decided by the user on 2026-12-23 ([#896](https://github.com/392fyc/Mercury/issues/896)). The operating rules are in
`packs/paseo/docs/quota.md`.

## User decisions

- Agents should read their own limits, first to avoid being interrupted close to a limit, and second to use the
  weekly quotas evenly: “不至于某一方承担过重任务，另一方几乎没怎么用”.
- The team adjusts by itself who leads. The user states only one-time exceptions, such as a planned reset or an
  expiring promotion: “由我来一次性声明偏重”.
- During such an exception: “这种情况下我允许小范围的职责扩展”.
- The stop line is on trial at 5%: “任一限制剩余不足 10% 显得太多了，先试点5%。而且什么时候查询很重要”.
- Resets differ: “这是claude特有的重置，其他codex和agy都会改变周重置时间”. Claude's offer keeps the weekly reset time.
  A Codex reset moves it only when the weekly allowance is itself restored ([OpenAI](https://help.openai.com/en/articles/20001498-how-resets-work-in-codex)).
- Gemini is kept mainly for game design in a downstream project, and this team's Gemini rests for now:
  “gemini的使用反而是最需要小心的，gemini的创意很好，所以我更偏向用在……玩法设计上。本team的gemini可以暂时休眠。”
- Pi credit is out of scope. Quota shared by all projects is accepted, and only the assignment of coming work is managed.

## Reasons and limits

Paseo already collects the limits (`paseo usage`), so Mercury adds no fetcher, timer or scheduler, only a filter and
rules. The filter exists because the raw output names the accounts. Antigravity is read on demand because its query
starts a process and upstream marks it as manual.

These parts are agent choices, open to correction by trial: the 15-point difference that shifts new work, the 20% mark
for closer checks, the one-hour age limit for a reading, the table of moments to query, the reservation entry in the
exceptions file, and the reading that an exception file only changes which seat is preferred, while any work outside a seat's roles needs
the user's own statement of the exception and the extension in that seat's session. The last one follows from the
[peer decision](DEC-2026-12-01-peer-agents.md): a peer's record cannot grant authority.

Moving only new work keeps one owner per pull request and independent review. The general reservation rule is the
agents' reading of the Gemini decision. Low use of a reserved subscription is intended, so the balance rule must not
send it other work. A percentage does not predict what a task will cost, so the rules rely on stage boundaries and
measured stages instead of forecasts.
