# Context continuity in Claude Code and Codex

Use the project brief to restore decisions after compaction. In the [five-session study](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/04-research/mercury/context-compaction-2026-11.md)
22 of 26 compactions followed inactivity. A path alone did not restore the rule text.
These were the largest sessions in the sample. They do not establish a universal threshold or
show that context length caused a particular error. Keep the host's own compaction and one short brief.

Compaction replaces the conversation with a summary. Claude Code's [context-window documentation](https://code.claude.com/docs/en/context-window)
says the root `CLAUDE.md` and unscoped rules are re-injected from disk, and up to five previously read files are
re-read; a file over 5,000 tokens comes back as a path reference. Whether `AGENTS.md` discovered through the Project
instructions setting is restored after compaction is **unverified** here. A previously read file therefore returns
with its content only when it meets the documented recency and size limits.
A rule table or a preferences file read at session start is therefore gone after the first compaction, and on this
setup most compactions are idle compactions: by default Claude Code compacts a session over 200K tokens that has
been left for about an hour.

## What is set up

Both parts are user-level configuration, outside this repository. Changes to them are recorded in a Mercury Issue,
not delivered by pull request.

| Part | Setting | Why |
|---|---|---|
| Auto-compact window | `autoCompactWindow: 400000` in the user settings file | The default for a 1M-context model is about 967K. A window saved for one model with `/autocompact <value>` takes precedence over this key for that model. Start a new session after changing it: a user report says a running session keeps its old value |
| Idle compaction | default (on, 200K minimum) | Turning it off makes every return to a long session reprocess the whole uncached context |
| SessionStart hook | runs on every source (`startup`, `resume`, `clear`, `compact`, `fork`) and injects the briefs that apply | Puts the rules back after each compaction |

## Briefs

A brief is one short page, `brief.md`, that a project keeps so that it can be injected. It holds what must not be
forgotten in the middle of work, and nothing else.

The hook reads the project brief from the project's bucket in its memory root. It also supports a project
brief in the main checkout's ignored `.mercury/memory/brief.md`. The hook walks up from the worktree to find
`.mercury/memory/`. Long-lived Paseo peers reread the project brief and AGENTS.md at the start of each new task.
AGENTS.md retention in the Paseo Codex session was not verified in #833.

Rules for the pages:

- **Size.** All briefs injected into one session share 6,000 characters. The count is in characters, not bytes: a
  Chinese character counts one, although it takes three bytes in the file, so `wc -c` (and `wc -m` in a shell
  without a UTF-8 locale) reports about three times the real size of a Chinese page. Measure with
  `python -c "import sys;print(len(open(sys.argv[1],encoding='utf-8').read().strip()))" <file>`, or read the
  count the hook prints beside each injected page. The hook never cuts a page: a page that does
  not fit is left out, and the session is told to read the file and to tell the user that the page needs trimming.
  If the hook's whole output would still pass 9,500 characters (very long paths), it injects no page body and names
  the files to read instead.
- **Current state only.** Write what holds now. When a decision replaces an earlier one, change the line and delete
  the old one; do not stack dated sections that each claim priority. History stays in Git, Issues and the KB.
- **Project brief:** the user's standing preferences for the project and the few rules whose breach the user has had
  to correct more than once. Point to the full rule document for the rest.
- **Say whose words they are.** Mark a line as the user's decision or as the agent's inference. A later session
  cannot tell them apart otherwise.
- **Update at the moment of the decision.** Record the settled decision in the KB page that governs it.
  Update the project brief when the decision changes a standing preference or an instruction the brief already carries.
- A brief is memory, not authority: design facts and decisions of record stay in the design library and the KB.

A project without a `brief.md` is told where its brief belongs: the hook prints the location it computed for that
project's layout, says the page is created only when the user asks, and says not to commit it (#816).

When the hook reports a page over its size limit, tidy it at a natural pause under this rule:

- **Tidying does not reopen anything.** An old open item is checked against the KB first. What has an answer is
  recorded with where the answer is; what the user said to do later is recorded as deferred, with the user's words
  and the condition for taking it up; what the rules leave to the agent is decided and labeled as inference. None of
  these becomes a question to the user. The first rewrites of long checkpoints did the opposite: they turned every
  old pending line into "please confirm", including matters the KB had settled and matters the user had deferred.

## Checking that it works

- **Window:** in a new session, `/autocompact` shows the window in effect. In a transcript, `compactMetadata.preTokens`
  on a `compact_boundary` entry shows where a compaction fired.
- **Injection:** after a compaction the transcript has a `hook_success` attachment named `SessionStart:compact`; its
  output contains the brief text.
- **Too long:** a page left out for size is announced in the session with its path and length.

## What this does not do

- It does not re-inject on every turn. The briefs are injected once per start or compaction and drift away again as
  the context grows.
- It does not replace handoff. A new session for a new batch of work still starts from a handoff; the handoff can be
  short when the project brief is current.

## Codex

The same SessionStart hook script is installed for Codex and injects the same briefs; the two hosts share one
project `brief.md`.

- **Compaction threshold: unchanged.** Codex already compacts at about 95% of the model's window (measured: mostly 237K to
  248K on 258,400-token models and 443K to 452K on 475,000-token models, with a few outliers), so there is nothing to lower.
- **Injection limit:** Codex measures a hook's `additionalContext` in tokens; the limit for this hook is set to 10,000
  so that 6,000 mostly Chinese characters fit.
- **Verified, manual:** after a manual `/compact` the hook's message appears again before the next user message (Codex
  0.167).
- **Verified, automatic in the middle of a turn (#819):** in one long main session, all 52 automatic compactions kept
  the AGENTS.md instructions in the compacted history, and the hook's message came back a few entries after each one.
  In subagents (28 compactions across several sessions), AGENTS.md was kept as well, but no hook message appeared
  again (whether the hook ran without output was not checked);
  a brief the hook injected when the subagent started stays inside the compacted history. Read from the sessions'
  rollout files: a `compacted` entry, then its `replacement_history`, then the developer message that follows.
- Codex skips a hook whose definition changed until it is trusted again with `/hooks`, and a running session keeps
  the hooks it started with.
