# KB 结构

Mercury 的知识库是本仓库的 `docs/`，同时是一个 Obsidian vault。它在 #718 中由私有的 Mercury_KB vault 以审计后的当前快照并入；旧仓库保持私有并归档，保存完整历史和未公开的材料。2026-10-31 起（#736）它遵循 kb pack 的约定（`.mercury/packs/kb/docs/kb-conventions.md`），原 `.mercury/docs/` 的指南并入 `docs/02-guides/`；原方向文档中仍有效的部分收编进 `01-rules/principles.md`，其余过时内容已删除。

| 路径 | 内容 |
|------|------|
| `docs/README.md` | 入口：现行规则 → 当前进度 → 决策登记；根目录只放这一个文件 |
| `docs/00-progress/` | 当前进度：未完成的总 Issue 和下一步 |
| `docs/01-rules/` | 现行规则；`principles.md` 收编自原 `DIRECTION.md` |
| `docs/02-guides/` | 工作指南：Git、worktree、Issue、上游导入、本文件 |
| `docs/03-decisions/` | 决策登记（`README.md`）与仍然有效的决策记录 |
| `docs/04-research/` | 研究报告；`mercury/` 是 Mercury 专题系列，含 `articles/`、`incidents/` |

## 维护规则

- **每个目录有索引**：目录的 `README.md` 说明用途和先读哪篇，并在带“Status/状态”列的表格里列出本目录每篇文档的状态，只有 `current`（现行）和 `draft`（草稿）两种。新增文档时同一 PR 加一行。
- **随任务一起推进**：研究、决策和设计说明与它解释的代码改动在同一个任务 worktree 中修改、在同一个 PR 中交付。PR 描述写 `KB:` 行，列出更新或删除的文档，没有影响就写 `KB: no impact` 和理由；`guard.ps1 pre-merge` 会检查这一行。
- **过时即删除**：改动规则、决策或进度时，在同一 PR 里更新 `01-rules/`、`00-progress/` 或 `03-decisions/README.md`，并删除因此过时或错误的文档、规则和登记行，连同指向它们的链接。不保留“已取代”或“历史”标记，也不设归档目录：代理靠搜索和链接找文档，看不到状态标记，留下的旧文会被当成现行内容读到。旧文需要引用时，用固定提交的永久链接（`https://github.com/392fyc/Mercury/blob/<sha>/<路径>`）；用户原话写进对应的 Issue 或 PR。
- **检查**：`python -B .mercury/packs/kb/scripts/kb_check.py docs`，CI 在每个 PR 上运行。它检查每篇文档里的每个链接（包括 `[[wikilink]]`），指向已删除文件的链接会报错。
- **读写方式**：代理直接读写当前工作树的 `docs/`。Obsidian 可以打开主 checkout 的 `docs/` 浏览已合并内容。在 Obsidian 中编辑时，关掉“设置 → 文件与链接 → `Use [[Wikilinks]]`”，让它写标准 Markdown 链接。
- **公开边界**：本仓库公开。`docs/` 中不得出现凭据、本机绝对路径（用 `<repo-root>`、`<workspace>` 等占位）、家庭或私有基础设施细节、私有项目内容和个人信息。`docs/.obsidian/` 整体被 Git 忽略（插件 `data.json` 含 API 密钥）。
- **引用写法**：`docs/` 内提到 `docs/` 以外的仓库文件时写代码格式的仓库相对路径（如 `AGENTS.md`、`packs/README.md`），不写 Markdown 链接，因为 Obsidian 只能打开 vault 内的文件；Mercury 自身其他文件用相对链接指向 `docs/<路径>`；会被安装到下游项目的 pack 文档写 “Mercury `docs/<路径>`”，避免与下游项目自己的 `docs/` 混淆。
- **研究过程状态**：研究流程的机器状态写在被忽略的 `.research/state/`，不进入 `docs/`。

## 用 Graphify 查代码和文档的关系

Mercury 用 [Graphify](https://github.com/Graphify-Labs/graphify) 在本机按需生成结构图。项目根目录的 `.graphifyignore` 选择源代码、pack、文档和测试。每个 checkout 的产物保存在 Git 忽略的 `graphify-out/`。

### 打开图谱

用已初始化的固定子模块安装 CLI（`uv tool install --from ./sources/graphify graphifyy`），或调用与 `mercury.json` 固定提交一致的独立安装。若命令未加入 PATH，把以下 `graphify` 换成可执行文件的完整路径。

```sh
graphify update . --no-cluster
graphify cluster-only . --no-label
```

在要浏览的 checkout 根目录依次运行这两条命令，再打开 `graphify-out/graph.html`。Windows PowerShell 可用 `Invoke-Item -LiteralPath .\graphify-out\graph.html`。网页里的搜索框接受文件名、标题或函数名。选中节点后沿连线看邻居，在侧栏查看源文件；要查行号，用下面的 `explain` 或 `section`。图页从 unpkg 加载绘图库，离线时可读同目录的 `GRAPH_REPORT.md`，也可直接使用下列 CLI 查询。建图、分组与 CLI 查询均在本地执行。

### 查关联文档和实现

```sh
graphify explain mercury-dispatch.md
graphify path mercury-dispatch.md peer-start-prompt.md --undirected
graphify section "Dispatching agents in Paseo" --max-chars 1200
graphify explain cmd_msg_read
```

第一条列出派发指南的引用关系，可找到 pack 入口和同行启动提示词。第二条验证两份文档的直接引用。第三条按标题读取派发指南开头，第四条从消息读取命令找到 `validate_message`。查询结果中的 `EXTRACTED` 是解析到的结构关系，`INFERRED` 是推断关系。根据路径和行号回到原文核对。只知道中文问题时，先用 `rg` 找到对应的文件名、章节标题或代码标识符，再用图谱追关系。

### 维护图谱

- **刷新数据**　在主 checkout 快进后、任务工作树的源码或文档改动后，准备查询前运行 `graphify update . --no-cluster`。要更新 HTML 或报告，再运行 `graphify cluster-only . --no-label`。大规模删改后如工具拒绝写入更小的图，确认删改符合预期，再用 `graphify update . --no-cluster --force`。工作树各自刷新，不跨 checkout 复用产物。
- **检查上游版本**　做项目的[月度上游检查](upstream-drift-routine.md)时，人工查看 [Graphify 发布记录](https://github.com/Graphify-Labs/graphify/releases)，核对许可及相关修复。需要升级时，在任务工作树使用 `python tools/mercury.py source update graphify --to <sha>` 更新固定版本，同步来源库存测试的期望提交。用候选 CLI 重建一个空图，再复验打开图页、文档引用和函数查询，符合项目的独立审查流程后合并。

## 交接文档

交接（handoff）文档是临时工作态，不进入 `docs/`。交接技能默认使用被忽略的 `<主 checkout>/.handoff/`。
