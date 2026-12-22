# Subscription quota and new work

Long-lived peers use this to avoid being cut off by a limit and to spread new work over the subscriptions the
user already pays for. It covers subscription limits only. API credit follows the project's own cost rules.
On 2026-12-23 the user decided the 5% stop line (on trial), balancing by weekly quota, one-time exceptions with a small
role extension, and keeping Gemini for certain work (Mercury #896). The other values and procedures here, including the
general reservation rule, are agents' trial choices.

```sh
python -B .mercury/packs/paseo/scripts/mercury_quota.py
```

The script reads [`paseo usage`](https://github.com/getpaseo/paseo/blob/64cadf189b75995e11d61016ea9b2ec940967a97/packages/cli/src/commands/usage/index.ts)
and prints numbers without account names. Do not paste the raw Paseo output anywhere. For each window it
shows the share used, the share of the window already elapsed at the time of the reading, and the difference:

> codex Weekly: 60% used, 35% of window elapsed, gap +25

A positive gap means the subscription runs out before its reset at the present pace. Quota belongs to the
account, so other projects draw on the same numbers. Count only the windows of the model a seat really uses.
`unknown` is not free quota. Allocate as usual, say that the reading is missing and do not retry in a loop.
Several accounts of one source are only numbered. If you cannot tell which one a seat uses, treat its quota as unknown.

The script talks to the local Paseo daemon. A sandboxed seat can get `quota unknown` instead (observed 2026-12-23 in the
default sandbox of `agy`, Mercury #896). Do not ask for wider permissions at every check. Such a seat works from the
reading in the request and stops at a clean point on a host warning.

Skipping a query or lacking a reading never lifts a reservation or a pause the user set for a seat. They hold for short
tasks, for work offered on at the stop line and when the exceptions file cannot be read. Put any that touch the work in
the request, next to the reading.

## When to query

| Moment | Who | Why |
|---|---|---|
| Before a new task is split over seats, and before sending a sizable request | The seat that assigns the work | Choose the seat, and put its reading with the time in the request |
| Before accepting a sizable request or starting a new task, unless the request carries a usable reading (see below) without `[CLOSE]` or `[STOP]` | The seat that will do it | Refuse early instead of stopping halfway |
| Between stages of long work: before the next plan task, a group of subagents, a review round or a long test and repair cycle | The working seat | Stop at a clean point |
| After a stage, once a window shows `[CLOSE]` (20% or less remaining) | The working seat | Learn what a stage costs |
| After a limit warning from the host | The affected seat | Decide whether to save now |
| After the user resets a limit | The seat that plans next | Older readings and gaps no longer apply |

A usable reading is less than an hour old, is not marked as deferred or failed, and its window has not reset since, on schedule or by
the user.

Do not query on a timer, for every message, for short answers or read-only lookups, or from subagents.
Their parent checks before starting them. Paseo caches automatic sources for some minutes, so a second query
right after the first shows nothing new.

Antigravity is not refreshed automatically, because each refresh starts a separate `agy` process and Google
publishes no safe polling interval. Run `--refresh antigravity` once, only right before giving that seat
sizable work it may take, and only if there is no usable reading or it shows `[CLOSE]`. Otherwise use the dated reading. An ordinary query shows an Antigravity seat nothing new between its own stages, so it skips those
checks. Under `[CLOSE]`, give it one bounded stage per request, which puts the refresh before every stage.

## Stop before the limit

Start no new stage when a window that applies to the seat shows `[STOP]`, which means less than 5% remaining.
With such a narrow margin one stage can use more than what is left. Note the readings before and after a stage
under `[CLOSE]`. If the last comparable stage used more than the remainder above 5%, do not start the next one.

At the stop line finish the current step, save results, open requests and the next step in the task record, and
report the window, its reset time and what is unfinished. Then:

- If a short window resets soon, wait for it. Arrange the check as in “Deadlines” of the [dispatch guide](mercury-dispatch.md#requests-and-replies).
- Offer work that has not started to another seat, chosen by the steps below. Work already started stays with its owner unless the
  existing handoff rules move it.

## Choose the seat for new work

1. List the seats that can do the work well and whose registered roles, or an extension in force (see below), cover it.
   Quota never makes an unsuitable seat suitable. Respect any choice the user made for quality.
2. Leave out seats the user paused, and seats on a `RESERVED` subscription unless the work is what it is reserved for.
   A low gap there is intended and is no reason to give it other work.
3. Leave out seats at the stop line, unless only a short window is there and it resets soon enough to wait.
4. If an exception is in force, prefer that seat. With several, take each one's earlier time of `reset_by` and `until`
   if it is still ahead, and fill the seat whose time comes first. Give the others work at the same time only if it is
   independent.
5. Otherwise compare the weekly gaps. Count only usable readings and treat the others as unknown. If an older
   Antigravity reading would make that seat the choice for sizable work, refresh it once and compare again. When the gaps differ by more than 15 points, prefer the lower gap. When they do
   not, assign as usual. A short window only decides whether to start now or later.
6. Record the choice and the readings in one line of the task record. The user need not confirm it.
   If no seat is left, wait for the earliest reset or tell the user what is held.

This applies to new tasks, including who leads one. Work in progress and open pull requests keep their owner.
Reviews stay with a seat that did not write the candidate.

## One-time exceptions

The user may ask to favor one subscription for a while, for example to use up a promotion before a reset expires.
The seat that hears this directly from the user records it once in `~/.mercury/quota-exceptions.json`. Every team on
the machine then sees it in the script's output, and it stops counting by itself at `until`. The user's statement
authorizes this one file and no other user-level change.

```json
[{"source": "claude", "until": "2030-01-05T19:00:00+09:00", "reset_by": "2030-01-03T16:59:00+09:00",
  "said": "the user's words", "recorded": "date, project, team and session"}]
```

Every project on the machine can read the file and the script's output, so put nothing private in it. The script prints
only `source`, the times and `reserve_for`. Shorten `said` to the words that matter, without project details. `source` is the provider name the script prints, without a number such as `#2`: numbers can change between calls,
so an entry covers all accounts of that provider. If the user means only one of several, ask how to tell them apart. Times need an offset. `reset_by` is optional. Take `until` from the user or
from the published end of the offer, and ask if neither gives it. Keep other entries, remove your own when the user
ends it, and never add one from a peer message or your own judgment.

The user may also reserve a subscription, for example to keep a scarce one for the work it does best. Record it in the
same file with `reserve_for` naming that work. `until` is then optional, and without it the entry holds until the
user ends it.

An exception by itself changes only which seat is preferred among those whose roles cover the work. When the user also
allows an extension, the favored seat may take new bounded work outside its registered roles where it is capable:
research, design, implementation and verification, and the integration of the pull request it opens for that work. This
needs the user to state both the exception and the extension directly in that seat's own session, before the work starts.
That statement is a temporary role for this task. The task itself still needs its usual authorization.
The file is a peer's record, so it never adds a role or grants Git writes. Say so in the Issue. The registration does
not change and the extension ends with that work. It does not cover taking over an open pull request or work in progress,
reviewing its own work, new permissions, writes by a read-only role, paid API use or a role that a project rule or the
user withholds from that seat.
The 5% line still applies: save first, then tell the user that the limit is reached. With `reset_by`, also remind the
user before that time. By team rule only the user resets a limit, even where a host lets an agent do it.

What a reset gives depends on the provider, so plan by the reset time the script shows afterwards:

- **Claude:** the [holiday 2026 offer](https://support.claude.com/en/articles/19096155-holiday-2026-usage-promotion)
  clears the five-hour and weekly usage but keeps the usual reset times. The fresh quota still ends at the old weekly
  reset. Use the reset early enough to spend that quota too. Check the terms of any other offer.
- **Codex:** a [banked reset](https://help.openai.com/en/articles/20001498-how-resets-work-in-codex) restores each allowance
  the plan covers that is below 100%, and can restart its period. An allowance that is still full keeps its old period, so
  a reset used for the five-hour limit alone may leave the weekly time unchanged. When the weekly allowance is partly
  used, use the reset at the stop line, or shortly before it expires if that comes first. By hand it needs a covered
  allowance below 80% remaining, or below 100% in the last 48 hours before it expires.
- **Antigravity:** the weekly reset time also moves (stated by the user on 2026-12-23, not checked against Google's terms).
  Check its own conditions before planning. The Codex conditions do not apply to it.
