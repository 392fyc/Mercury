# DEC-2026-11-30: Paseo is Mercury's one orchestration upstream; no primary host; shared rules name no models

Decided by the user on 2026-11-30 during the Paseo trial (#829, #831, #833, #836).

## Decision

1. **Paseo is the one orchestration upstream.** Sessions, parallel agents, messages between agents, completion
   notifications and workspaces come from Paseo. Mercury does not build or keep a second layer for them.
2. **Mercury is the downstream adapter.** It supplies what runs inside each agent: the rules (`AGENTS.md`,
   `.claude/rules/`), the packs, the guards, the controlled Git entry (`git-safe.ps1`) and the knowledge base. Roles stay the
   hosts' native subagents, generated from `packs/core/roles/`.
3. **No primary host.** Claude Code, Codex and Pi are hosts of the same rank: none is the host that rules are written
   for. Equal rank is not equal protection; what each host is verified to enforce differs and is listed per host
   under "Why". A rule that holds for one host only says so.
4. **Shared rules name no models.** Shared rule text (the managed section, the guides, the decisions) does not write
   a specific model name. A concrete value lives only in the generated or project-owned configuration that needs it,
   for example the frontmatter of `packs/core/roles/*.md`, `.codex/agents/main.toml` or `.codex/config.toml`, so a
   provider update changes configuration and no rule text. This includes user-level and project-owned
   `AGENTS.md`. Downstream guides point to the selected pack's installed contract under `.mercury/packs/`.
   Each project records its own additions in project-owned guides.
5. **A Paseo reviewer counts for the merge gate** (decided by the user later the same day, #831, #836) when the
   integrating agent created it with the read-only reviewer template of the `paseo` pack's dispatch rules. Its receipt says
   `reviewer=paseo-agent` and `guard.ps1 pre-merge` checks it like a native one
   ([git-flow.md](../02-guides/git-flow.md#review-and-repairs)). A first version also required matching worktree
   fingerprints in the receipt; it was withdrawn in #836 under decision 6, because each review round found new rare
   cases in it and none of them was a mistake a cooperating agent makes.
6. **The local guards protect against mistakes, not attacks** (decided by the user on 2026-11-30, #836). `git-safe`,
   `guard.ps1` and the read-only roles' write guard keep cooperating agents from pushing to protected branches,
   merging without review, or committing what should not be committed. An agent that sets out to get around them,
   Git configuration or remotes changed on purpose or with unusual multi-value settings, local untracked or ignored
   files that change a check, and cases that need several such conditions at once are outside their scope. A review
   finding only within that scope is answered in its thread as outside the threat model, without code changes
   ([git-flow.md](../02-guides/git-flow.md#what-the-local-guards-protect-against); general form in
   `packs/git-safe/docs/pr-procedure.md`). Reason: on
   #836, three Argus rounds raised eight findings, all such rare cases, and fixing each added code in which the next
   round found more.

## Why

The trial on #831 showed that Paseo launches the unmodified `claude`, `codex` and `pi` binaries, so what Mercury puts
inside an agent keeps working as far as each host supports it. Verified per host (#831, 2026-11-29 and 2026-11-30):

| Host | Verified under Paseo |
|---|---|
| Claude Code | Project instructions load; `.claude/settings.json` deny rules refuse commands (a `git stash` listing); the native read-only roles have no Write tool, and their read-only guard refused a redirection to a file. |
| Codex | `AGENTS.md` loads; `.codex/rules/` refuses commands (a `git stash` listing), also in a task worktree. |
| Pi | The worktree's `AGENTS.md` loads (after Pi's global context file). Observed: project skills in `.agents/skills` did not load while the project was untrusted in Pi; loading after the trust is saved was not re-tested. Pi asks no approval per tool call, and there is no evidence that it loads Mercury's native read-only roles. A user-level guard extension refuses commands whose text matches its patterns (a live probe: a `git log` pointed at a substitute Git directory was refused, a plain `git log` ran); it is not a general guarantee against Git writes. |

Paseo supplies direct communication between sessions. The optional Paseo pack defines the address book and message format.
The [peer-agent decision](DEC-2026-12-01-peer-agents.md) describes how the two fit together.

Fixed model names in shared rules went stale with every provider release and caused follow-up edits in several files
(#833, "Host and model names"). With three hosts running side by side under Paseo, no single host is the one the
rules are written for.

## Where it lives

- Principles M1 and M2 in [principles.md](../01-rules/principles.md).
- The Paseo adaptation is the optional `paseo` pack, not part of `core`: the dispatch rules for agents created in
  Paseo (`packs/paseo/docs/mercury-dispatch.md`, installed as `.mercury/packs/paseo/docs/mercury-dispatch.md`) and
  the Codex control-plane command rules (`packs/paseo/rules/mercury-paseo.rules`). Because every pack must stay
  detachable (principle P3), it does not reach downstream projects with `core`; a project selects `paseo` in its
  `.mercury/config.json` when it moves to Paseo. Mercury selects it. Decided by the user on 2026-11-30 in response
  to the Argus and independent reviews of #835.
- Paseo's project configuration: `paseo.json` at the repository root ([worktree-workflow.md](../02-guides/worktree-workflow.md)).
- Mercury's own Claude Code deny list for the same Paseo control-plane commands: `.claude/settings.json`.
- The [peer-agent decision](DEC-2026-12-01-peer-agents.md) governs Mercury's #833 phases 3 and 5 changes.
  Migration of Ship of Theseus and Pokemon Dungeon Lab is coordinated with the user separately.

## Codex enforcement layers (measured 2026-08-14, Codex CLI 0.147.0)

These are historical measurements of Codex CLI 0.147.0. Only the rules layer has been re-observed since (see the end
of this section); the other rows and points were not re-tested on later versions, so recheck them before relying on
them. The original record is citable at a fixed commit:
[DEC-2026-08-14-codex-primary-harness.md](https://github.com/392fyc/Mercury/blob/a1247c6/docs/03-decisions/DEC-2026-08-14-codex-primary-harness.md).

Three layers enforce rules on Codex, in this order; an earlier layer acts first:

| Layer | Measured state |
|---|---|
| Sandbox | Effective. Writes outside the workspace and into `.git`, `.agents` and `.codex` are refused, also under `workspace-write`. |
| `.codex/rules/` | Effective, and the only layer that actually blocks a command. The router declines the command before it runs and echoes the rule's justification. |
| Instructions (`developer_instructions`, `AGENTS.md`) | Effective only as far as the model follows them. |

- **Hooks did not fire.** `PreToolUse` on `apply_patch` was measured not to trigger, on two independent evidence
  paths, although the configuration matched the official documentation. The root cause is unverified. Mercury
  registers no Codex hooks.
- **Hosted tools have no technical gate.** A hosted tool such as `web_search` triggers no hook, and `.codex/rules/`
  cannot reach it because rules match command prefixes. Rules about such tools (for example "check the official
  documentation before writing code") rest on the model's discipline alone on Codex.
- **Git writes depend on the sandbox level.** Under `workspace-write`, `.git` is read-only (`index.lock: Permission
  denied`); under `danger-full-access` a commit succeeds. `.codex/rules/` still declines `git push` under
  `danger-full-access`: the sandbox governs file-system access, the rules govern which commands may be issued, before
  execution and independent of the level. Git writes go through `git-safe.ps1` either way.
- **Codex delegation in the #831 trial.** That trial used model-invoked subagents; whether the Codex CLI has any
  script-defined fan-out entry point is **unverified**. Paseo was the explicit external orchestration layer used for
  deterministic parallel work in that trial.

Re-observed on a later version: in the trial on #831 (2026-11-29, Codex 0.172.0 under Paseo) the rules layer still
loaded in a task worktree, and `git stash list` was refused by `.codex/rules/`. That is the only point of this section
re-tested on 0.172.0.
