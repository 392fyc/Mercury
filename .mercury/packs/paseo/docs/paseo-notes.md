# Paseo notes for special cases and maintainers

Installed by Mercury (pack `paseo`) at `.mercury/packs/paseo/docs/paseo-notes.md`; do not edit the installed copy.
Daily rules are in [mercury-dispatch.md](mercury-dispatch.md), “the guide”, which links to a section here when you need
it. Read “Known problems” when a host behaves unexpectedly, and “Baseline” and “Sources” when the user requests a Paseo
investigation or you check a claim. Mercury Issues #831, #833, #907 and #910.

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
`paseo.*` labels, but it does not cap a created agent's mode at its creator's, and it leaves mode changes on other
agents and schedules to the caller's host permission flow.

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
4. The copy is the environment's own clone, not a project checkout or branch, and keeps files from earlier runs. Have
   the prompt do this in that copy before testing:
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

- For an existing agent’s heartbeat, `paseo schedule inspect` and `paseo schedule logs` report `Schedule not found`.
  Find the heartbeat ID in `paseo schedule ls --all --json`. Check the target (first seven characters of the agent ID),
  `status` and `nextRunAt`. The last run starts with `nextRunAt` already null. This check grants no permission to create
  another heartbeat (observed 2026-12-30, Paseo 0.22.4, Mercury #918).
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
[this release](https://github.com/getpaseo/paseo/releases/tag/v0.22.4) with the current one. Verify the tag's commit and
use its full ID in the base address below. After verification, update the guide's baseline line and these sources
together in the same Mercury pull request.

## Sources

Paseo paths are relative to `https://github.com/getpaseo/paseo/blob/c0accf5796c054f3c5a7efb20db2e85ea9af049e/`. A bare
`#L` range belongs to the path before it.

| Subject | Sources |
|---|---|
| Tool settings | `docs/providers.md#L99-L114`, `public-docs/mcp.md#L73-L78`, `packages/cli/src/commands/agent/reload.ts#L25-L28`, `packages/server/src/server/agent/agent-caller-policy.ts#L238-L264`, <https://github.com/getpaseo/paseo/pull/12446> |
| Rule 1 | `public-docs/reference/mcp.md#L48-L58`, `packages/cli/src/commands/agent/run.ts#L29-L48`, `packages/server/src/server/agent/create-agent-mode.ts#L45-L84`, `packages/desktop/bin/paseo.cmd#L12-L16`, <https://github.com/getpaseo/paseo/issues/5589> |
| Rule 3 | <https://docs.github.com/en/rest/repos/rules?apiVersion=2022-11-28> (30 rules per page by default), <https://cli.github.com/manual/gh_api> |
| Rule 5 | <https://developers.openai.com/codex/agent-approvals-security> |
| Rule 9 | `public-docs/mcp.md#L31-L32`, <https://learn.chatgpt.com/docs/agent-approvals-security#protected-paths-in-writable-roots>, <https://learn.chatgpt.com/docs/agent-configuration/subagents> |
| Rule 11 | `public-docs/sdk/agents-and-workspaces.md#L162`, `public-docs/reference/mcp.md#L154-L157` |
| Sending and answering | `skills/paseo/SKILL.md#L109-L123`, `public-docs/orchestration.md#L82-L105`, `docs/agent-lifecycle.md#L154-L206`; sender mark: `packages/server/src/server/agent/agent-messages/envelope.ts#L104-L119`; CLI sender: `packages/cli/src/commands/agent/send.ts#L221-L227` |
| Usage limits | The CLI shows no `lastError`: `packages/cli/src/commands/agent/ls.ts#L93-L114`, `packages/cli/src/commands/agent/inspect.ts#L111-L138`, and `paseo logs` listed no limit error of two agents that had one (observed 2026-12-27, Paseo 0.22.4). `docs/agent-lifecycle.md#L36-L55`; status fields, with no pause among them: `packages/protocol/src/messages.ts#L1091-L1125`; a new message reopens a stopped peer's queue: `docs/agent-lifecycle.md#L164`; a new run clears the last error: `packages/server/src/server/agent/agent-manager.ts#L5642`. Open upstream: queued messages are also tried while the provider is failing, <https://github.com/getpaseo/paseo/issues/14115> |
| Notices | `skills/paseo/SKILL.md#L157-L161`, `docs/agent-lifecycle.md#L210-L249`. Sending no longer subscribes the sender: <https://github.com/getpaseo/paseo/issues/13665> |
| User authorization | A CLI send without a sender can look like user input: <https://github.com/getpaseo/paseo/issues/9574>, <https://github.com/getpaseo/paseo/issues/12685> |
| Codex `/compact` | `packages/server/src/server/agent/providers/codex-app-server-agent.ts#L6522-L6580`, <https://learn.chatgpt.com/docs/developer-commands?surface=cli#keep-transcripts-lean-with-compact> |
