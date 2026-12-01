# GitHub Issues Workflow

GitHub Issues is the single source of truth for all task tracking in Mercury.

## Rules

1. **Every task starts as an Issue** — no work without an Issue number
2. **PRs must reference Issues** — accepted keywords, per `AGENTS.md`: `Closes #N` / `Fixes #N` / `Resolves #N` (auto-close) or `Refs #N` (manual close)
3. **Agent progress updates** — post comments on the Issue at milestone completion
4. **No agent-memory-only tasks** — if it's worth doing, it's worth an Issue

## Label Taxonomy

### Priority (mutually exclusive)

| Label | Color | Use when |
|-------|-------|----------|
| `P0` | #B60205 | Production down, data loss, security vulnerability |
| `P1` | #D93F0B | Blocks current sprint, high-impact bug or feature |
| `P2` | #FBCA04 | Important but not blocking, scheduled for next sprint |
| `P3` | #0E8A16 | Nice to have, backlog |

### Type (one per issue)

| Label | Color | Use when |
|-------|-------|----------|
| `bug` | #d73a4a | Something is broken |
| `enhancement` | #a2eeef | New feature or improvement to existing |
| `strategic` | #FF6600 | Long-term, high-impact initiative |
| `workflow` | #5319e7 | Process and workflow improvements |
| `research` | #1D76DB | Investigation or evaluation task |

## Enforcement

- `AGENTS.md` requires every PR to reference its Issue; check it during the independent review. (The current Mercury Argus deployment is documented as on-request; the PR procedure describes when the integrating agent requests review and how to handle later commits. Verify deployment settings before assuming another Argus installation behaves the same way.) The former `pr-create-guard.sh` hook was retired in #579.
- `AGENTS.md` (Execution): associate the work with a GitHub Issue before repository changes
- Agents post milestone comments via `gh issue comment`

## Agent Workflow

```bash
1. Check for existing Issue (gh issue list)
2. If none: create Issue (gh issue create --title "..." --label "..." --assignee ...)
3. Create branch per git-flow rules (see [git-flow.md](git-flow.md))
4. Work, commit, push
5. Post progress comment: gh issue comment N --body "Phase X complete: ..."
6. Create PR with Issue reference keyword (e.g., Closes #N) in the gh pr create command
7. After merge: Issue auto-closes (if Closes) or manually close
```
