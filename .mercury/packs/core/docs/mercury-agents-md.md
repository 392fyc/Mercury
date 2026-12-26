# Authoring AGENTS.md

Installed by Mercury (pack `core`) at `.mercury/packs/core/docs/mercury-agents-md.md`; do not edit the installed copy.
Read it before editing a project's `AGENTS.md` or a pack fragment that goes into it.

Keep the complete rendered `AGENTS.md` at or below **24,000 UTF-8 bytes**, counting line endings, generated fragments,
linked repository entries and project-owned text. Antigravity
[truncates individual rules files above this limit](https://antigravity.google/docs/rules/#size-limits-and-token-budgets).

- **What belongs in it:** the rules every session needs at startup. These are required reading and when to read it,
  authorization boundaries, prohibitions, and routes to the owning contracts. Put procedures, examples and host-specific
  details in the relevant contract or guide and link to it where it applies.
- **Before adding a rule,** look in those contracts for an existing one to update. Do not duplicate rules or include a
  whole guide in an entry file.
- **Edit the owning source:** the pack for text inside the managed markers, the project itself for text outside them.
- **Downstream** instructions and guides link to the contract in the project's `.mercury/packs/<pack>/` and record only
  project-specific decisions locally. Link to an optional pack's rules when that pack is selected.
- **Concrete model names,** including examples, stay in host configuration and role definitions. This also applies to
  user-level and project `AGENTS.md` files.
- **Before review,** measure the generated file in Mercury and in the affected downstream targets from the installer's
  result. From the repository root,
  `python -c "from pathlib import Path; print(len(Path('AGENTS.md').read_bytes()))"` prints the byte count of a rendered
  file. When a shortening update still leaves a downstream file over the limit, report the remaining bytes to its owner
  and preserve the project-owned text.
