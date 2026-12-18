# Scenario gate: project settings

The user-level scenario gate checks research evidence and required project reading.
What the hook does, and what it cannot do, is described in Mercury's guide `docs/02-guides/scenario-gate.md`.

Declare required reading in `.mercury/gate.json` at the project root. The project owns this file. Mercury
ships the template next to this page (`mercury-gate.template.json`) and never writes or updates the project's copy.
Copy the template to `.mercury/gate.json`, commit it, and adjust it to the repository.

| Key | Meaning |
|---|---|
| `required_reading` | Files, relative to the project root, that must be read in full before any file of the project is modified, and before a design is delivered. The record is forgotten at every compaction and at `/clear`, so they are read again then. |
| `scoped_reading` | A list of groups `{"paths": [...], "read": [...]}`. Before a file whose path matches one of a group's `paths` patterns is modified, that group's `read` files must have been read as well. A file can match several groups; all of them apply. |
| `exempt` | Extra glob patterns, relative to the project root, for files that may be modified without the reading. `.tmp/*`, `.handoff/*` and `.mercury/memory/*` are always exempt. |

Patterns in `paths` and `exempt` are matched against the path relative to the project root, and `*` also matches
across `/`: `src/*` covers every file below `src/`. These are not gitignore patterns: `**` means the same as `*`, so
`src/**/*.py` needs at least one folder between `src/` and the file and misses `src/x.py`; write `src/*.py` for all of
them. An absolute pattern never matches. A pattern that matches nothing leaves those paths ungated without a notice,
so try a new group once.

Example: a rule page for everyone, one more page for the battle code, and the design rules only for those who change
the design documents.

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

Choosing the lists:

- List what a change must not contradict: the rule table, the decision or principles page, standing preferences. Do
  not list instruction files the host already loads (`AGENTS.md`, `CLAUDE.md`).
- Keep the general list short. Every file in it is read again after each compaction, by the main session and by
  every subagent that modifies files, whatever they change. Put a page that binds only one kind of change (the rules
  of one subsystem, the discipline of one team) into a group for the paths that change touches. A project where
  several teams work on different parts needs this; so does a rule document split into a core page and topic pages.
- A group can only name files of this project. Reading that has to come from elsewhere (another repository, a
  service) cannot be enforced here: list the page that tells the agent how to fetch it.
- A design delivery has no target path. The hook checks the general list and all groups. For an edit,
  it checks the general list and the groups that match the file being changed.
- If a file is too large for one read, use line ranges that cover it from the first line through the last.
  The ranges must report the same total line count. Claude Code tracks reading by agent and Codex by session.
  Consider splitting a long rule page if separate topics apply to different paths.
- Entries that point outside the project or to a file that does not exist are not enforced; the hook reports them
  once per session.

Without `.mercury/gate.json`, edits have no required reading. Research checks still apply. A design request
opens a check only if the hook discovers a verifier role in this workspace or the user's role directory.
