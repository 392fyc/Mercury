# Maintainer notes

Sources behind the pack documentation. Read them when you recheck a statement about GitHub, Claude Code or Codex, or when a new
version of one of them behaves differently.

## GitHub

- A pull request opened with `GITHUB_TOKEN` does not run its checks by itself. Events caused by a workflow's own token create no
  runs, except `workflow_dispatch` and `repository_dispatch`. In the newest docs, the pull request workflows wait for a person to
  approve them. Source: "Triggering a workflow", `data/reusables/actions/actions-do-not-trigger-workflows.md` in `github/docs`.
- Creating a `workflow_dispatch` event needs Actions: write. Source: `github/docs`,
  `src/github-apps/data/fpt-2026-03-10/server-to-server-permissions.json`, entry `create-a-workflow-dispatch-event`.
- Schedules run only from the default branch, can be delayed or dropped, and should avoid the start of the hour:
  [documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). In an
  [earlier observation](https://github.com/392fyc/Mercury/pull/792), GitHub created runs scheduled for 03:17 UTC between 10:27 and
  11:43 UTC on eight consecutive days. The cause was undetermined.
- Syntax:
  [`workflow_run`](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onworkflow_runworkflows),
  [concurrency with `queue: max`](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#concurrency),
  [listing workflow runs](https://docs.github.com/en/rest/actions/workflow-runs#list-workflow-runs-for-a-workflow).
- The input names of `actions/create-github-app-token@v3` were checked in its `action.yml` and README.
- `actions/checkout@v7` connects its token to the repository's `.git` and to `.git/worktrees/*` through Git `includeIf.gitdir:`
  entries (`src/git-auth-helper.ts`). `publish` pushes from the main checkout, which they cover.

## Claude Code hooks

The [hooks documentation](https://code.claude.com/docs/en/hooks) says that `${CLAUDE_PROJECT_DIR}` is replaced in hook commands,
that the default shell on Windows is Git Bash, and that a `PreToolUse` timeout or a shell that cannot start does not block the
call by default. `onFailure: "block"` changes that. It is documented for Claude Code 2.1.295 and later. Version 2.1.291 was
checked: it ignores the field, and `|| exit 2` in the command still applies.

## Codex and `.claude/rules/`

Codex's [AGENTS.md documentation](https://developers.openai.com/codex/guides/agents-md) does not mention `.claude/rules/`.
Mercury therefore does not claim that Codex loads it.

## Codex subagents and the sandbox

Checked on Codex CLI 0.160.1: a subagent with `sandbox_mode = "read-only"` wrote a file under a parent with `workspace-write`
([record](https://github.com/392fyc/Mercury/issues/770)). Turning off `features.shell_tool` removes the shell but leaves
`apply_patch` (a write inside the project was not tried), and reviewers need the shell. Recheck this on a new Codex version.
