# DEC-2026-12-23 · Superpowers is configured with Mercury

The [approved plan](https://github.com/392fyc/Mercury/issues/893#issuecomment-7984431793)
keeps Superpowers settings consistent across projects and worktrees. As the user clarified in
[#893](https://github.com/392fyc/Mercury/issues/893), Mercury configures projects and leaves plugin
installation and repair to the user of each computer.

There is no per-project opt-out. The installer manages the marketplace pins and plugin switches
for Claude Code and Codex, the Claude installation and telemetry variables, the Pi package declaration
and one ignore block. The lock identifies those entries. The project owns all other settings.
Antigravity needs installation per computer. Claude Code's terminal interface needs it per project.

Every seat and subagent checks and follows the applicable skills. Mercury adds team assignments,
controlled Git and independent review. The approved [task plan](../superpowers/plans/README.md) assigns
the work. Only the integrator writes Git. Independent review covers the full range before push.

Claude helper permissions require separate consent from the computer's user and affect all their projects.
Allowing `task-done` lets it run arbitrary commands that an outer command check may miss. Use it only
for an authorized check. Keep the existing role, sandbox and permission limits.

Installed files alone do not establish that a session loaded the skills. Verify that in the host.
The installation checks do not establish end-to-end team delivery on every host or safe worktree
retirement with local plugin files.
