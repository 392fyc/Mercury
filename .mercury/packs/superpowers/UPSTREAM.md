# Superpowers installation and removal

Use [obra/superpowers v7.1.0](https://github.com/obra/superpowers/releases/tag/v7.1.0)
([MIT](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/LICENSE)),
commit `522986dabe61efd8bee711a6ffe30df679cf6195`. The `superpowers-dev` marketplace serves the plugin
from that checkout. Verify the commit before use.

Mercury installs the [workflow](docs/workflow.md) in every project. Projects own host activation.
If the plugin is missing, report it and follow the workflow manually.
Merge only the relevant settings, ignore `/.superpowers/` and check that project instructions load.
Align skill triggers in project and host instructions while preserving stricter limits.
Before user-level changes, obtain authorization, back up affected settings and document rollback.
Check existing installations and shared marketplaces for conflicting pins first.

## Claude Code

[Pinning a marketplace by commit](https://code.claude.com/docs/en/plugins/marketplace-reference)
requires Claude Code 2.1.324 or later. Merge [the example](examples/claude.settings.json)
into `.claude/settings.json`. Omit `permissions.allow` unless the project approves
[helper access](#helper-permissions). [Enabling alone](https://code.claude.com/docs/en/plugins/loading#enabled-in-project-settings-but-not-installed)
may leave the plugin uninstalled. Even project installs update user registries and cache.
In the trusted project, add the market if missing and install on each machine.

```sh
claude plugin marketplace add "obra/superpowers#522986dabe61efd8bee711a6ffe30df679cf6195" --scope project
claude plugin install superpowers@superpowers-dev --scope project
claude plugin list
```

Check the project scope and skill list. The plugin's `SessionStart` hook matches startup, clear
and compact. Resume alone does not trigger it. Verify role guards independently.

## Codex

Register the pinned market outside the project before loading the project declaration.
Both commands change user settings. The second enables the plugin for the entire account.

```sh
codex plugin marketplace add obra/superpowers --ref 522986dabe61efd8bee711a6ffe30df679cf6195
codex plugin add superpowers@superpowers-dev
```

For project-only use, disable the user switch before starting other sessions. Merge
[the example](examples/codex.config.toml) into the trusted project's
[`.codex/config.toml`](https://developers.openai.com/codex/config-reference/).
An empty cache can leave the skill list empty even when enabled. Verify the live list in new
and resumed sessions and check an unrelated project. The pinned Codex manifest has no startup hook.

## Pi

From the project root install the [local package](https://docs.earendil.com/pi/latest/packages).
Install and removal both require project trust. Review the project and package before trusting
them or adding `--approve` for one command.

```sh
pi install -l git:github.com/obra/superpowers@522986dabe61efd8bee711a6ffe30df679cf6195
```

Check `.pi/settings.json`, ignore `/.pi/git/` and verify the checkout there. With `--no-approve`
the project package and bootstrap are absent. [Stock Pi](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/using-superpowers/references/pi-tools.md)
lacks subagent and task-list tools. Work sequentially in your own assignment and track tasks in the plan.

## Antigravity

Use an authorized [user installation](https://antigravity.google/docs/plugins/) for all projects
and worktrees. An ignored project checkout is absent from new worktrees. Use a clean local
checkout of the exact commit above. Verify `git rev-parse HEAD` there, then run from its parent
directory (assuming the checkout is named `superpowers`).

```sh
agy plugin validate ./superpowers
agy plugin install ./superpowers
agy plugin list
```

Check the installed revision and skills. Antigravity relies on skill descriptions without a startup
hook. Verify that a fresh design session loads `using-superpowers` and `brainstorming` given
[reported activation failures](https://github.com/obra/superpowers/issues/2750).

[Windows checks](https://github.com/392fyc/Mercury/blob/6c459de2ccd626ea506512e57d3b4772b59ac82c/packs/superpowers/UPSTREAM.md#pi)
covered Pi 1.11.0 loading and bootstrap with a local server and agy 1.6.2 skill use.
Paid Pi inference and end-to-end team work on both hosts remain unverified.

## Helper permissions

For preapproved helpers, replace `<PLUGIN_ROOT>` with the host's verified absolute plugin directory
in [Claude permissions](examples/claude.settings.json) or [Codex rules](examples/codex.rules.example).
Check all six scripts against the pin and quote paths as required by the host.
Never use wildcards for directories, versions or scripts. Do not grant general shell access.
The visual server is outside this list. Keep outputs inside the assigned workspace.

[task-done](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/executing-plans/scripts/task-done#L20-L45)
runs the command after `--`. Allowing this script effectively permits arbitrary commands through it.
A host checking the outer command can miss a forbidden inner command.
[Codex allow rules](https://developers.openai.com/codex/rules/) can run outside the sandbox.
Use the examples only under supervision. Verify every command against the plan, host and project.
Never route a denied command through a helper. Compare the ledger, actual output, logs and commit range.
Test allowed and denied cases in an isolated worktree before enabling, including the controlled Git
entry and `task-done` with `--`. On Windows, static policy checks can differ from runtime enforcement.

## Upgrade and removal

Mercury tracks the release manifest for drift. Before changing the pin, check marketplaces,
manifests, hooks, workflow, plan header and helpers. Update all examples, project pins and approved
paths together. Recheck fresh and cached loads, handback, review and removal.

Retire only this project's switches and helper rules. Preserve unrelated settings and outstanding
evidence. Check for other users before removing any shared installation or marketplace.
Use only the relevant commands under the authorization above.

```sh
claude plugin uninstall superpowers@superpowers-dev --scope project
codex plugin remove superpowers@superpowers-dev
pi remove -l git:github.com/obra/superpowers@522986dabe61efd8bee711a6ffe30df679cf6195
agy plugin uninstall superpowers
```

For an existing agy workspace copy, remove only Superpowers-specific entries from
`.agents/plugins.json`. Preserve shared paths and local edits. Retire only the clean plugin
checkout and its dedicated ignore entry. Verify removal in each affected worktree.

Claude uninstall can rewrite tracked settings. Compare with the backup. For an unused market,
use `claude plugin marketplace remove superpowers-dev --scope project` (omitting scope affects
all scopes) or `codex plugin marketplace remove superpowers-dev`. Restore user settings as
authorized, restart and verify the skill list. The Mercury workflow still applies.
