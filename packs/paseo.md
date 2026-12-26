# Paseo pack

`paseo` is optional. It adapts a project to Paseo, the layer that runs the hosts' agents side by side
([decision](../docs/03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md)). Select it when a project moves to Paseo. It
adds a line to `AGENTS.md` that points agents to the dispatch guide.

| File in the pack | Use or read it |
|---|---|
| [mercury-dispatch.md](paseo/docs/mercury-dispatch.md) | Before you create, message or review with an agent in Paseo |
| [peer-start-prompt.md](paseo/docs/peer-start-prompt.md) | When the user creates a long-lived peer agent and fills in its starting prompt |
| [paseo-notes.md](paseo/docs/paseo-notes.md) | When a host behaves unexpectedly, to choose the Paseo tool settings, or to check a claim |
| [mercury_agents.py](paseo/scripts/mercury_agents.py) | For registrations and version 2 messages, as the dispatch guide describes |
| [mercury_quota.py](paseo/scripts/mercury_quota.py) | To see the subscription quota and the user's note |

## Set it up

1. Select `paseo` in `.mercury/config.json`, together with [git-safe](git-safe.md) or the project's equivalent, because the
   integrating agent needs a controlled Git entry.
2. Ignore `/.mercury/agents/` and `/.tmp/msg/` in the project's `.gitignore`. The team tool refuses to write otherwise.
3. [Install or apply](README.md#installation).

## Limits

- `rules/mercury-paseo.rules` gives Codex [prefix rules](https://developers.openai.com/codex/rules) that refuse the commands which
  control Paseo itself. The file lists what they do not cover.
- The pack installs no such rules for Claude Code. Mercury's own project adds the commands to `.claude/settings.json`.
- The pack does not isolate the Paseo daemon from agents. See
  [Tool settings the user makes](paseo/docs/paseo-notes.md#tool-settings-the-user-makes).
