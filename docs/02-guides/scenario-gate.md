# Scenario gate

A user-level hook checks three moments, whoever owns the project (#779, #884). A check is opened by the wording of a
user prompt or by an edit, and ends as described below.

| Scenario | Opens on | The hook requires |
|---|---|---|
| Research | A phrase such as `查一下`, `调研` or `核实`, or a prefix such as `研究：` or `research:` | A source. With a verifier, also the five sections and a passing research verdict. |
| Design | A phrase such as `出方案`, `写个草稿` or `重新设计`, or a prefix such as `设计：` or `design:`, and only if the project declares reading or a verifier exists | A nonempty `## 适用规则` section and the required reading. With a verifier, also a passing rules verdict. |
| Implement | A file tool changes a path that has required reading | The applicable files were read since the last compaction or `/clear`. |

The hook announces a match when a check opens. It looks only at the first 600 characters of typed text and skips pasted
blocks, notices beginning with `<`, recognized dispatched sessions and prompts that consist only of messages or notices
from other Paseo agents (#863, #910). Those can neither open nor cancel a check. The phrases also miss requests: in the
[trigger study](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/04-research/mercury/scenario-gate-triggers-2026-11.md)
18 of 19 research hits and 17 of 19 design hits were right, but of 60 misses 9 needed research and 6 needed design, on
the data the phrases were tuned with. Use a prefix when you need the check. A missed trigger does not waive the rule
behind it.

## Delivering while a check is open

1. **Give the source** (research). Cite it for each external claim. On Codex the hook looks for a link in the reply. On
   Claude Code it looks for a `WebSearch` or `WebFetch` record since the check opened; a URL alone does not count.
   Without such a lookup, put `【无需联网】` and a reason of at least four non-whitespace characters on a separate line, for
   example `【无需联网】仅核对本地记录。` If you looked something up through a shell command or MCP tool on Claude Code, say why
   a native lookup was unnecessary and how you checked, for example
   `【无需联网】已用 gh api 联网核对 GitHub 原始记录，无需重复搜索。` Give the source with the finding and any remaining
   uncertainty. A link or lookup record does not prove a claim.
2. **Fill the sections.** Design: `## 适用规则`. Research with a verifier: `阶段性结论`, `执行中任务`, `待解决问题`,
   `当前阻塞点` and `需求用户决策事项`, all nonempty; write `无` for an empty subject. Conclusions and their evidence go in
   `阶段性结论`, unresolved questions in `待解决问题`.
3. **Get the verdict** when a verifier exists (next section).

Progress replies start with `【进行中】`. That keeps the check open and uses no retry, even if every section is there. Never
put it on a final delivery.

A check closes on success. The first three incomplete deliveries each trigger a correction; the fourth gives a warning
that lists the gaps and closes the check without a pass. Follow-ups such as `谢谢` do not reset the count. Research and
design settle independently, with one combined correction if both need another attempt. A new check cannot reuse an old
verdict or web lookup.

The user cancels both checks by starting a message with a standalone instruction such as `检查结束。`, `关闭检查。`,
`不需要理会该钩子。` or `不用管这个钩子。` That overrides triggers in the same message and records no pass.

## Independent verdict

When a check opens, the hook looks for a role named `mercury-acceptance` or `mercury-reviewer` in the host's role
directories (`.codex/agents/` or `.claude/agents/`), in the user's home and in the workspace up to the nearest `.git`. It
keeps that result until the check closes. A declared role may still fail to launch. Without a verifier the hook says so,
and a delivery can pass without a verdict. Separate project review requirements still apply.

Give the verifier the conclusions or output and the locations of the evidence or rules, never the main agent's reasoning.
There are two ways (#903), and the hook describes both when a check opens:

- **Pi**, a coding agent paid by API key. Write that content to a file and run the `pi_check.py` command from the hook's
  message, which already names the session. It prints the report and the cost and records the verdict. `--model gpt`
  picks a model from another vendor. It stops Pi after nine minutes, and warns when it cannot confirm that Pi stopped,
  because Pi may still be running and costing money. An error, the time limit or an unclear verdict records nothing. In
  the first real runs a small check took 16 to 29 seconds and cost 0.12 to 0.28 USD. Pi can only read files, search and
  run shell commands that the read-only guard allows; the header of `packs/core/hooks/readonly_guard.py` lists its limits.
- **A subagent** with one of the two roles, when the task allows no file to be written, the command is not permitted or Pi
  gives no result.

The verifier checks claims and numbers against their sources, or designs against the applicable rules. It must fail a
delivery that asks the user to decide something already settled, deferred or delegated to the agent. That constraint
binds the main agent even without a verifier. The last line of its reply is `RESEARCH-CHECK: pass` or
`RULES-CHECK: pass`, or `fail`. The latest matching verdict since the check opened must be a pass. A verdict does not bind
the final wording.

## When an edit is refused

Read the files and lines the hook names yourself, then edit again. `packs/core/docs/mercury-scenario-gate.md` explains the
project's `.mercury/gate.json`, what the reading rule covers and which edits the hook cannot see. In addition:

- The hook uses the destination file's project, not the session's.
- Claude Code credits `Read` records to the agent that made the call, so each subagent that edits needs its own. Codex
  verifies successful tool output in the session transcript against the checkout and current file contents, and cannot
  tell which agent read the file.
- Cancelling a delivery check or using up its retries does not lift this protection.
- A reading record does not show how the agent used the material.

## Changing the hook

Both hosts run one user-level script, `~/.mercury/gate/research_gate.py`, with `pi_check.py` beside it. The file registered
with each host only starts that script. Registrations and session records stay separate, in `~/.claude/` and
`~/.codex/`. State files older than 30 days are removed at session start and when a check opens. On Claude Code a
subagent's verdict comes from `SubagentStop` or from `PostToolUse` for `SubagentHandback`; on Codex from `SubagentStop`.

Record changes, backups and rollback steps in the Mercury Issue. Then, on each affected host:

1. If the Codex hook registration changed, restart Codex first.
2. Check the loaded definition and its [trust status](https://developers.openai.com/codex/hooks/#review-and-trust-hooks) in
   `/hooks`. Trust alone does not show that the running session loaded the change.
3. Test a new thread and a resumed old one. In both, confirm that the intended hook ran and that its state matches the
   delivery result. Earlier prompts may still influence a resumed conversation.
