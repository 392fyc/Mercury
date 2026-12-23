# Native Superpowers for Claude Code, Codex, Pi and Antigravity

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
resolving [helper permissions](#helper-permissions). Omit the example's `permissions.allow` if the
project does not preapprove helpers. From the trusted project, add the market if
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
user plugin registries and cache even with project scope. On Windows, a resumed 2.1.355 session
listed all 15 skills and invoked one successfully.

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

On Windows with Codex 0.179.0 the project switch alone listed zero skills with an empty cache
and 15 with the plugin cached. A resumed session eventually loaded skills too. Check the live
session's list before use, as the first resume did not refresh it.

### Pi

Both local install and removal require project trust. Review the project and package before
trusting the project or adding `--approve` for one command. From the project root, install the
[project package](https://docs.earendil.com/pi/latest/packages):

```sh
pi install -l git:github.com/obra/superpowers@522986dabe61efd8bee711a6ffe30df679cf6195
```

On Windows, Pi 1.11.0 recorded the pin in `.pi/settings.json` and checked it out under `.pi/git/`.
A local test server saw the bootstrap and 15 skills with project trust (`--approve`) and neither
with `--no-approve`. No paid model was tested. [Stock Pi](https://github.com/obra/superpowers/blob/522986dabe61efd8bee711a6ffe30df679cf6195/skills/using-superpowers/references/pi-tools.md)
lacks subagent and task-list tools, so work sequentially in this session and track tasks in the plan.

### Antigravity

`agy plugin install` affects all projects. For [workspace scope](https://antigravity.google/docs/plugins/),
ignore `/.agents/plugins/superpowers/` first, then check out the pinned commit there and run
`agy plugin validate .agents/plugins/superpowers`. Start in that worktree.

On Windows, [agy 1.6.2](https://github.com/google-antigravity/antigravity-cli/releases/tag/1.6.2)
validated 15 skills with three warnings about unused instruction and hook files.
The project listed 15 skills. The control and a new worktree without the ignored checkout listed zero.
In `.agents/plugins.json` a workspace-relative path worked while the tested external absolute and
`~/` paths failed with `escapes workspace root`.
This plugin uses skill descriptions on agy without a startup hook. All four `gemini-4-neon-low`
probes loaded `using-superpowers` and `brainstorming`. Verify both in a fresh design session given
[reported activation failures](https://github.com/obra/superpowers/issues/2750).

Neither Pi nor agy was tested on an end-to-end team task.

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
the one `git add -- <paths>` failed. The cause is unconfirmed. On Windows, Codex 0.179.0 ran
`task-done` successfully in an [isolated check](https://github.com/392fyc/Mercury/issues/893#issuecomment-7946793599)
and at least five times during real work. Test its normal `--` form with an approved check before enabling.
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
pi remove -l git:github.com/obra/superpowers@522986dabe61efd8bee711a6ffe30df679cf6195
```

On Windows, Pi 1.11.0 removed the package entry and its local checkout.
For agy (removal untested), remove any entry dedicated to Superpowers from `.agents/plugins.json`,
preserving shared paths. Check for local work before retiring only the ignored plugin checkout
and its own ignore entry. Restart the host and verify the skills are gone.
