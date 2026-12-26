# Mercury 架构

Mercury 是一套轻量 harness（给编码代理用的配置、规则、技能和检查）。它配置 Claude Code、Codex、Pi 等代理宿主，不设主宿主，
各宿主已验证的防护不同。会话、并行代理和工作区交给编排上游 Paseo（[决策](../03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md)）。

## 要改什么，去哪里改

```text
packs/          可装载内容（技能、角色、脚本、指南）的源；pack.json 声明技能和受管设置项，build/ 放生成器
mercury.json    总控：有哪些 pack、哪些启用（core、superpowers 随每次安装下发），以及外部来源的固定提交
sources/        外部项目原样（固定提交的 git submodule），不在这里改
tools/          mercury.py：安装器，check 检查、apply --target 装载；harness_monitor/：本机 harness 报告（原则 M4 的例外）
scripts/        Mercury 专用维护脚本；scripts/codex/ 转发到 packs/git-safe/scripts/ 的受控 Git 脚本，所有宿主都用它
paseo.json      Paseo 的项目配置：分支名、提交说明和 PR 文本的生成指引（不用 Paseo 建 worktree）
.mercury/       config.json（选用的 pack 和参数）、gate.json（改文件前的必读清单）、state/（外部来源登记）；
                packs/（pack 的装载副本）和 lock.json 由安装器生成
.claude/        Claude Code 的子代理定义、技能入口和权限规则
.codex/         Codex 的配置、代理与命令规则
.agents/skills/ Codex 的技能入口
```

`mercury-` 前缀的角色、技能入口和规则文件都由 `tools/mercury.py` 生成，不手工修改。角色的单一来源是 `packs/core/roles/`。
安装器只管理 `.claude/settings.json`、`.codex/config.toml` 和 `.pi/settings.json` 里锁文件列出的设置项，以及
`.gitignore` 的 Mercury 段。其余内容由项目维护。

直接与用户交互的会话是顶层代理，项目没有独立的 `main` 子代理。`.codex/agents/main.toml` 归项目所有，描述主会话本身。

更新与验证工作流由 deploy pack 提供。运行器选择和 `params.verify_runs_on` 的作用范围见 `packs/deploy.md`。

## Agent 指令文件

`AGENTS.md` 是共享项目规则，Claude Code 和 Codex 都直接读取它，依据见[单入口决策](../03-decisions/DEC-2026-11-30-agents-md-single-entry.md)。
它只保留开工必读、授权边界、禁止事项和规则入口，操作步骤与例子放在对应合同或指南中。Claude Code 专用的补充放在
`.claude/rules/`：`mercury-claude.md` 由安装器从 pack 片段生成，`project.md` 归项目自己。

修改前先读 `packs/core/docs/mercury-agents-md.md`，改后按它的方法计算完整生成文件的 UTF-8 字节数。Mercury 管理段和项目自有段
合计不超过 24,000 字节。
