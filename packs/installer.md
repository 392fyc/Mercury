# Installer reference

What `tools/mercury.py` checks, changes and deletes in a project. Read it when a run stops, or before you change the tool. To
install or update a project, see [Mercury packs](README.md#installation). The
[ownership guide](core/docs/mercury-harness-ownership.md) lists every path that Mercury writes. The lock,
`.mercury/lock.json`, records their hashes.

## Why a run stops

The run lists the conflicts and exits 1, or names an error and exits 2. A conflict or error found before the first write
leaves the project unchanged. Once writing has begun, a file system error or a change to a [shared file](#shared-files)
stops the run, and the earlier changes stay. The exit code does not tell the two apart: look at the project, fix the cause
and run the installer again.

- **A managed file or section was edited by hand.** It no longer matches its hash in the lock. This also stops the deletion of
  a file that is no longer shipped. A section whose markers are gone counts as edited.
- **A file is in the way.** A file that the lock does not record is adopted only when it already equals the installation. For a
  project's own role or skill entry, see [`--adopt-local`](roles-and-skills.md#taking-over-existing-files).
- **A host setting has another value** than the wanted one and the one in the previous lock.
- **Git ignores a managed path.** The file would never be committed. `check`, `install` and `apply` treat this as an error. A
  dry run lists the path and exits 1.
- **A path is unsafe.** It leaves the project, passes through a symbolic link or junction, or is a name that Windows reads as
  another one. A link inside a pack is an error too.

Line endings in text files never count as a difference. The executable bit does. On systems with mode bits, `apply` repairs a
wrong one.

A dry run also lists the project's text files that mention a path about to be removed, and its workflows that still refer to
the v1 template. The installer never edits those. The project must.

## The managed section in AGENTS.md

- It stands between a `MERCURY:BEGIN` and a `MERCURY:END` comment line. The installer never changes anything outside it, and
  the project may move it.
- A file without markers gets the section at the top, above its old content. A missing file is created.
- The two marker words must not appear anywhere else in the file. Write them differently in the project's own text.
- `apply` also removes the section that an earlier release wrote to `CLAUDE.md`, see "Claude Code and AGENTS.md" in the ownership
  guide.

## Shared files

People and hosts also edit `AGENTS.md`, `CLAUDE.md`, `.gitignore` and the host settings files. If someone saves one while the
installer runs, the command stops and leaves that file alone. Run it again. After an interrupted first run, a later removal
can leave an empty file behind.

## Host settings

The installer changes only its own entries, which the [plugin reference](superpowers/UPSTREAM.md) describes. Other keys,
comments and the order stay as they are.

- An identical value is adopted. Removal deletes only entries that are unchanged.
- In the Codex TOML it can change only ordinary tables with single-line keys. Convert an inline table that needs an edit to
  ordinary tables, then retry.
- The lock records the managed values and which files the installer created. Without that record it treats nothing as its own.

## What the installer deletes

This list is complete:

1. **Managed files that are no longer shipped**, if unmodified: in `.mercury/packs/`, `.claude/skills/mercury-*/` and
   `.agents/skills/mercury-*/`, and the single files `.claude/agents/mercury-*.md`, `.claude/rules/mercury-*.md`,
   `.codex/agents/mercury-*.toml`, `.codex/rules/mercury-*.rules` and `.github/workflows/mercury-*.yml`. A lock entry anywhere
   else is an error, so a tampered lock cannot delete other project files.
2. **Files of a v1 template installation**, if unmodified and no longer shipped: `.codex/agents/mercury-*.toml`,
   `.codex/rules/mercury-*.rules` and `.codex/project/mercury-*.md` that the v1 lock lists, and that lock itself,
   `.codex/mercury-template.lock`.
3. **Outputs of retired project roles and skills**, if unmodified and recorded in the lock's `local` section:
   `.claude/agents/<name>.md`, `.codex/agents/<name>.toml`, `.claude/skills/<name>/SKILL.md` and
   `.agents/skills/<name>/SKILL.md`.
4. **Host settings files and `.gitignore`**, only if the installer created the file and it is empty without the managed
   entries.

Directories that the first three empty go too, but never `.codex` or a directory that holds the managed files, such as
`.claude/skills` and `.github/workflows`. `AGENTS.md` and `CLAUDE.md` are never deleted.

## Which tool `check` uses

`check` compares a project with the commit in its lock, or with `--source-commit`, and renders the files with that commit's own
`tools/mercury.py`. Otherwise a release that renders files differently would make every installation look modified before it
updates. The commit must be in the history of the source checkout's `HEAD`. Only the
[update merge](deploy.md#when-the-update-is-merged) refuses to go back to an older release.

The older tool runs alone from a temporary folder. `tools/mercury.py` must therefore stay one file that uses only the standard
library.

## Taking over a v1 template installation

A project with `.codex/mercury-template.lock` was installed by the old template synchroniser. `install` and `apply` take over
the files that this lock lists while their content still matches the recorded hash, apart from line endings. Any other content
stops the run, and so does an entry that differs from a new path only in upper and lower case. Fix the spelling first. The v1
lock is deleted last, so an interrupted run can be repeated.
