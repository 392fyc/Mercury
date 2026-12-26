# Mercury packs

A pack is a directory of skills, scripts, guides, roles and rules that Mercury installs into a project. `packs/` holds the
sources. `tools/mercury.py` copies the packs that a project selects into it, and agents read the installed copies under
`.mercury/packs/`. Mercury installs itself the same way, but some of its own rules point to the sources.

Read these pages only when you need them:

- [Installer reference](installer.md): why a run stopped, what the installer deletes, and what to know before you change it.
- [Roles and skills](roles-and-skills.md): write a role, give a project its own roles and skills, leave out a skill, or name
  scripts that read-only roles may not run.
- [Maintainer notes](maintainer-notes.md): sources for the statements about GitHub, Claude Code and Codex.

## Packs

`core` and `superpowers` are part of every installation. The others are optional.

### The core pack

The skills `handoff`, `web-research`, `test-file-delivery` and `image-api`, five roles, the Codex Git safety rules, and two
guards for Claude roles. One guard blocks writes by read-only roles, the other blocks waits without a deadline. Its guides:

- [Task contract](core/docs/mercury-task-contract.md): for every task.
- [Ownership guide](core/docs/mercury-harness-ownership.md): what Mercury owns in a project, and how to report a problem.
- [Authoring AGENTS.md](core/docs/mercury-agents-md.md): before you edit a project's `AGENTS.md` or an `agents.md` in a pack.
- [Scenario gate](core/docs/mercury-scenario-gate.md): when a project sets one up.

### The Superpowers pack

The development [workflow](superpowers/docs/workflow.md) and the project settings that enable the Superpowers plugin. There
is no per-project opt-out. The user of each computer installs and repairs the plugin. Host permissions and all other settings
stay under project or user control. The [plugin reference](superpowers/UPSTREAM.md) has the pinned version, the managed
settings and the helper permissions.

### The plan pack

