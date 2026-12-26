# Maintaining the KB pack in a project

Installed by Mercury (pack `kb`) at `.mercury/packs/kb/docs/kb-maintenance.md`; do not edit the installed copy. The
everyday rules are in [kb-conventions.md](kb-conventions.md).

## Who owns what

Mercury updates the conventions, the checker and the example templates under `.mercury/packs/kb/`, and its managed
instructions. The installer leaves project KB content and project task templates alone.

Put project extensions in project docs, outside the AGENTS.md markers, in the project's `.mercury/gate.json`, local skills
and copied templates. Refer to shared policy at its installed path.

## Adopting or updating the templates

1. Compare `templates/issue-task.md` with `.github/ISSUE_TEMPLATE/task.md`, and `templates/pull_request_template.md` with
   `.github/pull_request_template.md`.
2. Carry over the Issue prompts for purpose, constraints, plan and evidence, and the PR prompts for changes, deviations
   and results by criterion.
3. Preserve local fields and the Issue reference, `Open:` and `KB:` lines.

## Warnings about uncited evidence

Append `--warn-uncited-evidence EVIDENCE RULES DECISIONS` to the check. Name three separate directory trees relative to the
KB root, for example `04-research 01-rules 03-decisions`. It reports evidence pages without a direct local link from a
current rule or decision document.

- Indexes, drafts as sources, external links and ambiguous bare wiki names do not establish a citation. Review
  register-only citations manually.
- Missing or overlapping trees produce a warning and skip only this check. Warnings alone exit 0.
- Use the check without this option for layouts that mix classes in one tree.

The checker skips code and HTML comments.
