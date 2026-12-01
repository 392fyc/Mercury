## Claude Code with Mercury

With its built-in AGENTS plugin enabled and the default **Project instructions** setting `claude-md-or-agents-md`, Claude Code v2.1.277 and later reads the project's `AGENTS.md` when no `CLAUDE.md`, `.claude/CLAUDE.md` or `CLAUDE.local.md` takes precedence. Settings can request both instruction types or exclude project instructions. Claude Code's [memory documentation](https://code.claude.com/docs/en/memory) describes these options and the disabled-plugin case. This file adds what applies to Claude Code only; do not infer Claude Code tool, permission or model capabilities from Codex rules.

- Mercury installs the roles `mercury-dev`, `mercury-research`, `mercury-reviewer`, `mercury-acceptance` and `mercury-design` in `.claude/agents/`. Each role's model, and its effort where one is set, is in that file's frontmatter, generated from the role source; this text does not repeat the values.
- Read-only roles declare `disallowedTools` and use the `PreToolUse` write guard described in AGENTS.md
  ([subagent configuration](https://code.claude.com/docs/en/sub-agents), [hooks](https://code.claude.com/docs/en/hooks)).
  Claude's documentation warns that a subagent without Edit and Write can still change files through Bash; these host
  controls are not operating-system isolation, and role descriptions grant no extra permissions.
- Claude documents that project subagent frontmatter hooks run only after the workspace trust dialog is accepted for
  the folder containing the agent file, and a `-p` session does not count as acceptance. The exact trust root for a
  worktree, parent-folder behavior for subagent frontmatter, and SDK behavior are **unverified** here; check the
  current runtime before relying on the guard in those cases.
- Claude documents that a parent's `bypassPermissions`, `acceptEdits` or `auto` mode overrides a subagent's
  `permissionMode` ([subagent permission modes](https://code.claude.com/docs/en/sub-agents)). A separate user-level
  `PreToolUse` guard is defense in depth only when that hook is loaded and its behavior has been verified.
