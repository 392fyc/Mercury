# 上游漂移检查

Mercury 用到的外部文件和固定版本登记在 `.mercury/state/upstream-manifest.json`（下称清单）。漂移指登记之后上游又有变化，
或者组件已经失效。检查分两层：脚本比对文件，代理审计脚本看不出的问题（[#508](https://github.com/392fyc/Mercury/issues/508)）。

## 收到 CHANGED 或 ACTION-NEEDED 时

逐条三选一：

1. **拉取更新（pull-update）**：上游有值得拉的改进或修复。按[导入协议](cherry-pick-carve-out.md#full-import-protocol)更新本地副本和
   清单的 `upstream_sha_at_import`，删除该条目的 `accepted_upstream_sha`（若有）。走独立审查和 PR。
2. **升级固定版本（re-pin）**：钉住版本的适配器落后且值得升。更新固定处（启动包、pyproject 或 Cargo）并重新安装，更新
   `UPSTREAM.md` 和清单 SHA，删除该条目的 `accepted_upstream_sha`（若有）。走独立审查和 PR。
3. **接受现状（accept-as-owned）**：上游变更只是表面改动、影响不到 Mercury，或 Mercury 已有自己的改写。不改代码。在该条目记
   `accepted_upstream_sha`，值为复核时上游默认分支的提交 SHA（`gh api repos/<owner>/<repo>/commits/<branch>`）。
   `upstream_sha_at_import` 是来源记录，不改。

收到 `UPSTREAM_GONE` 时，先查上游是删除了文件还是改了位置。决定继续保留本地副本，就在该条目记 `upstream_removed: true`，
脚本以后跳过它（#668）。否则改用替代文件，或移除本地副本和条目。

脚本以 `accepted_upstream_sha` 为比较基准，没有时用 `upstream_sha_at_import`。所以接受过的变化不会每月重报，升级后不删旧值
则照样报 CHANGED。

裁决后运行 `bash scripts/upstream-drift-check.sh --write-back`，经 PR 提交刷新的清单。所有 CHANGED 都裁决后再关闭跟踪 Issue。

## 两层检查

| | 第一层：脚本比对 | 第二层：代理审计 |
|---|---|---|
| 怎么跑 | `scripts/upstream-drift-check.sh`，不用模型，约几秒 | 人工或代理按需审计，联网查证并对抗验证 |
| 何时 | `.github/workflows/upstream-drift.yml` 每月一次，也可手动触发 | 建议每季度一次，或第一层告警后 |
| 判断什么 | 上游文件在基准提交和最新提交的内容指纹（blob SHA）是否相同 | 落后多少，组件是否失效或被禁用，上游是否归档，破坏性变更是否真的影响 Mercury |
| 结果 | `CLEAN`（没变）、`CHANGED`（变了）、`UPSTREAM_GONE`（上游文件或基准提交已找不到）、`SKIP`（没有比对，原因写在括号里）、`ERROR`（查询上游失败） | `ACTIVE-RISK`、`ACTION-NEEDED`、`ACCEPTABLE-DRIFT`、`DORMANT-OK`、`NOT-STALE`、`UNVERIFIED` |
| 产出 | 有漂移时新建或更新唯一的跟踪 Issue（标签 `upstream-drift`） | 分类报告，不开 Issue，交维护者裁决 |

有 `ERROR` 时这次检查不完整：即使别的条目有漂移，脚本也以 4 退出，不回写日期。工作流报错，结果只写进运行摘要，不新建也不更新跟踪 Issue。排除原因后重跑。

清单里的 `last_drift_check` 是上次人工复核的日期，与当次结果无关。只有本地运行 `--write-back` 才会写入，并经 PR 提交。
GitHub Actions 只告警，绝不回写：它不能推送 `master`。

## 哪些不归第一层

- 间接的 npm、cargo 依赖不进清单。版本由 `package-lock.json`、`Cargo.lock` 钉住，由第二层审计扫描。
- 用户级组件（OMC 插件、`~/.claude/scripts/` 里的模型 ID 等）按 [#259](https://github.com/392fyc/Mercury/issues/259) 处理，不走本仓库 PR。
  第二层只标出，由用户在自己的全局环境更新。
- Argus 基座（冻结的 pr-agent）归 [#498](https://github.com/392fyc/Mercury/issues/498) 的 fork-rebase 专项。本机制只标出落后，不负责升级。

## 升级 Graphify

月度检查时，维护代理查看 [Graphify 发布记录](https://github.com/Graphify-Labs/graphify/releases)，核对许可和相关修复。要升级时，在任务工作树：

1. 运行 `python tools/mercury.py source update graphify --to <sha>`。
2. 同步 `packs/graphify/UPSTREAM.md`、清单和 `tests/tools/test_mercury_install.py` 中 `RepositorySources` 的固定提交。
3. 用候选 CLI 从空目录重建图谱，复验文档引用、代码查询和图页。
4. 按 Mercury 发布流程交付给选装该 pack 的项目。

## 升级 DeerFlow 研究技能

它按原文随 core 分发，下游不需要另装。在任务工作树：

1. 运行 `python tools/mercury.py source update deer-flow --to <sha>`，更新子模块和 `mercury.json`。
2. 把 `tests/tools/test_mercury_install.py` 中 `RepositorySources` 对 DeerFlow 的预期提交改成该 SHA。
3. 从 `sources/deer-flow/` 把 `skills/public/deep-research/SKILL.md` 和 `LICENSE` 复制到 `packs/core/skills/web-research/`，
   分别命名为 `deerflow.md` 和 `LICENSE-deerflow`。
4. 核对这两份文件、技能入口的来源信息和清单，再运行 Mercury 安装器重新生成宿主入口。

首次核对的方法和样本见[首跑记录](https://github.com/392fyc/Mercury/blob/60742c5b7d18cb0f82d335390f06448ac27daff1/docs/02-guides/upstream-drift-routine.md#首跑基线2026-06-24-utc508)。判断当前漂移要重新运行检查并核对清单。
