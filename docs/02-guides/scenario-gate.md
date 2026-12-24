# Scenario gate

The user-level hook checks evidence when an agent delivers research, checks project rules when it delivers
a design, and enforces required reading before a file change. Research can start in any directory. The
project's ownership plays no part in these decisions (#779, #884). The [trigger study](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/04-research/mercury/scenario-gate-triggers-2026-11.md)
found that 18 of 19 research hits and 17 of 19 design hits matched intent. The phrases were tuned
on the same data. Among 60 misses, 9 requests still needed research and 6 needed design. Use the
explicit prefixes below when needed. A missed trigger does not waive the underlying rule.

## The three scenarios

| Scenario | Trigger | What the hook requires |
|---|---|---|
| Research | A phrase such as `查一下`, `调研` or `核实`, or a prefix such as `研究：` or `research:` | Evidence as described below. With a verifier, also the five sections and a passing research verdict. |
| Design | A phrase such as `出方案`, `写个草稿` or `重新设计`, or a prefix such as `设计：` or `design:`. Opens only with declared reading or a verifier. | A nonempty `## 适用规则` section and any required reading. With a verifier, also a passing rules verdict. |
| Implement | An agent uses a covered file tool to change a path with required reading | Reading records must cover the applicable files since the last compaction or `/clear`. |

