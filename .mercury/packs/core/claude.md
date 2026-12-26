## Claude Code with Mercury

This file adds what applies to Claude Code only. Do not infer Claude Code tool, permission or model capabilities from Codex
rules. `.mercury/packs/core/docs/mercury-harness-ownership.md` explains how Claude Code loads `AGENTS.md` and what the
read-only guard covers.

- Mercury installs the roles `mercury-dev`, `mercury-research`, `mercury-reviewer`, `mercury-acceptance` and
  `mercury-design` in `.claude/agents/`. Each role's model, and its effort where one is set, is in that file's frontmatter,
  generated from the role source.
- The read-only roles have no Edit or Write tool, and a `PreToolUse` guard checks their shell commands. This is not
  operating-system isolation, and a role description grants no extra permission. Hooks in role files run only after the
  workspace trust dialog is accepted; a `-p` session does not count. Before you rely on the guard in a
  worktree, below a parent folder or in the Agent SDK, read “Read-only roles” in that document and check the current
  runtime. A parent session in `bypassPermissions`, `acceptEdits` or `auto` mode overrides a role's `permissionMode`.
