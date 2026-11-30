@AGENTS.md

## Claude Code with Mercury

The AGENTS.md above holds the shared project rules, including the Mercury-managed section. What it says about Codex tools and Codex configuration applies to Codex only; do not infer Claude Code tool, permission or model capabilities from them.

- Mercury installs the roles `mercury-dev`, `mercury-research`, `mercury-reviewer`, `mercury-acceptance` and `mercury-design` in `.claude/agents/`. Each role's model, and its effort where one is set, is in that file's frontmatter, generated from the role source; this text does not repeat the values.
- Read-only roles disable Edit, Write and NotebookEdit through the native `disallowedTools` and run the write guard described in AGENTS.md. Neither is operating-system isolation; Bash remains subject to the current host permissions. Role descriptions are behavioral guidance and grant no extra permissions.
- Project agent frontmatter hooks run only once the workspace trust dialog has been accepted for the folder (in a Git repository, its root; in a worktree, the main checkout's root); without that the guard is inactive. A `-p` or SDK session never shows the dialog and does not count as accepting it, so under `-p` the guard runs only where the folder was trusted earlier (for example in an interactive session). Trusting a parent folder is not enough. Accept the trust dialog for the folder before relying on the guard.
- When the parent session runs in bypassPermissions, acceptEdits or auto mode, a subagent's `permissionMode` is ignored, so `disallowedTools` plus the guard are what enforce read-only. A user-level `PreToolUse` hook that keys on the agent type in the hook payload can back the guard up where project hooks do not run.
