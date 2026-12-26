# Roles and skills

A *role* is an agent definition that a host can start as a subagent, such as `mercury-reviewer`. A *skill entry* is the small
file that a host discovers and that points to the full skill. The installer generates both for Claude Code and Codex.

## The project area

A project keeps its own roles and skills next to Mercury's. It owns `.mercury/local.json` and the sources. The installer only
generates, checks and retires the outputs, and it refuses a malformed manifest or source and says why.

```json
{"schema_version": 1,
 "roles":  {"data-analyst": ".mercury/local/roles/data-analyst.md"},
 "skills": {"report-style": {"path": ".agents/skills/report-style", "hosts": ["claude", "codex"]}}}
```

- **Names** never start with `mercury-`, which is Mercury's prefix.
- **A role** has its source at `.mercury/local/roles/<role>.md`, in the [role source format](#role-sources). It becomes
  `.claude/agents/<role>.md`, `.codex/agents/<role>.toml` or both, depending on the host sections it declares.
- **A skill** stays complete in its `path`, with the key as the `name` in its `SKILL.md`. Each host in `hosts` gets an
  [entry](#skill-entries) at `.claude/skills/<skill>/SKILL.md` or `.agents/skills/<skill>/SKILL.md`, unless the full skill
  already lives there.
- **Paths in a project skill** are relative to the repository root unless the skill says otherwise. Markdown links stay relative
  to their own file.
- **Sources** come from the project's working tree, not from the Mercury commit. They must be regular files inside the project,
  not links, and outside the paths Mercury manages.

Every change takes effect through `apply`:

- Create: add the manifest entry and the source.
- Update: change the source.
- Retire: remove the entry. This deletes only outputs that the lock's `local` section records, never a source.

An output edited by hand stops the run, for an update as for a retirement. An update pull request never changes the manifest,
the sources or the set of outputs. It may carry outputs that a release renders differently from unchanged sources.

## Taking over existing files

If an output path already holds a different file that the lock does not record, for example a hand-written
`.codex/agents/<role>.toml`, the run stops. `--adopt-local`, with `install` or `apply`, replaces that file with the generated
one. The flag never takes over a link, a directory, a path Mercury manages or a recorded output that was edited by hand.

## Scripts that read-only roles may not run

The read-only guard has a built-in list of scripts that write. A project adds its own under `params` in `.mercury/config.json`:

```json
{"guard_write_scripts": ["deploy.sh"], "guard_write_actions": {"worktree.ps1": ["Create", "Remove"]}}
```

- `guard_write_scripts` are always blocked. Give `.sh`, `.ps1` or `.py` file names without directories.
- `guard_write_actions` is for a script that has reading and writing actions. A call is blocked when its `-Action` is on the
  list.

The guard blocks every call of such a script that it cannot read with certainty. Tell a read-only role to call it like this:

- Write `<script> -Action <Name> -Param plain-value`, directly or through `pwsh` or `powershell -File`.
- Name the action exactly once, even when the default action only reads (for example `-Action List`).
- Use plain ASCII values without `#`, the backtick, `@`, `$`, parentheses, braces, `;`, `|` or `&`. Do not use `--`, `--%` or a
  quoted word that starts with a dash.
- Leave out redirects such as `2>&1`, `2>$null` and `> $null`, although they are allowed after other commands.

The guard reads the settings when it runs. A malformed action list blocks every call of that script, and a list of names under
`guard_write_actions` blocks those scripts outright. The guard ignores any other malformed value, but the installer refuses it.

## Leaving out a skill

If the project's own skill does the same job, list the Mercury skill in `params.skip_skills`, for example `["handoff"]`. Its
entries are then not installed, now or by later updates. The source still installs under `.mercury/packs/`. Remove the name to
install the entries again. If a later release renames or removes a skipped skill, every check, apply and update pull request
stops until the project removes the name.

If a host also has a personal `web-research` skill, check both entries in a fresh session, and back up the personal copy before
you retire it. If projects without this pack still use that name, keep it as a forwarding entry: it uses the project's
installed method when there is one, and a standalone fallback otherwise. The installer only owns entries inside the target
project.

## Role sources

A role source is `packs/<pack>/roles/<role>.md`, or `.mercury/local/roles/<role>.md` in a project.
[`reviewer.md`](core/roles/reviewer.md) is an example. Both hosts share the body, which is in English. The frontmatter has a
one-line `description` and a section for each host:

- `claude`: `model` (required), `tools`, `disallowedTools`, `permissionMode`, `skills` and `readonly_guard`. `skills` preloads
  Claude skills from one double-quoted list, such as
  `skills: "superpowers:test-driven-development, superpowers:verification-before-completion"`.
- `codex`: `model`, `model_reasoning_effort`, `web_search` and `sandbox_mode`, all optional. Leave `sandbox_mode` out of pack
  roles. A subagent follows the parent's current sandbox and approval settings, and an agent file cannot override them
  ([evidence](maintainer-notes.md#codex-subagents-and-the-sandbox)).

An optional `attribution` next to `description` credits the source. It is copied word for word as a comment to the top of both
outputs. Write a block (`attribution: |` with lines indented by two spaces) or a double-quoted string.

## Generated role files

A pack role becomes `.claude/agents/mercury-<role>.md` and `.codex/agents/mercury-<role>.toml`. Every generated Claude role, also
one from the project area, declares hooks that check a shell command before it runs:

- **Wait guard**, in every role. It blocks a wait loop or a follow command without a deadline, see "Waiting on long-running work"
  in the [task contract](core/docs/mercury-task-contract.md). If it finds no Python 3.8 or later or cannot run, it allows the
  command.
- **Read-only guard**, with `readonly_guard: true`. It blocks commands that write. If it cannot run or fails, the command is
  blocked. In Bash it allows output to `/dev/stdout` and `/dev/stderr`, also with `tee`. If the host sends these to a log file,
  opening them again can empty that log, so write `>&2` instead.

These hooks run only after the workspace trust dialog is accepted. The [maintainer notes](maintainer-notes.md#claude-code-hooks)
have their limits by version.

## Skill entries

A pack skill gets an entry `mercury-<skill>/SKILL.md` in `.claude/skills/` and `.agents/skills/`, as its `hosts` say. The entry
carries the full skill's description and its other frontmatter fields, such as `allowed-tools`. It tells the agent to read and
follow the full `SKILL.md` or the Claude entry, and from which directory relative paths count. Claude Code fills in the arguments
placeholder only in the entry, so the entry passes the arguments on.
