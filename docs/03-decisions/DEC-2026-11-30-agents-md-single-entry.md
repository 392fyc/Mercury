# DEC-2026-11-30: AGENTS.md is the one entry file; Mercury writes no CLAUDE.md

Decided by the user on 2026-11-30 (#833, after phase 4).

## Decision

Use the [architecture guide](../02-guides/architecture.md) to locate the editable source for each entry.

1. **One entry file.** `AGENTS.md` holds the shared rules for Claude Code and Codex. Mercury deletes its own
   `CLAUDE.md` and the installer no longer writes a managed section into any project's `CLAUDE.md`.
2. **The Claude Code part is a rules file.** The packs' `claude.md` fragments are generated into
   `.claude/rules/mercury-claude.md`, a managed file recorded in the lock. With project instructions enabled and not
   set to `managed-only`, Claude Code loads unscoped `.claude/rules/` files at startup and loads path-scoped files
   when their paths apply ([memory documentation](https://code.claude.com/docs/en/memory)).
   Codex's documented instruction discovery does not specify `.claude/rules/`; this decision makes no claim about
   Codex behavior there. Mercury's own Claude-only notes are in the project-owned `.claude/rules/project.md`.
3. **Downstream migration keeps the project's bytes.** An update removes only the managed section an earlier release
   wrote into `CLAUDE.md`. That section carried the `@AGENTS.md` import. Under the default **Project instructions**
   setting, `claude-md-or-agents-md`, a discovered `CLAUDE.md` may be selected instead of `AGENTS.md`; project settings
   can instead request both. An `@AGENTS.md` line takes the section's place when the remaining file does not import
   `AGENTS.md`. The file is never deleted; keeping it is the project's decision.
4. **When to use subagents** follows `AGENTS.md` (bounded delegation for a specific need). The narrower condition the
   old `CLAUDE.md` added (only when the user asked or a plan requires it) was dropped with the file.

## Why

With the built-in AGENTS plugin enabled and **Project instructions** set to `claude-md-or-agents-md`, Claude Code
v2.1.277 and later reads `AGENTS.md` only when it does not discover a `CLAUDE.md`, `.claude/CLAUDE.md` or
`CLAUDE.local.md` in the working directory or above it;
settings can request both instruction types or exclude project instructions. The documentation also notes that some
sessions before v2.1.281 read `CLAUDE.md` only. These conditions and settings are in
[Claude Code memory documentation](https://code.claude.com/docs/en/memory). One file for both hosts removes the
duplicated rules phase 4 trimmed and the import that tied them together.

## Limits

- Under the default **Project instructions** setting, with the built-in AGENTS plugin enabled, a `CLAUDE.md`,
  `.claude/CLAUDE.md` or `CLAUDE.local.md` in the
  project or a directory above it can take precedence over `AGENTS.md`; use an `@AGENTS.md` import or set the project
  instructions to `claude-md-and-agents-md` to request both. A `managed-only` setting excludes project instructions.
- Claude Code supports direct `AGENTS.md` reading from v2.1.277 when its built-in AGENTS plugin is enabled, but some sessions before v2.1.281 read only
  `CLAUDE.md`; use an import there or update the session as the official documentation advises.
- `AGENTS.md` read this way does not fire the `InstructionsLoaded` hook; Mercury uses none.

Both risks are written for downstream projects in the ownership guide (`packs/core/docs/mercury-harness-ownership.md`,
"Claude Code and AGENTS.md").
