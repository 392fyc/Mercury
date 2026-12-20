## Knowledge base

- Start at the project's KB entry and read what governs the task. Follow `.mercury/packs/kb/docs/kb-conventions.md` for rules, guides, decisions and evidence. Keep purpose, goal, constraints, plan and key evidence in the Issue.
- Update affected KB documents and indexes in the same PR. Remove outdated content and its links. Record changes, deviations and verification per criterion in the PR or, without a PR, the closing Issue comment.
- Reference the Issue and include a `KB:` line listing KB changes or `KB: no impact` with a reason. Mercury's automated update PR follows the deploy workflow. Check with `python -B .mercury/packs/kb/scripts/kb_check.py <kb-root>`.
