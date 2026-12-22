# Native Superpowers for Claude Code and Codex

Use [obra/superpowers v7.1.0](https://github.com/obra/superpowers/releases/tag/v7.1.0),
[MIT](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/LICENSE),
commit `522986dabe61efd8bee711a6ffe30df679cf6195`. The `superpowers-dev` marketplace in
that repository serves the plugin from the same checkout. Other marketplaces have separate pins.

## Adoption

Mercury ships guidance and inert examples. The project owner selects `superpowers` in
`.mercury/config.json`, replacing `subagent-dev`, and runs the normal Mercury update.
The two packs cannot be selected together. Keep `kb` for the KB checker and `paseo` for
team dispatch when used. Projects supply their own controlled Git entry and instructions.
Reconcile project workflow triggers in `AGENTS.md` and host developer instructions before enabling.
Permit skill selection only inside assigned work. Account for the pinned plugin's own startup
hook separately from Mercury's role guards. Preserve stricter restrictions.

The project owns host settings, helper rules, ignored files and KB indexes. In a separate
authorized change, merge the relevant example keys without removing existing settings.
Ignore `/.superpowers/` and prepare the [document indexes](docs/workflow.md#written-design-and-plan).
Verify the project instructions load in each host. Review ancestor instructions in nested checkouts.
Before user-level changes, obtain authorization, back up affected files and record restoration steps.
Check for existing installations, other users of the same marketplace name and conflicting pins first.

### Claude Code

Pinning the [marketplace by commit](https://code.claude.com/docs/en/plugins/marketplace-reference)
requires Claude Code 2.1.324 or later on every machine.
Merge [the settings example](examples/claude.settings.json) into `.claude/settings.json` after
resolving [helper permissions](#helper-permissions). From the trusted project, add the market if
missing and install on each machine. [Enabling alone](https://code.claude.com/docs/en/plugins/loading#enabled-in-project-settings-but-not-installed)
may leave the plugin uninstalled.

```sh
claude plugin marketplace add "obra/superpowers#522986dabe61efd8bee711a6ffe30df679cf6195" --scope project
claude plugin install superpowers@superpowers-dev --scope project
claude plugin list
```

The Windows pilot used 2.1.354. Verify the installed commit, project scope and skills in a new
session. Check the plugin's `SessionStart` bootstrap on startup, clear and compact. Resume alone
does not match this hook. Check existing read-only guards separately. Installation changes the
user plugin registries and cache even with project scope.

### Codex

In the Windows pilot (0.179.0), missing marketplace data prevented loading the project declaration.
First register the pin from outside the project, then install. Both commands change user settings.
`codex plugin add` enables the plugin for the whole user account.

```sh
codex plugin marketplace add obra/superpowers --ref 522986dabe61efd8bee711a6ffe30df679cf6195
codex plugin add superpowers@superpowers-dev
```

For a project-only adoption, restore the user plugin switch to disabled before starting other
sessions. Merge [the project example](examples/codex.config.toml) into the trusted project's
`.codex/config.toml`. Check the actual marketplace revision, plugin version and skill list in a
new session, then check an unrelated project. The pinned Codex manifest declares no startup hook.
See the [configuration reference](https://developers.openai.com/codex/config-reference/).

### Helper permissions

Use the six original scripts unchanged. Resolve `<PLUGIN_ROOT>` to each host's verified absolute
plugin directory at the pin above. Check the files against that commit. Use the literal path as
seen by the host, including quoting where required. Never use a wildcard for the directory,
version or script. Do not grant general shell access. The visual server is outside this list.

Use [Claude permissions](https://code.claude.com/docs/en/permissions) from the JSON example and
adapt [the Codex example](examples/codex.rules.example) in a project-owned `.codex/rules/*.rules`.
The examples allow each pinned helper with its native arguments. Review the arguments and
restrict optional output paths to the assigned workspace.

**Supervision is required.** [task-done](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/executing-plans/scripts/task-done#L20-L45)
executes the command after `--`. Allowing this script effectively permits arbitrary commands
through it. A host checking the outer command can miss a forbidden inner command.
[Codex allow rules](https://developers.openai.com/codex/rules/) can run outside the sandbox.
The examples accept this risk under supervision. Projects can restrict them further.
Before each run verify that the check is in the plan and allowed by both host and project.
Never route a denied command through the helper. On handback compare the ledger, actual
test output, logs and commit range.

Test normal and denied cases in an isolated task worktree, including Windows command parsing
and the real controlled Git entry. In the [Windows pilot](https://github.com/392fyc/Mercury/issues/893#issuecomment-7940092568),
Codex allowed both Git forms in `execpolicy check`. All 11 calls without `--` succeeded, but
the one `git add -- <paths>` failed. The cause is unconfirmed. The pilot did not exercise
`task-done` on Windows. Test its normal `--` form with an approved check before enabling.
Never relax Git safety or grant raw Git writes to make the examples work.

## Upgrade and removal

Mercury tracks the plugin release manifest for drift. Before changing the pin, compare both
marketplaces, manifests, hooks, workflow steps, plan header and helper arguments and behavior.
Update the examples and approved paths together. Recheck cold and cached loads, handback,
review and removal. A shared marketplace cache can affect other projects.

To remove, disable the plugin and retire only this adoption's project settings and helper rules.
Uninstall only if no other project needs the installation. Claude project uninstall can rewrite
tracked settings. Compare with the backup, preserve unrelated edits and check leftover registry
and cache entries. Remove the marketplace only if unused. Restore user settings under the original
authorization. Deselect the pack and apply again. Keep project documents and preserve any
outstanding evidence before retiring ignored workspaces.

Use only the commands for the installation being retired. Check for other users before each removal.

```sh
claude plugin uninstall superpowers@superpowers-dev --scope project
claude plugin marketplace remove superpowers-dev
codex plugin remove superpowers@superpowers-dev
codex plugin marketplace remove superpowers-dev
```
