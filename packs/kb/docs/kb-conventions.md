# Knowledge-base conventions

Start at the project's KB root README. It routes a task to the first document to read and names the
authoritative file or system. Check the applicable rules, decisions and task evidence before editing.
Track task progress in Issues. A project may keep its own milestone or progress page.

## What belongs in the KB

Choose by the reader's question. Projects choose the directory names.

| Class | Read it to learn | Maintain |
|---|---|---|
| Rule | What must hold? | A short constraint, its scope and the decision behind it. Leave implementation details in code. |
| Guide | How do I do this and verify it? | Steps, checks and recovery. Refer to the rule for policy. |
| Decision | Why did we choose this? | Date, outcome, scope, user's words and source. Link the evidence behind the choice. |
| Evidence | What observation supports the choice? | Method, inputs or version, observations, limits and how to recheck them. |

Keep evidence only while a current rule or decision cites it and it can still be checked. Review both
conditions when the claim changes. An index listing alone supplies no rationale. Fold durable conclusions
from plans, specifications, investigations and incidents into the relevant class, carry over their limits
and cite the original at a fixed commit. Remove spent plans and outdated text with all obsolete links
in the same PR. Keep task logs with the task.

Maintain one register row per decision in force with a stable identifier, date, outcome and source.
A short retirement can fit in a single row with the user's words and a permanent source link.
Otherwise keep the words in the decision or its cited Issue or PR. When a decision is overturned,
remove the old row and record, preserve required sources at fixed commits and never reuse its ID.

## Finding things

- Keep only the entry README and directories at the KB root. For each kind of work, give the task,
  first read and authority. Link the rules, decision register and each direct subdirectory.
- Each directory has a `README.md` with its purpose and starting points. Link its subdirectories and
  list each local Markdown document in a table. Link the document in the first cell. Give it a
  `Status` or `状态` column and one line on when to read it. Keep status only in this index.
  `current` / `现行` is a basis for work. `draft` / `草稿` belongs to open work and cannot govern it.
- Numbers are optional. Use a number only once per directory. A leading `YYYY-MM-DD-` is exempt from numbering.
  Keep no archive or history directory.
  Git history, Issues and PRs hold history. For past wording use links such as
  `https://github.com/<owner>/<repo>/blob/<sha>/<path>`.
- Use relative Markdown links inside the KB. In Obsidian disable **Use [[Wikilinks]]** for new links.
  Check anchors and references from outside the KB when moving or removing a page.

## Task record

Use the existing Issue and PR. A few sentences can cover a small task. No separate document or
fixed set of headings is required.

1. In the **Issue**, explain why the problem matters, the goal and acceptance criteria, constraints,
   exclusions, governing documents, short plan and key evidence. Cite decisive research or describe
   the observation behind the change. Record plans and decisions for long work in Issue comments.
   When the project selects `superpowers`, link the detailed spec and plan under `docs/superpowers/`
   from that short record. Follow the approval order in `.mercury/packs/superpowers/docs/workflow.md`.
   Index these working documents as drafts until approved. The four durable classes still apply.
2. In the **PR**, reference the Issue, describe actual changes and deviations, and give a command or
   observation and result for each criterion. Note skipped tests and remaining uncertainty.
   Without a PR, put these results in the Issue's closing comment.
3. Update affected KB text and indexes with the change. Include a `KB:` line listing updated or deleted
   documents or `KB: no impact` with a reason. With git-safe, pre-merge checks the Issue reference,
   nonempty KB line and separate `Open:` entry. Review verifies the substance.
   Mercury's automatic update PR follows the deploy workflow instead. Its source commit, changed files
   and checks lead back to the upstream work.

## Project ownership and updates

Mercury updates these conventions, the checker and example templates under `.mercury/packs/kb/` and its
managed instructions. Extend in project docs, outside the AGENTS.md markers, in the project's
`.mercury/gate.json`, local skills and copied templates. Reference shared policy at its installed path.
The installer leaves project KB content and project task templates alone.

When adopting or updating templates, compare `templates/issue-task.md` with `.github/ISSUE_TEMPLATE/task.md`
and `templates/pull_request_template.md` with `.github/pull_request_template.md`. Carry over the Issue prompts
for purpose, constraints, plan and evidence and the PR prompts for changes, deviations and results by
criterion. Preserve local fields and the Issue reference, `Open:` and `KB:` lines.

## Checks

Run `python -B .mercury/packs/kb/scripts/kb_check.py <kb-root>` in CI. It checks UTF-8, README placement,
indexes, statuses, directory links, numbering, archive names and local Markdown and wiki link targets.
It skips code and HTML comments. It cannot validate anchors, outside references or factual accuracy.
Exit codes are 0 for success, 1 for structural problems and 2 for invalid input.

Optionally append `--warn-uncited-evidence EVIDENCE RULES DECISIONS`, naming three separate directory
trees relative to the KB root, for example `04-research 01-rules 03-decisions`. This reports evidence
pages without a direct local link from a current rule or decision document. Indexes, drafts as sources,
external links and ambiguous bare wiki names do not establish a citation. Review register-only citations
manually. Missing or overlapping trees produce a warning and skip only this check. Warnings alone
exit 0. Use the default check for layouts mixing classes in one tree.
