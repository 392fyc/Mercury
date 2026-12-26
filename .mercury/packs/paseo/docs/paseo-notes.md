# Paseo notes for special cases and maintainers

Installed by Mercury (pack `paseo`) at `.mercury/packs/paseo/docs/paseo-notes.md`; do not edit the installed copy.
Daily rules are in [mercury-dispatch.md](mercury-dispatch.md), “the guide”, which links to a section here when you need
it. Read “Known problems” when a host behaves unexpectedly, and “Baseline” and “Sources” when the user requests a Paseo
investigation or you check a claim. Mercury Issues #831, #833, #882 and #907.

## Tool settings the user makes

Enabling Paseo tools is the user's decision. Before agents get them, exclude these with `paseoTools.disabledTools`,
separately for each custom provider, and verify the resulting catalog before relying on it:

- `respond_to_permission`, `set_agent_mode` and other permission responses and mode changes. They belong to the user.
  Reading `list_pending_permissions` is a separate catalog choice for the user.
- Schedules and heartbeats.
- `create_terminal` and `send_terminal_keys`. They can run shell commands. Whether the host's shell-command rules
  inspect that path is **unverified**.
- `create_workspace`, `archive_workspace`, and workspace update and rename tools where exposed.
- `kill_agent` and `update_agent`.

The user runs `paseo reload` after changing the user-level configuration, then starts a new agent or restarts an
existing one with `paseo agent reload <id>`. A running session keeps the catalog it started with.

The catalog is not a security boundary for host-shell access, and session tool policies only answer permission requests:
they remove no tool and cannot require a provider to prompt for every call. The daemon still refuses an agent raising
its own mode or enabling unattended options for itself, permission answers outside its descendants and reserved
`paseo.*` labels, but it does not cap a created agent's mode at its creator's, and it leaves mode changes on other agents
and schedules to the caller's host permission flow.

## Sending with the CLI