`html-plan-zh`, a [generated skill](#generated-skills) that writes an implementation plan in Chinese as one HTML page.

### The deploy pack

Two GitHub workflows that bring every released Mercury commit into the project through a pull request. They merge it without
a person when, and only when, all conditions hold. See [Deploy pack](deploy.md) for the parameters (such as `verify_runs_on`),
the GitHub App credentials, the merge conditions and missing updates.

### The git-safe pack

The controlled entry for Git writes, `git-safe.ps1`, with its guard `guard.ps1` and the
[PR procedure](git-safe/docs/pr-procedure.md). See [Git-safe pack](git-safe.md) for the setup and what the scripts refuse.

### The kb pack

Conventions for a project knowledge base, a script that checks them, and templates for Issues and pull requests. See
[Kb pack](kb.md).

### The paseo pack

Dispatch rules, a team message tool and Codex command rules for projects whose agents run side by side in Paseo. It needs a
controlled Git entry such as `git-safe`. See [Paseo pack](paseo.md).

### The Graphify pack

The skill `mercury-graphify`, which follows references between code and Markdown in a graph of the current checkout. See
[Graphify pack](graphify.md).

## Installation

`tools/mercury.py` is the only installer. It needs Python 3.11 or later. `<project>` must be the root of a Git work tree.

```
python tools/mercury.py install --target <project> [--packs core,kb] [--params-json <json>] [--source-commit <sha>] [--dry-run]
python tools/mercury.py check   --target <project> [--source-commit <sha>]   # compare only
python tools/mercury.py apply   --target <project> [--source-commit <sha>]   # write the installation and the lock
```

Exit codes: 0 in sync or applied, 1 differences or conflicts, 2 invalid input. The lock, `.mercury/lock.json`, records what
was installed.

For a first installation:

1. Check out Mercury at the [released commit](#which-commit-is-installed) that you want to install.
2. Prepare the [host settings files](#host-settings-files).
3. Run `install` with `--dry-run`. It writes nothing and prints the plan. It exits 1 when there is a
   [conflict or an ignored path](installer.md#why-a-run-stops).
4. Run the same command without `--dry-run`.

`install` is `apply` for a project that may not have a `.mercury/config.json` yet. If the file is missing, `install` creates
it from `--packs` (default `core`) and `--params-json`. If it exists, options that differ from it are an error. Edit the file
instead.

A new project that selects `deploy` needs that pack's two required parameters from the start. In Bash:

```bash
python tools/mercury.py install --target <project> --packs core,deploy --params-json '{"integration_branch": "main", "required_checks": []}' --dry-run
```

`--source <mercury checkout>` installs from another checkout than the one that holds the tool. For a project with
`.codex/mercury-template.lock`, see
[Taking over a v1 template installation](installer.md#taking-over-a-v1-template-installation).

### Which commit is installed

- **One release for tool and content.** Before you run `install` or `apply`, check out Mercury at the commit that you
  install. A newer tool can install an older commit, but `check` then uses that commit's own tool, which can refuse the
  result and exit 2.
- **Release gate.** `install` and `apply` write only a commit that is reachable from the source's `origin/master`, as of the
  last fetch. `master` is Mercury's single trunk, and every pull request merged there is a release. No flag overrides the
  gate. To preview another commit, use `--dry-run` or `check`. Both mark it `NOT on origin/master`.
- The packs come from the commit, never from the working tree, so local edits cannot leak in. `install` uses
  `--source-commit`, or else the checkout's `HEAD`. `check` and `apply` use `--source-commit`, or else the commit in the
  project's lock, or else `HEAD`.
- Every run prints the commit. The lock records it with `source_repo`, the `owner/name` of the source's `origin`. The remote
  URL itself is never printed or stored.

Mercury installs into itself with `--target .`. The Git index gives the list of files, so stage new files first, and the
working tree gives their content. The release gate does not apply, and `--source-commit` is an error.

### Host settings files

Mercury manages a few keys in `.claude/settings.json`, `.codex/config.toml` and `.pi/settings.json`, and a block in the root
`.gitignore` that ignores `/.superpowers/` and `/.pi/git/` and keeps the three files trackable. The project owns the rest.
Before the first installation:

- Look for ignored private copies of the three files in the project and its linked worktrees. `install`, even with
  `--dry-run`, and `apply` stop on them. Save local-only settings outside these files, then retry.
- In a sparse checkout, include the tracked settings files and the root `.gitignore`.
- Make sure that no ignore rule covers a managed path. An excluded parent directory or a nested ignore rule can still hide a
  new settings file. Files that are already tracked are not affected.
- Work in the main checkout if Git reports its separate metadata directory instead of the worktree path.

### Models

In Mercury, set concrete models and reasoning effort only in the role frontmatter under `packs/core/roles/` and in the
project's `.codex/agents/main.toml` and `.codex/config.toml`. See the
[orchestration decision](../docs/03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md).

## Project configuration

The project owns `.mercury/config.json`:

```json
{"schema_version": 1, "packs": ["core", "plan"],
 "linked_repos": [{"name": "Notes_KB", "purpose": "...", "locate": "...", "use": "...", "rules": "..."}],
 "params": {"integration_branch": "main", "guard_write_scripts": ["deploy.sh"]}}
```

Required packs install even if the list omits them. Every value is checked on every run. The installer refuses a wrong one
and says why, so one bad value stops all runs.

| Key in `params` | Meaning |
|---|---|
| `integration_branch` | The branch that task branches start from and merge into. Used by [git-safe](git-safe.md#parameters), required by [deploy](deploy.md#parameters) |
| `required_checks`, `update_schedule`, `verify_runs_on` | The update workflows of [deploy](deploy.md#parameters) |
| `review_exempt_paths`, `retained_task_dirs` | Reviews and the worktree audit of [git-safe](git-safe.md#parameters) |
| `guard_write_scripts`, `guard_write_actions` | [Project scripts that read-only roles may not run](roles-and-skills.md#scripts-that-read-only-roles-may-not-run) |
| `skip_skills` | [Pack skills whose entries are not installed](roles-and-skills.md#leaving-out-a-skill) |

`linked_repos` names other repositories the project works with. The managed section of `AGENTS.md` lists them. Each entry has
exactly these fields, one line of at most 400 characters each, without a machine path:

- `name`: plain and unique.
- `purpose`: what the repository is responsible for.
- `locate`: how to find it, as a config key or a description.
- `use`: how to use it quickly, for example skills, scripts and commands.
- `rules`: what work in it must follow, for example read and write rights.

## Updating a project

- With the [deploy pack](deploy.md), updates arrive as pull requests.
- By hand, check out Mercury at the released commit and run
  `python tools/mercury.py apply --target <project> --source-commit <released-commit>`. Without `--source-commit`, `apply`
  uses the recorded commit and brings nothing newer.
- To add or remove a pack or change a parameter, edit `.mercury/config.json` and run `apply` in an ordinary project pull
  request. A new pack needs a released commit that includes it. Removing a pack deletes its installed files and entries.

Then follow "Cleaning up after an update" in the [ownership guide](core/docs/mercury-harness-ownership.md).

## Changing a pack

1. Edit the file under `packs/<pack>/`. For a generated skill, edit the input under `packs/<pack>/build/`.
2. Run `python tools/mercury.py apply --target .` before any check that uses the installed copies.

Never edit `.mercury/packs/` or the generated entries by hand. The next `apply` stops on the conflict.

```
packs/<pack>/
  pack.json                   declares the pack
  skills/<skill>/SKILL.md     full skill content
  roles/<role>.md             role source, generated for both hosts
  rules/mercury-<name>.rules  Codex rules, installed to .codex/rules/
  agents.md  claude.md        parts of the AGENTS.md section and of .claude/rules/mercury-claude.md (core must have both)
  scripts/ docs/ ...          plain files, laid out as they should look when installed
  build/                      generator inputs, never installed
```

- Everything that Git tracks in `packs/<pack>/` outside `build/` is installed, and nothing else. Documentation for this
  repository therefore sits beside the pack, in `packs/<pack>.md`.
- Pack files refer to each other with paths relative to the pack. `packs/kb/scripts/kb_check.py` installs as
  `.mercury/packs/kb/scripts/kb_check.py`.
- A file is installed as executable if its mode in the Git index is 100755. On Windows, set that with
  `git update-index --chmod=+x` for both the pack source and the installed copy.
- `mercury.json` lists every pack. With `"enabled": false` no project can install it. With `"required": true` every project
  gets it.

`pack.json` declares the skills:

```json
{"schema_version": 1, "name": "plan", "skills": {
  "html-plan-zh": {"hosts": ["codex", "claude"], "claude_entry": "claude-entry.md"}}}
```

- `hosts`: `codex` gets an entry in `.agents/skills/`, `claude` one in `.claude/skills/`.
- `claude_entry` (optional): a file in the skill directory that Claude reads instead of `SKILL.md`.
- `rendered` (optional): workflow files filled in from `params`, see
  [Changing the deploy pack](deploy.md#changing-the-deploy-pack).
- `settings` (optional, supplied by Superpowers): managed keys in the host settings files. Only the keys, value shapes and
  ignore lines in `tools/mercury.py` are allowed. Add a new key at the end of its file's list. Placed earlier, it can make the
  update of an open pull request differ from one fresh edit, and the update check refuses that.

### Generated skills

`packs/plan/build/generate.py` writes `packs/plan/skills/html-plan-zh/` from the pinned submodule under `sources/`. With
`--check` it only compares. Only `claude-entry.md` is written by hand. See
[provenance and updates](plan/build/UPSTREAM.md).

## External integrations

An external integration is a thin translation layer. It converts an interface and holds no business logic.

- Its code stays at or below 200 lines, in any language. That covers the generators in `packs/<pack>/build/`, code in its patches
  and overlays, and the runtime wrappers a pack ships. Translated text, replacement tables and documents are not code.
  Mercury's internal `scripts/` and `tools/` are exempt. `tests/tools/test_upstream_adapters.py` counts only the `.py` files
  in `build/`, so count other code by hand.
- Choose a mount mode ([rule E1](../docs/01-rules/principles.md)):
  1. **Git submodule (default)**: pinned under `sources/`. Mercury's changes live only in the pack's `build/` (patches,
     `overlay/`, `generate.py`), and CI compares the generator output with `--check`.
  2. **`uvx git+SHA`, runtime only**: called as `uvx --from git+<repo>@<SHA>`.
  3. **npm MCP server, runtime only**: mounted by exact npm version, never `@latest`.
  4. **Host-native plugin**: pin the marketplace and the plugin source to a verified commit. Only an adopted plugin may
     supply its documented startup hook.
- Modes 2 to 4 need a permissive license, provenance (an entry in `.mercury/state/upstream-manifest.json` and a
  `packs/<pack>/UPSTREAM.md` or `packs/<pack>/build/UPSTREAM.md`) and drift monitoring (`scripts/upstream-drift-check.sh`).

## Sources

`sources/<name>/` holds one pinned external GitHub project as a shallow Git submodule. `mercury.json` records its commit,
license and rationale.

```
python tools/mercury.py source add <name> <https://github.com/owner/repo> --rationale "<why>" [--ref <ref>]
python tools/mercury.py source update <name> [--to <ref>]
```

- Both commands resolve the ref (default `HEAD`) to a full commit and check the license at that commit. Only MIT, Apache-2.0,
  BSD-2-Clause, BSD-3-Clause, ISC, 0BSD and Unlicense are accepted.
- Neither command writes the Git index. Stage the printed paths with `git-safe.ps1 add`.
- `source update` needs a checkout at the recorded commit without local changes, untracked files included, and refuses a
  commit that does not descend from the recorded one. It then runs `build/generate.py --check` of every pack that uses the
  source. On a mismatch it exits 1. Update the commit pinned in the generator and regenerate by hand.
- If `source add` fails halfway, it reports `sources/<name>` and its Git directory for you to inspect and remove. To abandon
  an add, also run `git config --unset submodule.sources/<name>.url` and
  `git config --unset submodule.sources/<name>.active`, and remove the `.gitmodules` entry and the `mercury.json` record if
  they were written.
