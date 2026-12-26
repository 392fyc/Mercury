# KB 结构

`docs/` 是 Mercury 的知识库，一个公开的 Obsidian vault。内容分类、索引、状态、删除和任务记录的通用规则在
`packs/kb/docs/kb-conventions.md`，修改前先读它。本页只写 Mercury 特有的部分。框架的理由见[决策](../03-decisions/DEC-2026-12-20-kb-framework.md)。

## 目录对应

| 类别 | 目录 | Mercury 的要求 |
|---|---|---|
| 规则 | [01-rules](../01-rules/README.md) | 共享规则改对应 pack 的源文件。 |
| 指南 | [02-guides](README.md) | 通过路径引用 pack 合同，不重抄。 |
| 决策 | [03-decisions](../03-decisions/README.md) | 登记表就是该目录的 README。 |
| 证据 | [04-research](../04-research/README.md) | 没有被现行规则或决策引用时，下面的 CI 命令会提示。 |

任务中的调研和计划默认留在 Issue，见 [Issue 流程](issue-workflow.md)。详细规格和计划按[工作文档索引](../superpowers/README.md)登记。
交接件和过程日志只放主工作区被忽略的 `.handoff/` 和 `.tmp/<task>/`。

## 公开 vault 的限制

- 不提交 `.obsidian/`、凭据、机器路径或私人项目内容。
- 库内用相对 Markdown 链接。库外文件写成代码文本，用仓库相对路径。其他仓库文件可以用相对链接指向库内。
- 下发的指南不能假定下游有 Mercury 的目录布局。

## 修改与检查

1. 删除或移动页面前，按完整文件名搜索全仓，包括根入口、隐藏配置、模板、测试、脚本和 pack。README 这类重复的文件名再按目录路径搜。
   同时检查标题锚点和 `.mercury/gate.json` 的必读路径。
2. 运行与 CI 相同的检查：

   ```sh
   python -B .mercury/packs/kb/scripts/kb_check.py docs --warn-uncited-evidence 04-research 01-rules 03-decisions
   ```

   结构错误会失败。未引用证据只给提示：核查用途后，让现行规则或决策引用它，或删除并保留固定链接。
   检查通过不能证明文字仍然正确。

## 用 Graphify 查代码和文档的关系

用 `mercury-graphify` 技能，按 `packs/graphify/skills/graphify/SKILL.md` 核对输入范围、刷新并验证图谱。

- 图谱包含 docs、packs、scripts、tests 和 tools，由项目的 `.graphifyignore` 选择。图外入口仍需全文搜索。
- 只读任务直接查源码。可用 `graphify explain cmd_msg_read` 这样的命令查邻接关系，再到当前文件核实。
- 下游按需选装该 pack，自己决定输入范围。版本维护见[上游检查](upstream-drift-routine.md)。
