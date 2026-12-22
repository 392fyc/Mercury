# KB 结构

从[任务入口](../README.md)查首读文件和权威来源。任务进度查 GitHub Issue，执行与验证按
[任务记录](issue-workflow.md)追溯。框架的理由和适用边界见[决策](../03-decisions/DEC-2026-12-20-kb-framework.md)。

## 给内容选位置

| 读者的问题 | 正本 | 写法 |
|---|---|---|
| 必须遵守什么 | [规则](../01-rules/README.md) | 简短约束、范围、决策来源。共享规则改对应 pack 源文件。 |
| 怎么操作和验证 | [指南](README.md) | 步骤、检查和失败后的处理。通过路径引用 pack 合同。 |
| 为什么这样定 | [决策](../03-decisions/README.md) | 有效裁决、日期、用户原话及来源。简短退役可只用登记表一行。 |
| 怎样复核结论 | [证据](../04-research/README.md) | 只留现行规则或决策引用、还能核查的材料。写清版本、方法、结果和限制。 |

任务中的调研和计划默认留在 Issue。合并文档时把结论和适用限制带到唯一正本，并引用原文的固定提交。
选用 `superpowers` 包的项目在 Issue 保留简要计划与进度，详细规格和计划按[工作文档索引](../superpowers/README.md)登记。
交接件和过程日志仅按项目约定放在主工作区被忽略的 `.handoff/` 和 `.tmp/<task>/`。

## 修改与检查

1. 在任务工作树修改文档和对应实现。每个目录的 README 记录何时读、状态及子目录链接。
   只有现行和草稿两种状态。删除过时内容、无用索引和所有失效链接，不在库内存档。
2. 删除或移动前按完整文件名查全仓，包括根入口、隐藏配置、模板、测试、脚本和 pack。
   对重复的 README 文件名再查目录路径。检查标题锚点和 `.mercury/gate.json` 的必读路径。
3. `docs/` 是公开的 Obsidian vault。库内用相对 Markdown 链接，库外文件用仓库相对路径的代码文本。
   其他仓库文件可用相对链接指向库内。下发的指南不能假定下游有 Mercury 的目录布局。
   关闭 Obsidian 的 Use Wikilinks，勿提交 `.obsidian/`、凭据、机器路径或私人项目内容。
4. 与 CI 一样执行以下命令。未引用证据只给提示，核查用途后由现行规则或决策引用，或删除并保留固定链接。
   结构错误仍会失败。检查通过不能证明文字仍然正确。

```sh
python -B .mercury/packs/kb/scripts/kb_check.py docs --warn-uncited-evidence 04-research 01-rules 03-decisions
```

## 用 Graphify 查代码和文档的关系

用 `mercury-graphify` 按 `packs/graphify/skills/graphify/SKILL.md` 核对输入范围、刷新并验证图谱。
项目的 `.graphifyignore` 选择 docs、packs、scripts、tests 和 tools。图外入口仍需全文搜索。
只读任务直接查源码。可用 `graphify explain cmd_msg_read` 查邻接关系，再到当前文件核实。
下游按需选装该 pack，自己决定输入范围。版本维护见[上游检查](upstream-drift-routine.md)。
