# Kb pack

`kb` is optional. It gives a project knowledge base (KB) a clear reading path and keeps only what is in force, because a search
finds outdated text as readily as current text. The project owns the layout, the rules in its KB and the cleanup of existing
documents. The pack also adds a paragraph to `AGENTS.md`.

| File in the pack | Use or read it |
|---|---|
| [kb-conventions.md](kb/docs/kb-conventions.md) | For every task that reads or changes the KB, an Issue or a pull request |
| [kb-maintenance.md](kb/docs/kb-maintenance.md) | When you adopt the templates, after every update of the pack, or for a check on uncited evidence |
| [kb_check.py](kb/scripts/kb_check.py) | To check what a script can decide, including inline links and wikilinks |
| [templates](kb/templates) | As examples for the project's Issue and pull request templates |

## Set it up

1. Select `kb` in `.mercury/config.json` and [install or apply](README.md#installation).
2. In `.mercury/packs/kb/templates/`, copy `issue-task.md` to `.github/ISSUE_TEMPLATE/task.md` and `pull_request_template.md` to
   `.github/pull_request_template.md`. The pack does not write there, because `.github/` belongs to the project.
3. Run `python -B .mercury/packs/kb/scripts/kb_check.py <kb-root>`. Exit codes: 0 clean, 1 problems, 2 invalid root. Documents
   marked `superseded` or `history` and an `NN-archive` directory fail until they are deleted.

## Merge gate

With [git-safe](git-safe.md), `guard.ps1 pre-merge` always requires the `Open:` entry. If the project selects `kb`, it also
refuses a description that does not reference an Issue (`Closes`, `Fixes`, `Resolves` or `Refs #N`) or has no line starting with
`KB:` followed by text. Automatic Mercury update pull requests use the [deploy](deploy.md) workflow instead.
