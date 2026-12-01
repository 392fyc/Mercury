# Mercury 架构

Mercury 是一套轻量的多代理协作 harness：它配置 Claude Code、Codex、Pi 等编码代理宿主（不设主宿主，各宿主已验证的防护不同），会话、并行代理和工作区交给编排上游 Paseo（[决策](../03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md)），而不是自带桌面应用或编排服务。早期的 Tauri/Vue 桌面应用、Node.js orchestrator 与 `packages/` 工作区已在 #666 删除，可通过 Git 历史追溯。

## 现行组成

```text
.claude/        Claude Code 的子代理定义、技能入口（mercury- 前缀，由 tools/mercury.py 生成）与权限规则
.codex/         Codex 的配置、代理与命令规则
.agents/skills/ Codex 的技能入口（mercury- 前缀的薄入口，由 tools/mercury.py 生成）
.mercury/       文档、状态清单，以及装载结果：config.json（选用的 pack）、packs/（pack 的装载副本）、lock.json
packs/          可装载内容（技能、脚本、指南）的源；pack.json 声明技能，build/ 放生成器
mercury.json    总控：哪些 pack 存在、哪些启用（core 必选）
paseo.json      Paseo 的项目配置：分支名、提交说明和 PR 文本的生成指引（不用 Paseo 建 worktree）
sources/        外部项目原样（pinned git submodule）
tools/          mercury.py：check / apply --target 装载 pack；harness_monitor/：本机 harness 报告（M4）
scripts/        Mercury 专用维护脚本与 Codex 受控 Git 脚本
```

## deploy 工作流运行器

`deploy` pack 的 verify 工作流默认使用 `ubuntu-latest`。下游项目可在 `.mercury/config.json` 的
`params.verify_runs_on` 中指定一个运行器名称或一组标签；该配置只作用于 `Mercury verify`，不会改变 update 工作流的运行器设置。

## 角色定义

Claude Code 的角色定义在 `.claude/agents/mercury-*.md`，Codex 的在 `.codex/agents/mercury-*.toml`；二者由 `tools/mercury.py` 从 `packs/core/roles/` 单一来源生成，不手工修改。`.codex/agents/main.toml` 归项目所有，描述主会话本身，不是子代理。直接与用户交互的会话是顶层代理，项目没有独立的 `main` 子代理。

## Agent 指令文件

`AGENTS.md` 是共享项目规则，Claude Code 和 Codex 都直接读取它；Mercury 不再有 `CLAUDE.md`（#833）。Claude Code 专用的补充放在 `.claude/rules/`：`mercury-claude.md` 由安装器从 pack 片段生成，`project.md` 归项目自己。其他运行时的指令文件（`GEMINI.md`、`OPENCODE.md`）已在 #666 删除。

根 `AGENTS.md` 保留开工必读、授权边界、禁止事项和规则入口。操作步骤与例子放在对应合同或指南中。
变更后按 `packs/core/docs/mercury-harness-ownership.md` 的「Authoring AGENTS.md」一节
计算完整生成文件的 UTF-8 字节数，包含 Mercury 管理段和项目自有段，总计不超过 24,000 字节。
