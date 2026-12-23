# Superpowers

Mercury uses [obra/superpowers v7.1.0](https://github.com/obra/superpowers/releases/tag/v7.1.0)
under the [MIT license](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/LICENSE).
The pinned commit is `522986dabe61efd8bee711a6ffe30df679cf6195`.

## Project settings

Mercury configures the project. The user of each computer handles plugin installation and repair.

- `.claude/settings.json` declares the pinned `superpowers-dev` marketplace, enables the plugin,
  sets `CLAUDE_CODE_SYNC_PLUGIN_INSTALL=1` and disables companion telemetry with `SUPERPOWERS_DISABLE_TELEMETRY=1`.
- `.codex/config.toml` declares the same pinned marketplace and enables the plugin.
- `.pi/settings.json` declares the Git package at the pinned commit.
- The managed `.gitignore` block excludes `/.superpowers/` and `/.pi/git/` and makes exceptions for
  those three settings files. The project owns the rest of each file and its permission rules.

## Where users install the plugin

- [Antigravity](https://antigravity.google/docs/plugins/) has no equivalent project switch.
  The user installs the plugin once per computer.
- [Claude Code's terminal interface](https://code.claude.com/docs/en/plugins/loading#enabled-in-project-settings-but-not-installed)
  requires a one-time installation per project. In 2.1.355 that covers the main checkout and its worktrees.
  The [synchronous installation setting](https://code.claude.com/docs/en/env-vars)
  applies to non-interactive runs.

## Helper permissions

Only the user of that computer can approve helper access. Claude user rules apply across projects.
Before allowing any of these scripts, verify all six against the pinned commit under `skills/`:

- `subagent-driven-development/scripts/` — `sdd-workspace`, `sdd-repo`, `task-brief`, `review-package`
- `executing-plans/scripts/` — `task-start`, `task-done`

Use each script's full absolute path, with no wildcards in the path. Do not allow the entire shell.
A wildcard path would also allow a script of the same name in another folder. For Claude Code, list each path both
with and without quotes (tested with 2.1.355).
[task-done](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/executing-plans/scripts/task-done#L20-L45)
can run any command after `--`. The host may see only the outer command. Check each invocation
against the approved plan and never route a forbidden command through a helper.

In Codex, an [`allow` rule](https://developers.openai.com/codex/rules/) runs the command outside the
sandbox without asking. On Windows, Antigravity's [command sandbox](https://antigravity.google/docs/sandbox/)
hides the user folder that holds the plugin, so its helper commands must run outside that sandbox.

## Updating the pin

Mercury maintainers verify the release, license and commit, then update this file, the settings in
`packs/superpowers/pack.json` and `.mercury/state/upstream-manifest.json`. Review the skill and helper
changes against `docs/workflow.md`. Check that the skill names in `packs/core/roles/dev.md` still exist.
Claude Code skips an unknown name and only writes a [debug message](https://code.claude.com/docs/en/sub-agents#preload-skills-into-subagents).
Regenerate the managed settings, installed files and lock with
`python tools/mercury.py apply --target .` and verify with `check --target .`. Recheck skill loading
on each host. Review existing helper permissions with the user before allowing new paths.
