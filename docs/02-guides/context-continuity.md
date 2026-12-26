# Context continuity in Claude Code and Codex

Compaction replaces the conversation with a summary, so rules and settled decisions read earlier are lost. A user-level
SessionStart hook puts them back by injecting the project's `brief.md` at every start and after every compaction. Keep the
host's own compaction and one short brief.

A brief is memory, not authority. Design facts and decisions of record stay in the design library and the KB.

## Writing the brief

One short page with what must not be forgotten in the middle of work, and nothing else:

- the user's standing preferences for the project, and the few rules whose breach the user had to correct more than once.
  Point to the full rule document for the rest;
- **current state only.** When a decision replaces an earlier one, change the line and delete the old one. Do not stack
  dated sections that each claim priority. History stays in Git, Issues and the KB;
- **whose words they are.** Mark each line as the user's decision or the agent's inference. A later session cannot tell
  them apart otherwise.

**When to update.** At the moment of the decision, record it in the KB page that governs it. Change the brief only when the
decision changes a standing preference or an instruction the brief already carries.

**Location.** The hook reads the brief from the project's bucket in its memory root, or from the ignored
`.mercury/memory/brief.md` of the main checkout, which it finds by walking up from the worktree. For a project without a
brief it prints the location it computed. Create the page only when the user asks, and do not commit it (#816).

**Length.** All briefs injected into one session share 6,000 characters. The hook prints the count beside each page. To
measure one yourself, run
`python -c "import sys;print(len(open(sys.argv[1],encoding='utf-8').read().strip()))" <file>`. Do not use `wc -c`, or
`wc -m` in a shell without a UTF-8 locale: they report about three times the real size of a Chinese page.

**Too long.** The hook never cuts a page. It leaves out one that does not fit and tells the session to read the file and
to tell the user that it needs trimming. If its whole output would still pass 9,500 characters, it injects no page body
and names the files to read. Tidy the page at a natural pause, without reopening anything. Treat old open items as
“Questions to the user” in `packs/core/docs/mercury-task-contract.md` says, and record an answered item with where the
answer is.

## What comes back, and what does not

- The brief is injected once per start or compaction, not on every turn, and fades as the context grows. Long-lived Paseo
  peers reread the project brief and AGENTS.md at the start of each new task.
- Claude Code re-injects the root `CLAUDE.md` and unscoped rules from disk and re-reads up to five previously read files. A
  file over 5,000 tokens comes back only as a path
  ([documentation](https://code.claude.com/docs/en/context-window)). A rule table read at session start is therefore gone
  after the first compaction. Whether `AGENTS.md` found through the Project instructions setting comes back is
  **unverified**.
- Codex kept the AGENTS.md instructions in the compacted history in every automatic compaction checked (#819), in main
  sessions and subagents. The hook's message came back in the main session, after manual and automatic compactions. In
  subagents it was not seen again, but a brief injected at their start stays in the compacted history. Whether a Paseo
  Codex session retains AGENTS.md was not verified (#833). The measurements are in the
  [earlier version of this guide](https://github.com/392fyc/Mercury/blob/d8e7051a61baceef5ec1613b9f559a69f229e08b/docs/02-guides/context-continuity.md#codex).
- It does not replace a handoff. A new session for a new batch of work still starts from one, which can be short when the
  brief is current.

## User-level settings

These live outside this repository. Record changes to them in a Mercury Issue instead of a pull request.

| Setting | Value | Reason |
|---|---|---|
| Claude Code `autoCompactWindow` (user settings file) | `400000` | The default for a 1M-context model is about 967K. A window saved for a model with `/autocompact <value>` takes precedence for that model. Start a new session after changing it: a user report says a running one keeps the old value. |
| Claude Code idle compaction | default: on, from 200K tokens after about an hour | Without it, every return to a long session reprocesses the whole uncached context. In the [five-session study](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/04-research/mercury/context-compaction-2026-11.md), 22 of 26 compactions followed inactivity. |
| SessionStart hook, both hosts | every source: `startup`, `resume`, `clear`, `compact`, `fork` | The same script and the same `brief.md` serve Claude Code and Codex. |
| Codex compaction threshold | unchanged | Codex already compacts at about 95% of the model's window. |
| Codex limit for this hook's `additionalContext` | 10,000 tokens | Codex counts tokens, and 6,000 mostly Chinese characters must fit. |

The study took the largest sessions of its sample. It found that a path alone did not restore the rule text. It sets no
universal threshold and does not show that context length caused a particular error.

Codex skips a hook whose definition changed until it is trusted again with `/hooks`, and a running session keeps the hooks
it started with.

## Checking that it works

- **Window.** In a new Claude Code session `/autocompact` shows the window in effect. `compactMetadata.preTokens` on a
  `compact_boundary` transcript entry shows where a compaction fired.
- **Injection.** After a compaction the Claude Code transcript has a `hook_success` attachment named
  `SessionStart:compact` whose output contains the brief. In a Codex rollout file, look for a `compacted` entry, its
  `replacement_history` and the developer message that follows.
- **Too long.** The session announces a page left out for size with its path and length.
