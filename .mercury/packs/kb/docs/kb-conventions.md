# Knowledge-base conventions

Start at the project's KB root README. It names the first document to read for a task and the authoritative file or
system. Check the applicable rules, decisions and task evidence before editing.

## What belongs in the KB

Choose the class by the reader's question. Projects choose the directory names.

| Class | Question | Content |
|---|---|---|
| Rule | What must hold? | A short constraint, its scope and the decision behind it. Implementation details stay in code. |
| Guide | How do I do this and verify it? | Steps, checks and recovery. Refer to the rule for policy. |
| Decision | Why did we choose this? | Date, outcome, scope, the user's words, source, and a link to the evidence. |
| Evidence | What observation supports the choice? | Method, inputs or version, observations, limits and how to recheck them. |

- Keep evidence only while a current rule or decision cites it and it can still be checked. Review both conditions when
  the claim changes. A listing in an index is not a citation.
- Fold durable conclusions from plans, specifications, investigations and incidents into the right class with their
  limits, and cite the original at a fixed commit. In the same PR remove spent plans, outdated text and every link to
  them. Task logs stay with the task.
- Keep one register row per decision in force, with a stable identifier, date, outcome and source. A short retirement can
  be a single row with the user's words and a permanent source link. Otherwise the words stay in the decision or its cited
  Issue or PR. When a decision is overturned, remove its row and record, preserve required sources at fixed commits and
  never reuse its ID.

## Finding things

- **KB root.** It holds only the entry README and directories. For each kind of work the README gives the task, first read
  and authority. It links the rules, the decision register and each direct subdirectory.
- **Directory index.** Each directory has a `README.md` with its purpose and starting points. It links subdirectories and
  lists each local Markdown document in a table: the link in the first cell, a `Status` or `状态` column, and one line on
  when to read it. Keep status only there. `current` / `现行` is a basis for work. `draft` / `草稿` belongs to open work and
  cannot govern it.
- **Names.** Numbers are optional; use each only once per directory. A leading `YYYY-MM-DD-` does not count as one.
- **History.** Keep no archive or history directory. Git history, Issues and PRs hold it. For past wording link to
  `https://github.com/<owner>/<repo>/blob/<sha>/<path>`.
- **Links.** Use relative Markdown links inside the KB. In Obsidian disable **Use [[Wikilinks]]** for new links. Before
  moving or removing a page, check anchors and references from outside the KB.

## Task record

Track task progress in the Issue; a project may also keep its own milestone or progress page. A few sentences can cover a
small task. No separate document or fixed set of headings is required.

1. **Issue.** Explain why the problem matters, the goal and acceptance criteria, constraints, exclusions, governing
   documents, short plan and key evidence: cite decisive research or describe the observation behind the change. Record
   plans and decisions for long work in comments. Link any detailed spec and plan under `docs/superpowers/` from the short
   plan, follow the approval order in `.mercury/packs/superpowers/docs/workflow.md`, and index them as drafts until
   approved. They are working documents, not a fifth class.
2. **PR.** Reference the Issue, describe actual changes and deviations, and give a command or observation and its result
   for each criterion. Note skipped tests and remaining uncertainty. Without a PR, put these results and where
   their evidence is in the Issue's closing comment.
3. **KB.** Update affected KB text and indexes with the change. Add a `KB:` line listing updated or deleted documents, or
   `KB: no impact` with a reason. With git-safe, `pre-merge` checks the Issue reference, a nonempty `KB:` line and the
   separate `Open:` entry. Review verifies the substance.

Mercury's automatic update PR follows the deploy workflow instead. Its source commit, changed files and checks lead back
to the upstream work.

## Checks

Run `python -B .mercury/packs/kb/scripts/kb_check.py <kb-root>` in CI. It checks UTF-8, README placement, indexes,
statuses, numbering, archive names and the targets of inline Markdown links and wikilinks. It does not check
reference-style links, anchors, outside references or facts. Review reference-style links by hand. It exits 0 for
success, 1 for structural problems and 2 for invalid input.

Read [kb-maintenance.md](kb-maintenance.md) to get warnings about uncited evidence, to extend these conventions in a
project, or to adopt or update the task and PR templates.
