# 现行原则

收编自原 `.mercury/docs/DIRECTION.md`（2026-04-06 制定）的仍然有效部分，2026-10-31（#736）。
这里只写“现在怎么做”；理由和讨论过程见“来源”一列。“来源”中的“DIRECTION 某节”指原文，原文已从知识库删除，全文见固定提交
[DIRECTION-2026-04.md](https://github.com/392fyc/Mercury/blob/27a5468528c4119c1250e1da2d737d111205aad0/docs/90-archive/DIRECTION-2026-04.md)；其中未收编的部分不再有效。

## Mercury 是什么

| 编号 | 规则 | 来源 |
|---|---|---|
| M1 | Mercury 是一套让编码代理持续、自主、高质量工作的轻量 harness：配置宿主、提供可装载的 pack，不自建编排层、CLI 包装或桌面应用（唯一例外见 M4）。 | DIRECTION 一；#645、#666 |
| M2 | Paseo 是唯一的编排上游：多会话、并行代理、代理间消息和工作区交给 Paseo；Mercury 只做下游适配。角色仍用各宿主的原生子代理（`packs/core/roles/` 生成）。 | `03-decisions/DEC-2026-11-30-paseo-orchestration-upstream.md`；#831 |
| M3 | 长期记忆是文件式的：项目私有记忆、会话索引和 handoff 文档；没有向量召回层。 | DIRECTION 三·模块 2；#518 |
| M4 | `tools/harness_monitor/` 是 M1 的具名例外：它只用来检验 harness 配置的入口有没有被 Agent 用上，把结果反馈给项目改进。保持运行一次出报告的轻量形态，不常驻、不下发到下游、不保存对话内容；超出这些边界需要新的决定。它依赖的 agentsview 是本机安装的程序，版本钉在代码里并在运行时校验，不适用 E1 的挂载记录。 | `03-decisions/DEC-2026-11-05-harness-monitor.md`；#755 |

## 架构原则

| 编号 | 规则 | 来源 |
|---|---|---|
| P1 | 本体只做宿主和外部项目做不到的事；能用原生能力或挂载外部项目的，不自研。 | DIRECTION 二 P1；`04-research/mercury/issue-158-architecture-evaluation.md` |
| P2 | 外部项目的差异由 `packs/<pack>/build/` 吸收；转换层只做转换，不含业务逻辑，外部集成不超过 200 行。 | DIRECTION 二 P2、四；AGENTS.md |
| P3 | 每个 pack 可以单独拆除；模块间的依赖必须在依赖方的文档中写明。 | DIRECTION 二 P3 |
| P4 | 设计必须在模型变强后依然成立；不做“假设模型做不到 X”的设计。 | DIRECTION 二 P5 |

## 做决定前

| 编号 | 规则 | 来源 |
|---|---|---|
| D1 | 动手前回答三个问题：这是 Mercury 本体该做的吗？能独立拆出来用吗？模型变强后还成立吗？任何一个答“否”，先改方案。 | DIRECTION 七 |

## 外部项目

| 编号 | 规则 | 来源 |
|---|---|---|
| E1 | 挂载方式默认是钉住提交的 Git submodule（`sources/`，原样保存）；运行时专用的 `uvx git+SHA` 和钉住确切版本的 npm MCP 包是受治理的例外，须有宽松许可证、`upstream-manifest.json` 登记、pack 内 `UPSTREAM.md` 和漂移监控，禁止浮动版本。 | DIRECTION 四；AGENTS.md |
| E2 | submodule 不自动追最新；升级在独立分支验证转换层兼容后再合入。 | DIRECTION 四 |
| E3 | 决定挂载前评估：社区活跃度、接口稳定性、能否只取所需部分、维护持续性、自研与挂载的成本对比。 | DIRECTION 四 |

## 质量门禁

| 编号 | 规则 | 来源 |
|---|---|---|
| Q1 | 门禁分三层：机械检查（退出码、测试、`kb_check`、`guard.ps1`）、代理自检，以及审查与合并层：独立审查和 Argus 对最终提交的建议都处理完后，负责整合和 Git 写入的代理按 PR 规程合并（#773）。新门禁优先放在机械层，不足时再上移。 | DIRECTION 八-4；`02-guides/git-flow.md` |
| Q2 | 审查深度按风险选择；重要行为改动、跨仓写入、安全或权限变更、代理指令或规则变更须独立审查。 | DIRECTION 七；AGENTS.md |

## 知识库

| 编号 | 规则 | 来源 |
|---|---|---|
| K1 | 知识库遵循 kb pack 的约定：一个入口、每个目录有索引、状态只有现行和草稿、不设归档；改动规则、决策或进度的 PR 在同一 PR 里更新现行文档，并删除因此过时或错误的内容及指向它的链接；需要引用旧文时用固定提交的永久链接。PR 描述写 `KB:` 行。 | #736 |