The hook looks for phrases in the first 600 characters of typed text and announces the match when a check
opens. It ignores pasted blocks, notices beginning with `<`, recognized dispatched sessions and peer
prompts beginning with `mercury-message:` (#863). Those prompts
cannot start or cancel a check. Short follow-ups can miss the trigger phrases. Use an explicit prefix
to start a check when needed.

## Evidence and independent verification

For research, cite the source of each external claim. On Codex, the hook looks for a link in the reply.
On Claude Code, it looks for a `WebSearch` or `WebFetch` record since the check opened. A URL alone
does not satisfy that check. A link or lookup record cannot establish that a claim is correct.

If a web lookup is unnecessary, put `【无需联网】` and a reason on a separate line, for example
`【无需联网】仅核对本地记录。` The reason must contain at least four non-whitespace characters on that line.
Claude Code also needs this line when the only lookup used a shell command or MCP tool. Explain why
a native lookup was unnecessary and how you checked the source. For example, if you queried GitHub
directly, write `【无需联网】已用 gh api 联网核对 GitHub 原始记录，无需重复搜索。` Include the source
with the finding and describe any remaining uncertainty.

When a check opens, the hook looks for a role named `mercury-acceptance` or `mercury-reviewer` in the
host's personal and workspace role directories (`.codex/agents/` or `.claude/agents/`). The workspace
search stops at the nearest `.git` file or directory and does not use the home directory as a workspace.
The check keeps that result until it closes. A declaration does not guarantee that the host can launch
the role. If neither role is found, the hook announces that independent verification is absent.
A delivery can then pass its evidence or rules checks without a verdict. Separate project review
requirements still apply.

With a verifier, a research delivery must include `阶段性结论`, `执行中任务`, `待解决问题`, `当前阻塞点`
and `需求用户决策事项` as nonempty sections. Write `无` for an empty subject. Put conclusions and their
evidence in `阶段性结论` and keep unresolved questions in `待解决问题`.

There are two ways to get the verdict, and the hook describes both when a check opens (#903). Either way, hand over
the conclusions or output and the locations of the evidence or rules. Keep the main agent’s reasoning out.

- **Pi**, a coding agent that is paid by API key. Write that content to a file and run the `pi_check.py` command
  from the hook’s message, which already names the session. The command gives Pi its instructions, prints the
  report and the cost, and records the verdict. After nine minutes it stops Pi. If it cannot confirm that, it warns
  that Pi may still be running and costing money. An error, the time limit or a reply without a clear verdict
  records nothing. `--model gpt` picks a model from another vendor than the default. In the first real runs a small
  check took 16 to 29 seconds and cost 0.12 to 0.28 USD.
- **A subagent** with the role `mercury-acceptance` or `mercury-reviewer`. Use it when the task allows no file to be
  written, the command is not permitted or Pi gives no result.

The verifier checks claims and numbers against their sources or designs against the applicable rules.
It must fail a delivery that asks the user to decide something already settled, deferred or delegated
to the agent. The same constraint applies to the main agent even without an independent check.
For a passing result, the verifier ends its reply with `RESEARCH-CHECK: pass` for research or `RULES-CHECK: pass` for
design on a line of its own. The hook requires the latest matching verdict since opening to be a pass.
A later matching `fail` counts as a missing requirement. The hook records a subagent’s verdict from `SubagentStop`
and, on Claude Code, `PostToolUse` for `SubagentHandback`. A verdict does not bind the final wording.

Pi can only read files, search and run shell commands. Each command first goes through the read-only guard that
Mercury’s roles use, and it does not run if the guard refuses or cannot answer. The guard’s limits are listed at
the top of `packs/core/hooks/readonly_guard.py`.

## How a check ends

- Start a progress reply with `【进行中】`. It leaves the check open and consumes no retry, even if it
  contains every section. Never put this marker on a final delivery.
- Each check closes on success. A new check cannot reuse a previous verdict or web lookup.
  Reading records follow the compaction boundary instead.
- The first three incomplete deliveries each trigger one correction. A fourth incomplete delivery produces
  a warning listing the gaps and closes that check without a pass. Follow-ups such as `谢谢` do not reset
  the count. Research and design settle independently. If both need another attempt, the hook sends one
  combined correction.
- To cancel both checks, start a user message with a standalone instruction such as `检查结束。`,
  `关闭检查。`, `不需要理会该钩子。` or `不用管这个钩子。`. Cancellation takes priority over triggers
  in the same message and records no pass.

## Required reading before edits

The project controls its reading lists and exemptions by editing `.mercury/gate.json`.
See `packs/core/docs/mercury-scenario-gate.md` for the settings and an example.
A design check considers the general list and all groups.
For an edit the hook uses the destination file's project and matching paths. Without a gate file there
is no required reading. A design request can still open a check if the hook finds a verifier.

Before editing, read the applicable files yourself. The `PreToolUse` check denies covered edits when
reading evidence is missing. Cancelling a delivery check or exhausting its retries leaves this protection
in place. Both hosts accept a full read or ranges covering every line with the same total line count.

- The Claude Code hook checks `Edit`, `Write`, `NotebookEdit` and `MultiEdit`. It credits `Read` records
  to the agent that made the call. Each subagent that edits a file needs its own reading records.
- Codex checks `apply_patch` against session-level evidence. It verifies successful tool output in the
  transcript against the checkout and current file contents. This cannot identify which agent in the
  session read the file.

Follow the hook's instructions for any missing lines. Shell writes fall outside this check. Read records
cannot establish how the agent used the material.

## Operating it

Both hosts run one user-level script, `~/.mercury/gate/research_gate.py`, with `pi_check.py` beside it. The file
registered with each host only starts that script. Registrations and session records stay separate, in
`~/.claude/` and `~/.codex/`. At session start and when a check opens, the hook removes state files older than
30 days. Record changes, backups and rollback steps in the Mercury Issue. On migration, an open check keeps its
original start time and inherits the old block count. The hook checks role declarations once for that check.
Earlier prompts may still influence a resumed conversation.

After a change, test a new thread and resume an old one on each affected host.
If the Codex hook registration changed, restart Codex before running either test.
Check the loaded definition and its [trust status](https://developers.openai.com/codex/hooks/#review-and-trust-hooks)
in `/hooks`. Checking trust alone does not establish that the running session loaded the change.
In both threads, confirm that the intended hook ran and that its state matches the delivery result.
