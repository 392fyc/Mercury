# DEC-2026-12-23 · Superpowers is configured with Mercury

On 2026-12-23 the user decided that Superpowers is Mercury's standard workflow and that every
connected project gets it configured automatically. The user said “已经在利用Mercury的项目，或新引入Mercury的项目，都应该自动配置superpowers的全部原生能力”
([decision](https://github.com/392fyc/Mercury/issues/893#issuecomment-7976163502),
[approved plan](https://github.com/392fyc/Mercury/issues/893#issuecomment-7984431793)).
Mercury configures projects and does not install or repair the plugin. The user clarified
“插件没装上或坏了自己负责，Mercury不是installer” ([source](https://github.com/392fyc/Mercury/issues/893#issuecomment-7995928387)).

The installer writes each host's own plugin switches, so the host loads the plugin its native way. Copying the
plugin into every project would leave many copies and lose part of that. Setup by hand would not be automatic.
The finished [design](https://github.com/392fyc/Mercury/blob/79586d96a210d69845b6691c5ae2bcb57d14af63/docs/superpowers/specs/2026-12-23-superpowers-auto-design.md)
and [implementation plan](https://github.com/392fyc/Mercury/blob/79586d96a210d69845b6691c5ae2bcb57d14af63/docs/superpowers/plans/2026-12-23-superpowers-auto.md)
hold the comparison and the host tests of 2026-12-23.

There is no per-project opt-out. The installer manages the marketplace pins and plugin switches
for Claude Code and Codex, the Claude installation and telemetry variables, the Pi package declaration
and one ignore block. The lock identifies those entries. The project owns all other settings.
Antigravity needs installation per computer. Claude Code's terminal interface needs it per project.

Every seat and subagent checks and follows the applicable skills. On Claude Code the read-only roles have no
skill tool and follow their role file. Mercury adds team assignments,
controlled Git and independent review. The approved [task plan](../superpowers/plans/README.md) assigns
the work. Only the integrator writes Git. Independent review covers the full range before push.

Claude helper permissions require separate consent from the computer's user and affect all their projects.
Allowing `task-done` lets it run arbitrary commands that an outer command check may miss. Use it only
for an authorized check. Keep the existing role, sandbox and permission limits.

Installed files alone do not establish that a session loaded the skills. Verify that in the host.
The installation checks do not establish end-to-end team delivery on every host or safe worktree
retirement with local plugin files.
