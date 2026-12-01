# DEC-2026-12-01: Retire the dot-link pack

Decided by the user on 2026-12-01 (Refs #833).

> dot-link可以先退役，到时候重新做（把现在内容都删了）

## Decision

Remove the dot-link pack, which provided a signed-message tool for paired Dot and local Codex sessions,
along with its installation, tests, and guide. If work resumes, retrieve the
[pack source](https://github.com/392fyc/Mercury/tree/be4e88a99e795ac6432c36c3904fb708a9411567/packs/dot-link)
and [guide](https://github.com/392fyc/Mercury/blob/be4e88a99e795ac6432c36c3904fb708a9411567/docs/02-guides/dot-local-collaboration.md)
from the fixed Git commit.

The user's other session backed up and removed the user-level files. Its
[report](https://github.com/392fyc/Mercury/issues/833#issuecomment-7303728471)
records that the cloud-side public key registration was left in place.
