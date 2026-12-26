# Mercury harness file ownership

Installed by Mercury (pack `core`) at `.mercury/packs/core/docs/mercury-harness-ownership.md`; do not edit the
installed copy.

Mercury's installer (`tools/mercury.py`) writes the Mercury area and the generated files of the project area. The project
owns everything else. The first three sections say who owns which file. Read the others when they apply: read-only roles,
reporting a problem, cleaning up after an update, and how `AGENTS.md` is read and written.

## The Mercury area

Do not edit these by hand. A hand edit or a conflicting value stops the next `apply`.

- `.mercury/packs/` (the installed pack files, including these contracts)
- `.mercury/lock.json` (file and section hashes and the managed settings)
- `.claude/skills/mercury-*/` and `.agents/skills/mercury-*/` (thin skill entries)
- `.claude/agents/mercury-*.md` and `.codex/agents/mercury-*.toml` (roles, generated from the pack's `roles/`)
- `.codex/rules/mercury-*.rules` (Codex command rules)
- `.claude/rules/mercury-claude.md` (generated from the packs' `claude.md` fragments)
- `.github/workflows/mercury-*.yml` (update and verify workflows, when the `deploy` pack is selected)
- the section of `AGENTS.md` between the `MERCURY:BEGIN` and `MERCURY:END` markers
- the settings the lock lists for `.claude/settings.json`, `.codex/config.toml` and `.pi/settings.json`, and the Mercury
  block in `.gitignore`. The project owns the rest of each file. `apply` restores a missing managed setting.

To change managed content, change the pack source or the installer through a Mercury Issue and pull request. Deliver it
from a Mercury checkout with `python tools/mercury.py apply --target <project> --source-commit <released-commit>`.

Before taking an update that first tracks a host settings file, check each local worktree for private copies and move
them aside, because CI cannot see local or global excludes. Use git-safe where installed so that a fast-forward does not
overwrite ignored files.

## The project area

The project owns its own roles and skills. Mercury updates never change them. The tool only generates, checks and
retires their host files.

| The project edits | The tool generates |
|---|---|
| `.mercury/local.json`, which declares the roles and skills | the `local` section of `.mercury/lock.json` |
| `.mercury/local/roles/<role>.md` | `.claude/agents/<role>.md` and `.codex/agents/<role>.toml` |
| each skill's directory (its `path` in the manifest) | `.claude/skills/<skill>/SKILL.md` and `.agents/skills/<skill>/SKILL.md`, except where the skill directory is itself the entry |

- Create, update and retire through `python tools/mercury.py apply`: add an entry and its source, change the source, or
  remove the entry. Retiring deletes only generated files that the `local` section recorded, never a source.
- Do not edit a generated file: a hand edit stops the next `apply`.
- Taking over an existing project file at a generated path for the first time needs `--adopt-local`.
- Names in this area never start with `mercury-`.
- A Mercury update pull request never changes the manifest, a source or the set of generated files. It may only carry
  files regenerated from unchanged sources because a release renders them differently. Any other change here is refused.

## Everything else

The project owns its code, domain skills and rules, configuration outside the managed entries, workflows other than
`mercury-*.yml`, its other `.claude/rules/` files, its `CLAUDE.md` if it keeps one, and the part of `AGENTS.md` outside
the markers, which Mercury never modifies.

It also owns `.mercury/config.json`, which selects the packs, sets parameters (`params`) and declares linked repositories
(`linked_repos`: purpose, how to locate, how to use, rules). The managed section of `AGENTS.md` lists them. Anything their
rules do not allow needs its own authorized scope.

## Read-only roles

`mercury-reviewer`, `mercury-acceptance`, `mercury-design` and `mercury-research` must not write. A role description
grants no extra permission.

**On Codex** this holds by instruction only. A subagent follows the parent session's sandbox and approval settings.

**On Claude Code** the role file removes the Edit, Write and NotebookEdit tools (`disallowedTools`). A subagent without
them can still change files through a shell, so a `PreToolUse` hook, the read-only guard, checks each Bash and PowerShell
command before it runs. It blocks commands that write to files, Git or GitHub and scripts known to write. When the guard
cannot run or fails, the command is blocked too.

These controls are not operating-system isolation:

- The guard reads the text of a command. It catches a write written plainly. It misses, for example, writes inside
  `python -c` or `node -e`, downloads to a file, package installs, commands hidden in `eval`, and a command or script path
  that the text keeps in a variable. The header of `.mercury/packs/core/hooks/readonly_guard.py` has more.
- Hooks in a project's role files run only after the workspace trust dialog is accepted for the folder containing the role
  file. A `-p` session does not count as acceptance. **Unverified:** the exact trust root for a worktree, how parent
  folders count for role files, and the Agent SDK. Check the current runtime before relying on the guard there.
- Before Claude Code 2.1.295 the guard does not stop a command when it times out or its shell cannot start.
- A parent session in `bypassPermissions`, `acceptEdits` or `auto` mode overrides the role's `permissionMode`.
- A separate user-level `PreToolUse` guard helps only when it is loaded and its behavior has been verified.

Sources: Claude Code on [subagents and permission modes](https://code.claude.com/docs/en/sub-agents) and
[hooks](https://code.claude.com/docs/en/hooks).

A project can name more scripts for the guard in `.mercury/config.json`. `params.guard_write_scripts` blocks a script
outright. `params.guard_write_actions` blocks it only for the listed `-Action` values and whenever the action cannot be
read.

## Reporting a problem to Mercury

A problem in the Mercury area is fixed in Mercury, not in the project. The agent that meets it reports it itself; the user
is not the messenger. A problem is anything Mercury installed that blocks legitimate work, lacks an entry the work needs,
contradicts another installed rule, or states something that turned out false.

1. Find the repository: `source_repo` in `.mercury/lock.json` (in Mercury itself, its own repository). If the lock names
   none, ask the user where Mercury's Issues are kept.
2. Search its open Issues with `gh issue list -R <source_repo> --search "<keywords>"`. If one covers the problem, comment
   on it with the new evidence.
3. Otherwise open one with `gh issue create -R <source_repo>`. Start its title with `[downstream-feedback]`, by which
   reports are found. Add the label `downstream-feedback` when the account may set it; GitHub silently drops it when it
   may not. State:
   - what was being done, and the installed file or command involved (path under `.mercury/packs/`, or the managed
     section);
   - the command and its exact output, or the rule's wording, and what the agent did instead;
   - the missing entry or corrected behavior that is needed, as an outcome, not as a patch;
   - the installed release (`source_commit` in the lock), the host (Claude Code or Codex) and the operating system;
   - whether work is blocked now or a compliant detour exists.
4. Give the user the link, record it where the project tracks the blocked task, and continue with what does not depend on
   the fix. The fix arrives with the next Mercury update.

A detour that breaks the rule in question is not compliant: stop that step and say so in the Issue.

The repository may be public. Leave out credentials, tokens, secret-matching text, machine paths and private project
content. Describe the project by its role (“a downstream game project”) and quote only what the problem needs.

You have standing authorization to open such an Issue and to comment on one. It does not cover pull requests, labels on
other Issues, closing Issues or any write to Mercury's branches.

In Mercury, the main agent starts harness work from the open Issues with that label or title prefix and adds a missing
label. A report is a claim: check it against the code and the evidence before acting on it, and answer on the Issue.

## Cleaning up after an update

When an update replaces a workflow, Mercury removes its own files. In the project's next pull request, the project's agent
removes the duplicated or outdated instructions, switches and scripts that the project wrote itself. Search the project
for the old names and record what remains and why. The adoption is complete only after that search.

## Claude Code and AGENTS.md

Claude Code v2.1.277 and later reads `AGENTS.md` by itself when all of this holds:

- its built-in AGENTS plugin is enabled;
- the **Project instructions** setting has its default, `claude-md-or-agents-md`;
- it finds no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working directory or above it.

Under that default it also loads unscoped `.claude/rules/` files at startup and path-scoped ones when their paths apply.
Other settings request both instruction types or exclude project instructions. The
[Claude Code memory documentation](https://code.claude.com/docs/en/memory) describes them and the disabled plugin.

If Claude Code misses the rules in `AGENTS.md`, check two causes:

- **One of those three files exists** in the project or above it and can take precedence. Have it import `@AGENTS.md`
  (`@../AGENTS.md` in `.claude/CLAUDE.md`), or set **Project instructions** to `claude-md-and-agents-md` in `/config`.
- **The version is older than v2.1.281.** Some of those sessions read only `CLAUDE.md`. Import `AGENTS.md` there or update
  the session, as the documentation advises.

Mercury never creates or deletes a `CLAUDE.md`; whether to keep one is the project's decision. Mercury changes one in a
single case (Mercury #833): an update removes the managed section that an earlier release wrote there and, if the rest of
the file does not import `AGENTS.md`, puts an `@AGENTS.md` line in its place. When the project root has one of the three
files and none of them has the import, `install`, `apply` and the dry run print a note and leave the files as they are.

## Authoring AGENTS.md

Keep the complete rendered `AGENTS.md` at or below **24,000 UTF-8 bytes**. Before editing it or a pack fragment, read
[mercury-agents-md.md](mercury-agents-md.md).
