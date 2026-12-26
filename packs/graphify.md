# Graphify pack

`graphify` is optional. It adds the skill `mercury-graphify` to Codex and Claude Code. The agent that does a task refreshes and
verifies the graph of source code and Markdown in its current checkout, with the pinned upstream command-line tool.

1. Add `graphify` to the project's packs: [Installation](README.md#installation) for a new project,
   [Updating a project](README.md#updating-a-project) for an existing one.
2. In the project's own worktree, choose the directories in `.graphifyignore` and add `/graphify-out/` to the Git ignore rules.
   Mercury's `.graphifyignore` in the repository root is a layout example.
3. The task agent follows [the skill](graphify/skills/graphify/SKILL.md) and runs representative lookups for the selected kinds
   of input.

To remove it, take `graphify` out of `packs` and apply again. The project keeps its input rules and ignored outputs. See
[the runtime pin](graphify/UPSTREAM.md) for the origin of the tool.
