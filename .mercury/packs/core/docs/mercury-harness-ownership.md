# Mercury harness file ownership

Installed by Mercury (pack `core`) at `.mercury/packs/core/docs/mercury-harness-ownership.md`; do not edit the
installed copy.

Mercury (`tools/mercury.py`) installs packs into a project. A project therefore has two areas that the tool writes, and
everything else.

## The Mercury area

Mercury owns the following files and sections. The lock records file and section hashes and the settings it manages.

- `.mercury/packs/` (every installed pack file, including these contracts)
- `.mercury/lock.json`
- `.claude/skills/mercury-*/` and `.agents/skills/mercury-*/` (thin skill entries)
- `.claude/agents/mercury-*.md` and `.codex/agents/mercury-*.toml` (the roles, generated from the pack's `roles/`)
- `.codex/rules/mercury-*.rules` (Git safety rules)
- `.github/workflows/mercury-*.yml` (the update and verify workflows that the `deploy` pack renders, when selected)
- the section of `AGENTS.md` between the `MERCURY:BEGIN` and `MERCURY:END` markers
- `.claude/rules/mercury-claude.md` (the Claude Code part, generated from the packs' `claude.md` fragments)
- the settings recorded in the lock for `.claude/settings.json`, `.codex/config.toml` and `.pi/settings.json`,
  and the Mercury block in `.gitignore`. The project owns the rest of each file.

Do not edit managed content by hand. A hand edit or a conflicting value stops the next `apply`.
Missing managed settings are restored.
Before taking an update that first tracks a host settings file, check each local worktree for private
copies and move them aside. CI cannot see local or global excludes. Use git-safe where installed
to avoid overwriting ignored files during a fast-forward.
Change managed content through a Mercury Issue and pull request against the pack source or installer.
Run `python tools/mercury.py apply --target <project> --source-commit <released-commit>` from a Mercury
checkout to deliver the change.

## Claude Code and AGENTS.md

Mercury writes no CLAUDE.md (Mercury #833). With its built-in AGENTS plugin enabled and the default **Project
instructions** setting `claude-md-or-agents-md`, Claude Code v2.1.277 and later reads `AGENTS.md` when it does not
discover a `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the working directory or above it. Settings can
request both instruction types or exclude project instructions. Under that default setting, Claude Code loads
unscoped `.claude/rules/` files at startup and loads path-scoped files when their paths apply. These conditions and settings are documented in the
[Claude Code memory documentation](https://code.claude.com/docs/en/memory). An update removes the managed section
that earlier releases wrote into `CLAUDE.md` and leaves the rest of that file as it is; because that section carried
the `@AGENTS.md` import, an `@AGENTS.md` line takes its place when the remaining file does not import `AGENTS.md`.
The file is never deleted; whether to keep it is the project's decision.

- Under the default setting, a `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the project or above it can
  take precedence over `AGENTS.md`. Have it import `@AGENTS.md`, or set **Project instructions** to
  `claude-md-and-agents-md` in `/config`. `install`, `apply` and the dry run print a note when the project root has
  such a file and none of them imports `AGENTS.md` (`@../AGENTS.md` in `.claude/CLAUDE.md`); they do not change it.
- Claude Code supports direct `AGENTS.md` reading from v2.1.277 when its built-in AGENTS plugin is enabled, but some sessions before v2.1.281 read only
  `CLAUDE.md`; import `AGENTS.md` there or update the session as the official documentation advises.

## Authoring AGENTS.md

Keep the complete, rendered `AGENTS.md` at or below **24,000 UTF-8 bytes**, including line endings, generated
fragments, linked repository entries, and project-owned text. Antigravity truncates individual rules files above
this limit. See [Antigravity's rules size limits](https://antigravity.google/docs/rules/#size-limits-and-token-budgets).

- Keep the rules every session needs at startup: required reading and when to read it, authorization boundaries,
  prohibitions, and routes to the owning contracts. Before adding a rule, look there for an existing rule to update.
  Keep procedures, examples, and host-specific details in the relevant contract or guide, and link to it where it applies.
- Edit the owning source. Changes inside the managed markers start in the pack. Project-specific rules outside
  the markers are edited in their own project. Avoid duplicating rules or including a whole guide in an entry file.
- Downstream instructions and guides link to the contract in the project's installed `.mercury/packs/<pack>/`.
  Record only project-specific decisions locally. Link to an optional pack's rules when that pack is selected.
  Keep concrete model names in host configuration and role definitions. This also applies to model examples in
  user-level and project `AGENTS.md` files.
- Before review, measure the generated file in Mercury and the affected downstream targets using the installer's
  result. From the repository root, `python -c "from pathlib import Path; print(len(Path('AGENTS.md').read_bytes()))"`
  prints the byte count of an already rendered file. When a shortening update still leaves an existing downstream
  file over the limit, report the remaining bytes to its owner and preserve the project-owned text.

## Reporting a problem to Mercury

A project does not change the Mercury area, so a problem in it is fixed in Mercury. The agent that meets the problem
reports it itself; the user is not the messenger. A problem is anything Mercury installed that blocks legitimate work,
lacks an entry the work needs, contradicts another installed rule, or states something that turned out false.

1. Find the repository: `source_repo` in `.mercury/lock.json` (in Mercury itself, its own repository). `source_commit`
   in the same file is the installed release. If the lock file names no repository, ask the user where Mercury's
   Issues are kept.
2. Search its open Issues (`gh issue list -R <source_repo> --search "<keywords>"`). If one covers the problem, add a
   comment with the new evidence instead of opening another.
3. Otherwise open one (`gh issue create -R <source_repo>`) whose title starts with `[downstream-feedback]`, and add the
   label `downstream-feedback` when the account may set it (GitHub drops a label silently when it may not; the
   title prefix is what the report is found by). The Issue states:
   - what was being done and which installed file or command was involved (path under `.mercury/packs/`, or the
     managed section);
   - what happened: the command and its exact output, or the rule's wording, and what the agent did instead;
   - what is needed: the missing entry or the corrected behavior, as an outcome, not as a patch;
   - the installed release (`source_commit`), the host (Claude Code or Codex) and the operating system;
   - whether work is blocked now or a compliant detour exists.
4. Tell the user the link, record it where the project tracks the blocked task, and continue with what does not depend
   on the fix. The fix arrives through the next Mercury update.

The repository may be public: no credentials, tokens or secret-matching text, no machine paths, no private content of
the project (describe its role, for example "a downstream game project", and quote only what the problem needs).
The standing authorization covers opening such an Issue and commenting on one. It does not cover pull requests, labels
on other Issues, closing Issues, or any write to Mercury's branches. A detour that breaks the rule in question is not
a compliant detour: stop that step and say so in the Issue.

In Mercury, the main agent starts harness work from the open Issues that carry the label `downstream-feedback` or
the title prefix `[downstream-feedback]` (and adds the label where it is missing), checks each report
against the code and the evidence before acting on it (a report is a claim, not a finding), and answers on the Issue.

## The project area

The project owns its own roles and skills and declares them in `.mercury/local.json`; Mercury updates never change them.
The tool only generates, checks and retires their host files:

- the project owns and edits `.mercury/local.json`, the role sources `.mercury/local/roles/<role>.md`, and each skill's
  full directory (the `path` the manifest names);
- the tool generates `.claude/agents/<role>.md`, `.codex/agents/<role>.toml` and the thin skill entries
  `.claude/skills/<skill>/SKILL.md` and `.agents/skills/<skill>/SKILL.md` (none where the skill directory itself is the
  entry location), and records them and their sources in the `local` section of `.mercury/lock.json`.

Create, update and retire through `python tools/mercury.py apply` (add an entry and its source; change the source; remove
the entry). Do not edit a generated file: a hand edit stops the next `apply`. Retiring deletes only generated files that
the lock's `local` section recorded, never a source. Taking over an existing project file at a generated path for the
first time needs the explicit `--adopt-local` flag. A Mercury update pull request never changes the manifest, a source
or the set of generated files; it may only carry generated files regenerated from unchanged sources when a Mercury
release renders them differently, and anything else in the area is refused. Names in this area never start with `mercury-`.

## Cleaning up after an update

When an update replaces a workflow, Mercury removes its own files. The project's agent removes the rest in the project's
next pull request: duplicated or outdated instructions, switches and scripts that the project wrote itself. Search the
project for the old names and record what remains and why. The adoption is complete only after that search.

## Everything else

The project owns everything else: its code, domain skills, domain rules, configuration outside the managed entries,
workflows other than `mercury-*.yml`, the part of `AGENTS.md` outside the markers (which Mercury never modifies), its other `.claude/rules/` files, and its
`CLAUDE.md` if it keeps one. `.mercury/config.json` is the
project's own file: it selects the packs, declares linked repositories (`linked_repos`: purpose, how to locate, how to
use, rules), and sets parameters (`params`). Linked repositories are listed in the managed section of `AGENTS.md`;
anything their rules do not allow needs its own authorized scope.

Read-only roles (reviewer, acceptance, design, research) must not write. On Codex this holds by instruction only: a subagent follows the parent session's sandbox and approval settings; on
Claude Code the role carries a `PreToolUse` guard that blocks write commands. A project can name more write-type
scripts for the guard in `params.guard_write_scripts` (blocked outright) and `params.guard_write_actions` (blocked only
for the listed `-Action` values, and whenever the action cannot be read).
