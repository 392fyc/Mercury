# Scenario gate: project settings

The scenario gate is a user-level hook that checks research evidence and required project reading. In the Mercury
repository, `docs/02-guides/scenario-gate.md` describes what it checks and its limits.

To declare required reading, copy `mercury-gate.template.json` (next to this page) to `.mercury/gate.json` at the project
root, adjust it and commit it. The project owns that file. Mercury never writes or updates it.

| Key | Meaning |
|---|---|
| `required_reading` | Files, relative to the project root, to read in full before modifying any project file that is not exempt, and before delivering a design. |
| `scoped_reading` | A list of groups `{"paths": [...], "read": [...]}`. Before modifying a file whose path matches one of a group's `paths`, read that group's `read` files as well. All matching groups apply. |
| `exempt` | Extra patterns for files that may be modified without the reading. `.tmp/*`, `.handoff/*`, `.mercury/memory/*` and `.mercury/gate.json` itself are always exempt. |

**The rule and what the hook can stop.** The rule covers every modification of a file that is not exempt, whatever tool
makes it. Reading counts only since the last compaction or `/clear`, so read the files again after either. The hook can
refuse only edits made with the host's file tools (`Edit`, `Write`, `NotebookEdit` and `MultiEdit` in Claude Code,
`apply_patch` in Codex). It does not see writes made through a shell command, so there you follow the rule yourself.

```json
{
  "required_reading": ["docs/rules/core.md"],
  "scoped_reading": [
    {"paths": ["src/battle/*"], "read": ["docs/rules/battle.md"]},
    {"paths": ["docs/design/*"], "read": ["docs/rules/design-rules.md"]}
  ],
  "exempt": ["assets/*"]
}
```

Patterns in `paths` and `exempt` match the path relative to the project root, and `*` also matches `/`: `src/*` covers
every file below `src/`. They are not gitignore patterns: `**` means the same as `*`, so `src/**/*.py` misses `src/x.py`;
write `src/*.py`. An absolute pattern never matches. A pattern that matches nothing leaves its paths ungated without a
notice, so try a new group once.

Choosing the lists:

- List what a change must not contradict: the rule table, the decision or principles page, standing preferences. Leave out
  instruction files the host already loads (`AGENTS.md`, `CLAUDE.md`).
- Keep the general list short. The main session and every subagent that modifies files read it again after each compaction.
  Put a page that binds only one kind of change into a group for the paths that change touches.
- A group can name only files of this project. For reading that comes from another repository or a service, list the page
  that tells the agent how to fetch it.
- A design has no target path, so the hook checks the general list and all groups. For an edit it checks the general list
  and the matching groups.
- If a file is too large for one read, read line ranges from the first line through the last. They must report the same
  total line count. Claude Code tracks reading by agent and Codex by session. Consider splitting a long rule page when its
  topics apply to different paths.
- Entries outside the project or without an existing file are not enforced. The hook reports them once per session.

Without `.mercury/gate.json`, edits have no required reading. Research checks still apply. A design request opens a check
only if the hook finds a verifier role in this workspace or the user's role directory.