Windows can truncate multiline command arguments, so give the CLI a file. The
[checks before every send](mercury-dispatch.md#before-every-send) apply here too.

1. Verify your own host session against your unique registration and the ID and provider in `paseo inspect`. If an
   inherited `PASEO_AGENT_ID` conflicts, stop. If it is absent, supply your verified ID only to the sending process.
2. Confirm that everyone with access to the ignored message directory may read the content.
3. Run `msg-write` with `--print-file` added. If it succeeds, pass the UTF-8 path it prints as one argument to
   `paseo send --no-wait --json --behavior queue --prompt-file <path> <verified-id>`.
4. After confirmed admission, and once the original is saved in the task record, you may remove that exact file. On
   uncertain admission keep it and reconcile.

## Lost or held messages

- A later steer or interrupt from an agent can carry earlier agent messages. A person's leaves queued items in place.
- A transient dispatch failure before admission returns the batch to the queue.
- Stopping an active turn can lose unread steers and the messages they carried.
- Mark confirmed held attempts undelivered. A direct non-command prompt, a new message or Send now can release them.
  Respect pauses.
- Parallel finish notices are combined after two quiet seconds, then steer with queue fallback.

## Running tests in Codex cloud

Use this when local test runs disturb the user's machine, for example a Godot suite that opens windows. The results are
from a full-access Codex session (observed 2026-12-11, Codex CLI 0.175.0, Mercury #875).

1. Start a run only within the task's authorization. The cloud copy sees only pushed commits. The integrating agent
   pushes the candidate through the controlled Git entry once the push conditions hold, including the review before
   push. An executor that needs a cloud run hands the request back (rule 2).
2. The user creates a cloud thread for test runs only, bound to the target environment, and gives its UUID. Its copy is
   then disposable. Never reset a copy that may hold someone's unsaved work.
3. Put the candidate's full commit SHA in the prompt and resume that thread:
   `codex exec resume --cloud --json <thread UUID> "<prompt>"`. A new run did not work:
   `codex exec --cloud --env <runtime environment ID>` failed with `INVALID_ARGUMENT`, and without `--env` the
   repository was missing ([openai/codex#50182](https://github.com/openai/codex/issues/50182)).
4. The copy is the environment's own clone, not a project checkout or branch, and keeps files from earlier runs. Have the
   prompt do this in that copy before testing:
   - run `git fetch origin <branch>` and stop without testing unless `FETCH_HEAD` equals that SHA;
   - run `git checkout --detach --force <sha> && git clean -ffd`, and with submodules also
     `git submodule sync --recursive && git submodule update --init --recursive --force &&
     git submodule foreach --recursive git clean -ffd`;
   - report `HEAD` and `git status --porcelain --ignore-submodules=none --untracked-files=all`, which must be empty.
5. Clear ignored build caches too when the project's tests do not rebuild them. Count the result only when the reported
   `HEAD` equals the candidate.
6. Wait with a deadline as the task contract describes, and report a run that did not finish with its last output. Runs
   use the ChatGPT plan allowance shared with local Codex use.

## Why the fingerprint command looks like this

What each part of the [command](mercury-dispatch.md#checking-that-a-review-changed-nothing) catches:

- `HEAD`: a branch that moved from one clean commit to another.
- `&&`: a failed step, also where the host switches `set -e` off.
- `--binary`: the content of a binary change, not just a fixed "Binary files differ" line.
- `--no-textconv --no-ext-diff`: changes that a configured text conversion or external diff driver can hide.
- `--ignore-submodules=none`: submodule changes that a submodule's `ignore` setting hides.
- `submodule foreach`: the changes inside each initialized submodule, at any depth. The top-level diff shows only its
  commit and a `-dirty` mark.
- The `$u` test: untracked files inside a submodule, which appear in none of the other output.

The command covers what Git sees, not the bytes on disk: Git normalizes line endings by `.gitattributes` and
`core.autocrlf`.

## Known problems

- On Windows the Desktop `paseo.cmd` wrapper truncated a multiline `paseo run` prompt after its first line
  (observed 2026-12-11, Paseo 0.20.3, Mercury #875) and multiline `inspect` arguments
  (observed 2026-12-16, Paseo 0.21.5).
- On Windows `git worktree remove` failed with `Permission denied` on the emptied directory while another agent's shell
  waited inside a blocking `paseo send` (observed 2026-12-01, Paseo 0.18.2). Use `--no-wait`. `Win32_Process` shows
  command lines, not working directories.
- Codex probably cannot stage in a task worktree from a session based in the main checkout: the index lives under the
  main checkout's `.git`, outside its `workspace-write` permissions (inferred from documentation, not tested).
- A native Codex subagent's shell started in the main checkout and had to enter the worktree
  (observed 2026-12-01, Paseo 0.18.2).
- The Codex agent had no tool to compact its own session (observed 2026-12-01, Paseo 0.18.2). Whether it can trigger
  `/compact` itself, and keeps `AGENTS.md` afterwards, is **unverified**.
- OpenAI defines the Codex Auto preset as `workspace-write` with `on-request` approval. Commands the sandbox allows run
  without approval, and auto-review of eligible requests does not change the sandbox boundary. Whether Paseo's default
  mode prompts for a given read-only Git command is **unverified**.

## Baseline

Only when the user requests a Paseo investigation, compare
[this release](https://github.com/getpaseo/paseo/releases/tag/v0.21.5) with the current one. Verify the tag's commit and
use its full ID in the base address below. After verification, update the guide's baseline line and these sources
together in the same Mercury pull request.

## Sources

Paseo paths are relative to `https://github.com/getpaseo/paseo/blob/64cadf189b75995e11d61016ea9b2ec940967a97/`. A bare
`#L` range belongs to the path before it.

| Subject | Sources |
|---|---|
| Tool settings | `docs/providers.md#L98-L113`, `public-docs/mcp.md#L70-L75`, `packages/cli/src/commands/agent/reload.ts#L25-L28`, `packages/server/src/server/agent/agent-caller-policy.ts#L238-L264`, <https://github.com/getpaseo/paseo/pull/12446> |
| Rule 1 | `public-docs/mcp.md#L180-L186`, `packages/cli/src/commands/agent/run.ts#L29-L48`, `packages/server/src/server/agent/create-agent-mode.ts#L45-L84`, `packages/desktop/bin/paseo.cmd#L12-L16`, <https://github.com/getpaseo/paseo/issues/5589> |
| Rule 3 | <https://docs.github.com/en/rest/repos/rules?apiVersion=2022-11-28> (30 rules per page by default), <https://cli.github.com/manual/gh_api> |
| Rule 5 | <https://developers.openai.com/codex/agent-approvals-security> |
| Rule 9 | `public-docs/mcp.md#L87-L88`, <https://learn.chatgpt.com/docs/agent-approvals-security#protected-paths-in-writable-roots>, <https://learn.chatgpt.com/docs/agent-configuration/subagents> |
| Rule 11 | `public-docs/sdk/agents.md#L106`, `public-docs/mcp.md#L122` |
| Status, provider | `public-docs/mcp.md#L96-L102`, `packages/cli/src/commands/agent/inspect.ts#L110-L119`, `public-docs/sdk/reference.md#L123`, `docs/agent-lifecycle.md#L172-L180` |
| Reachable, paused | `docs/agent-lifecycle.md#L36-L55`, `packages/server/src/server/bootstrap.ts#L1700-L1706`, `packages/app/src/composer/queue/track.tsx#L239-L247`, `packages/app/src/composer/queue/view.ts#L33-L63`, `packages/server/src/server/agent/agent-messages/delivery.ts#L1061-L1125`, `#L1243-L1275`, `#L1678-L1684` |
| Sending, modes | `packages/cli/src/commands/agent/send.ts#L52-L54`, `#L108-L144`, `#L217-L230`, `packages/server/src/server/agent/tools/paseo-tools.ts#L1512-L1539`, `#L2415-L2418`, `#L2469-L2481`, `docs/agent-lifecycle.md#L154-L199` |
| Sender identity | `packages/server/src/server/auth.ts#L190-L227`, `packages/server/src/server/agent/agent-messages/envelope.ts#L104-L115`, `#L254-L273`, <https://github.com/getpaseo/paseo/issues/9574>, <https://github.com/getpaseo/paseo/issues/12685> |
| Notices, deadlines | `packages/server/src/server/agent/finish-subscriptions/index.ts#L382-L412`, `packages/server/src/server/agent/agent-messages/delivery.ts#L1090-L1125`, `packages/server/src/server/agent/agent-mcp.e2e.test.ts#L1826-L1856`, `public-docs/mcp.md#L100-L111`, `docs/agent-lifecycle.md#L208-L263`, `#L158-L168`, <https://github.com/getpaseo/paseo/pull/11872> |
| Codex `/compact` | `public-docs/mcp.md#L100-L102`, `packages/server/src/server/agent/providers/codex-app-server-agent.ts#L6365-L6423`, <https://learn.chatgpt.com/docs/developer-commands?surface=cli#keep-transcripts-lean-with-compact> |
