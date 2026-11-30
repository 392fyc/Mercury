# DEC-2026-11-30: AGENTS.md is the one entry file; Mercury writes no CLAUDE.md

Decided by the user on 2026-11-30 (#833, after phase 4).

## Decision

1. **One entry file.** `AGENTS.md` holds the shared rules for Claude Code and Codex. Mercury deletes its own
   `CLAUDE.md` and the installer no longer writes a managed section into any project's `CLAUDE.md`.
2. **The Claude Code part is a rules file.** The packs' `claude.md` fragments are generated into
   `.claude/rules/mercury-claude.md`, a managed file recorded in the lock. Claude Code loads `.claude/rules/` at
   startup beside `AGENTS.md`; Codex does not read it. Mercury's own Claude-only notes are in the project-owned
   `.claude/rules/project.md`.
3. **Downstream migration keeps the project's bytes.** An update removes only the managed section an earlier release
   wrote into `CLAUDE.md`. That section carried the `@AGENTS.md` import, and while a `CLAUDE.md` exists Claude Code
   reads it instead of `AGENTS.md`, so an `@AGENTS.md` line takes the section's place when the rest of the file does
   not import `AGENTS.md`. The file is never deleted; keeping it is the project's decision.
4. **When to use subagents** follows `AGENTS.md` (bounded delegation for a specific need). The narrower condition the
   old `CLAUDE.md` added (only when the user asked or a plan requires it) was dropped with the file.

## Why

Claude Code v2.1.277 and later reads `AGENTS.md` when there is no `CLAUDE.md`, `.claude/CLAUDE.md` or
`CLAUDE.local.md` in the working directory or above it, and loads `.claude/rules/` files and the user's
`~/.claude/CLAUDE.md` beside it ([Claude Code memory documentation](https://code.claude.com/docs/en/memory)). One
file for both hosts removes the duplicated rules phase 4 trimmed and the import that tied them together.

## Limits

- A `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` in the project or a directory above it makes Claude Code
  skip `AGENTS.md`; the fix is an `@AGENTS.md` import in it, or **Project instructions** set to
  `claude-md-and-agents-md`.
- Claude Code older than v2.1.277 does not read `AGENTS.md`.
- `AGENTS.md` read this way does not fire the `InstructionsLoaded` hook; Mercury uses none.

Both risks are written for downstream projects in the ownership guide (`packs/core/docs/mercury-harness-ownership.md`,
"Claude Code and AGENTS.md").
