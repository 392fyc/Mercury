# superpowers 自动配置与 Paseo 整合 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Mercury assignment** (takes precedence over REQUIRED SUB-SKILL above).
> Issue: [#893](https://github.com/392fyc/Mercury/issues/893). Integrator: Codex-dev. Spec review: Codex-dev. Plan author and reviewer seat: Claude.
> 起始提交：`77b0381062eec2438592d9443d017427d494d3f8`，分支 `feature/893-superpowers-auto-codex`。
>
> | 任务 | 席位 | 技能 | 依赖 |
> |---|---|---|---|
> | 0 提交规格与计划 | Codex-dev | 无 | 用户批准本计划 |
> | 1 设置变换、2 安装器接入、3 更新校验 | Codex-dev | test-driven-development | 依次进行 |
> | 审查点 A：任务 1 至 3 的提交范围 | Claude | 按 requesting-code-review 的审查标准 | 3，候选冻结 |
> | 4 插件边界、旧示例退役与 Git 文件监视 | Codex-dev | test-driven-development | A 放行 |
> | 5 必须使用的规则与角色预载 | Codex-dev | test-driven-development | A 放行 |
> | 6 计划派工与清理 | Codex-dev | verification-before-completion | 4、5 |
> | 7 候选实测 | Codex-dev 准备样本并验证 Codex 和 Antigravity，Claude 验证 Claude、Pi 和自然触发并核对结果 | verification-before-completion | 6 |
> | 审查点 B：完整的 `base..head` | Claude | 同审查点 A | 7，候选冻结 |
> | 8 发布与下游 | Codex-dev 合并，Claude 开下游 Issue 并验收 | finishing-a-development-branch | B 放行 |
>
> 审查期间不改同一工作树。
> 每个任务的 Files 就是可改范围，另加 `python tools/mercury.py apply` 重新生成的文件。提交步骤只由集成者执行：
> `guard.ps1 mark-review` 后经 `scripts/codex/git-safe.ps1` 提交。

**Goal:** 安装或更新 Mercury 后，各项目自动得到 superpowers 的原生项目设置和团队规则，适用的技能必须使用，批准的计划能派给 Paseo 席位。

**Architecture:** `tools/mercury.py` 增加一个只读输入、只产出结果的“设置变换”，安装、演练、检查和更新 PR 校验共用它。变换不调用 Git。包在 `pack.json` 声明设置项，锁文件记录写过什么。团队规则规定适用技能的使用和派工。用户于 2026-12-23 决定，插件的安装和维护由本机用户负责。

**Tech Stack:** Python 3.12（CI）、标准库 `json` 与 `tomllib`、`unittest`、Git、PowerShell 受控脚本。

**Spec:** [2026-12-23-superpowers-auto-design.md](../specs/2026-12-23-superpowers-auto-design.md)

## Global Constraints

- 插件固定为 7.1.0，提交 `522986dabe61efd8bee711a6ffe30df679cf6195`，市场名 `superpowers-dev`。不修改插件文件。
- `tools/mercury.py` 会被单独取出运行，新代码留在这一个文件内，不新增依赖或旁文件。
- 有冲突时退出码为 1，且不写入任何文件。报告给出文件和项名，不输出项目原有的值。
- 安装器只能写入或删除任务 1 表中列出的键和行，锁文件里的内容也按同一张表校验。项目设置里不写权限规则。
- `.codex/config.toml` 需要 Python 3.11 以上才能处理。版本不足时报错，不猜测内容。
- 生成后的 `AGENTS.md` 不超过 24,000 字节。
- 宿主实测设置明确时限，到时结束并回收测试进程。不需要输入的命令关闭标准输入。
- 对 Mercury 自己运行 `python tools/mercury.py apply --target .` 和 `check --target .`，下文简称 `apply` 和 `check`。安装器按 Git 暂存区列出包文件，因此新增、删除包文件时的顺序是：暂存源文件、`apply`、暂存生成文件、`check`、提交。
- 不使用 `git submodule deinit`、强制推送或 `--admin`。公开内容不含本机路径和私有项目名。

## Review Focus

1. 开发者的主检出里有一份被忽略的 `.claude/settings.json`，安装在干净的任务工作树里进行。合并后 Git 更新主检出时会静默覆盖被忽略的文件。应当停止并指出该文件（任务 2）。
2. 自动更新 PR 在 CI 里运行，看不到开发者电脑上的被忽略文件。项目忽略规则原来覆盖的设置文件，不得由更新 PR 首次创建（任务 3）。
3. 设置文件使用 CRLF、制表符缩进或没有结尾换行。只应出现声明项的差异（任务 1）。
4. 锁文件被改写，把项目自己的设置冒充为“Mercury 以前写过的项”，例如 `env` 里的另一个变量、另一个插件、整个 `packages`。应当拒绝该锁（任务 1、2）。
5. Claude 辅助脚本只按核对过的完整路径放行，其他目录的同名脚本不应被放行（任务 7）。

---

### Task 0: 提交规格与计划

**Files:** `docs/superpowers/specs/2026-12-23-superpowers-auto-design.md`、本计划、两个目录的 `README.md`

- [x] **Step 1: 用户批准后，计划索引改为 `current`，运行 `kb_check`，提交** `docs(superpowers): approve the automatic setup design and plan (#893)`

### Task 1: 设置变换

**Files:**
- Modify: `tools/mercury.py`（放在 `atomic_write` 之后）
- Test: Create `tests/tools/test_mercury_settings.py`

**Interfaces:**
- Consumes: 现有 `BuildError`、`nl_of`。
- Produces:

```python
# "<sha>" 只匹配 40 位小写十六进制，其余必须逐字相同
MANAGED_SETTINGS = {
    ".claude/settings.json": {
        ("extraKnownMarketplaces", "superpowers-dev"): {"source": {"source": "github", "repo": "obra/superpowers", "ref": "<sha>"}},
        ("enabledPlugins", "superpowers@superpowers-dev"): True,
        ("env", "CLAUDE_CODE_SYNC_PLUGIN_INSTALL"): "1",
        ("env", "SUPERPOWERS_DISABLE_TELEMETRY"): "1"},
    ".codex/config.toml": {
        ("marketplaces", "superpowers-dev", "source_type"): "git",
        ("marketplaces", "superpowers-dev", "source"): "https://github.com/obra/superpowers.git",
        ("marketplaces", "superpowers-dev", "ref"): "<sha>",
        ("plugins", "superpowers@superpowers-dev", "enabled"): True},
    ".pi/settings.json": {("packages",): "git:github.com/obra/superpowers@<sha>"}}   # 数组中的一个成员
IGNORE_REL = ".gitignore"
IGNORE_LINES = ("/.superpowers/", "/.pi/git/", "!/.claude/settings.json", "!/.codex/config.toml", "!/.pi/settings.json")
# state: {"files": {rel: [{"path": [str, ...], "value": 值}]}, "ignore": [行]}；锁里的 state 另有 "created": [rel]
def check_settings(state, what) -> dict            # 校验并返回规范化的 state，不合格抛 BuildError
def edit_json(text, old, new, what) -> str         # old/new: 该文件上次与这次的条目
def edit_toml(text, old, new, what) -> str
def edit_ignore(text, old, new, what) -> str       # old/new: 行的列表
class SettingsPlan: files, actions, lock, conflicts
def plan_settings(read, declared, recorded) -> SettingsPlan
```

`read(rel)` 返回 `bytes` 或 `None`。`files` 是 `{rel: bytes | None}`，只含有变化的文件，`None` 表示删除。`actions` 是 `[(rel, "create" | "update" | "adopt" | "delete")]`。`adopt` 只在锁中还没有该项时出现。

**固定的变换规则：**

- `check_settings` 同时校验 `pack.json` 的声明和锁：完整的键、值的形状、忽略行都必须在上面的表中，`created` 只能是这四个文件。旧锁可以记录不同的提交，不能记录表外的内容。以后其他包使用此机制时扩展这张表。
- 每项的现值有四种情况：不存在则写入；等于新值则接管；等于锁中旧值则更新；其他情况是冲突。
- Pi 的数组成员取字符串本身或对象的 `source`，去掉 `git:`、`https://`、末尾的 `.git` 和 `@版本` 后，与 `github.com/obra/superpowers` 完全相等才算同一来源。同一来源出现两个，或是带其他设置的对象，是冲突。名称相近的其他仓库不受影响。
- 不再声明的旧项：现值等于锁值才删除，已不存在则忽略，否则冲突。因删除而变空的容器一并删除。
- JSON 按成员的文本位置插入、替换或删除，沿用所在对象的缩进和文件换行。新文件用两个空格缩进和 LF。用 `object_pairs_hook` 拒绝重复键，现有的 `parse_json` 不检查这一点。
- TOML 只改写标准表头下的单行键，新表加在文件末尾。内联表或点号写法的值相同时接管。这种写法以后需要升级或移除时报冲突并保留锁记录，不静默漏管。
- 每次编辑后重新解析，结果必须等于“原数据只应用声明项”。不相等、有重复键、有 JSON 注释、有 BOM 或不是 UTF-8 时都是冲突。
- `.gitignore` 段以 `# MERCURY:BEGIN (managed by Mercury, do not edit)` 开始，以 `# MERCURY:END` 结束，中间固定为 `IGNORE_LINES`，首次加在文件末尾。首次写入时删除段外与这五行完全相同的行，注释保留。段内容与锁不一致时冲突。锁中没有记录、文件里恰好有一段内容相同时接管；移除时两个标记都已不在，视为已移除。
- 三条例外总是写入，不按项目现状推导。原来没有忽略这些文件时它们不起作用（2026-12-23 实测）。
- 安装器创建的文件，移除后只剩空对象或空白时删除。

- [x] **Step 1: 写失败测试**

```python
def test_json_keeps_everything_else(self):
    new_entry = [{"path": ["env", "SUPERPOWERS_DISABLE_TELEMETRY"], "value": "1"}]
    for eol, indent in (("\n", "  "), ("\r\n", "\t")):
        old = ('{\n%s"permissions": {"deny": ["Bash(x)"]},\n%s"env": {"A": "1"}\n}' % (indent, indent)).replace("\n", eol)
        new = T.edit_json(old, [], new_entry, "s")
        self.assertEqual(json.loads(new), {"permissions": {"deny": ["Bash(x)"]},
                                           "env": {"A": "1", "SUPERPOWERS_DISABLE_TELEMETRY": "1"}})
        self.assertIn('"permissions": {"deny": ["Bash(x)"]}', new)
        self.assertEqual(new.count("\r\n"), new.count("\n") if eol == "\r\n" else 0)
        self.assertFalse(new.endswith("\n"))
        self.assertEqual(T.edit_json(new, new_entry, [], "s"), old)
def test_toml_keeps_comments_neighbours_and_later_tables(self):
    old = '# top\n[plugins."superpowers@superpowers-dev"] # mine\nenabled = true\nextra = 1\n\n[agents]\nn = 2\n'
    entry = [{"path": ["plugins", "superpowers@superpowers-dev", "enabled"], "value": True}]
    self.assertEqual(T.edit_toml(old, [], entry, "t"), old)                       # 接管
    self.assertEqual(T.edit_toml(old, entry, [], "t"), old.replace("enabled = true\n", ""))
```

同一文件再加以下测试：

| 测试 | 断言 |
|---|---|
| `test_a_different_value_is_a_conflict_that_hides_it` | 受管键的现值为 `"secret-x"`：冲突含文件和键名，不含 `secret-x`，`files == {}` |
| `test_upgrade_follows_the_lock` | 锁和现值为旧提交、声明为新提交：更新。现值为第三个提交：冲突 |
| `test_pi_package_forms` | 相同字符串接管；旧提交按锁更新；对象写法和两个同源成员冲突；`github.com/obra/superpowers-extra` 保持不动 |
| `test_toml_inline_table` | 值相同时原文不变；值不同、升级或移除时冲突 |
| `test_unreadable_input_is_a_conflict` | JSON 注释、重复键、BOM、非 UTF-8、损坏的 TOML 各产生一条冲突 |
| `test_ignore_block` | 段外相同行移入段内；手改段内容冲突；CRLF 保留 |
| `test_created_files_are_removed_when_empty` | 自建文件移除后值为 `None`；原有的 `{}` 文件保留 |
| `test_second_run_changes_nothing` | 用第一次的 `files` 和 `lock` 再算一次：`files == {}`、`actions == []`，`lock` 相同 |
| `test_only_the_table_is_accepted` | 声明或锁中出现 `["env", "OTHER"]`、另一个插件、整个 `packages` 数组、短提交号、其他忽略行、表外的 `created`：都抛 `BuildError` |

- [x] **Step 2: 确认失败**

Run: `python -B -m unittest discover -s tests/tools -p test_mercury_settings.py`
Expected: 失败，`module has no attribute 'edit_json'`

- [x] **Step 3: 按上面的签名和规则实现**
- [x] **Step 4: 再次运行，全部通过**
- [x] **Step 5: 提交** `feat(installer): merge declared project settings without touching the rest (#893)`

### Task 2: 接入安装器并声明 superpowers 的设置

**Files:**
- Modify: `tools/mercury.py`（`load_pack` 附近、`parse_lock`、`plan`、`managed_paths`、`report_lines`、`dry_report`、`run`、模块说明）
- Modify: `packs/superpowers/pack.json`、`packs/README.md`（`pack.json` 字段和锁字段说明）
- Test: `tests/tools/test_mercury_install.py`

**Interfaces:**
- Consumes: 任务 1 的 `check_settings`、`plan_settings`。
- Produces: `declared_settings(src, selected) -> state`；`parse_settings_lock(data) -> state`（没有字段时为空）；锁的可选顶层字段 `settings`；`Plan.settings`（`SettingsPlan`）；`settings_ignore_problems(target, written) -> list[str]`；`private_settings(target, rels) -> list[str]`。`parse_lock` 仍返回二元组，`read_lock` 和 `mercury_update.lock_of` 的调用处另取 `settings`。

`packs/superpowers/pack.json` 增加：

```json
"settings": {
  "files": {
    ".claude/settings.json": [
      {"path": ["extraKnownMarketplaces", "superpowers-dev"], "value": {"source": {"source": "github", "repo": "obra/superpowers", "ref": "522986dabe61efd8bee711a6ffe30df679cf6195"}}},
      {"path": ["enabledPlugins", "superpowers@superpowers-dev"], "value": true},
      {"path": ["env", "CLAUDE_CODE_SYNC_PLUGIN_INSTALL"], "value": "1"},
      {"path": ["env", "SUPERPOWERS_DISABLE_TELEMETRY"], "value": "1"}
    ],
    ".codex/config.toml": [
      {"path": ["marketplaces", "superpowers-dev", "source_type"], "value": "git"},
      {"path": ["marketplaces", "superpowers-dev", "source"], "value": "https://github.com/obra/superpowers.git"},
      {"path": ["marketplaces", "superpowers-dev", "ref"], "value": "522986dabe61efd8bee711a6ffe30df679cf6195"},
      {"path": ["plugins", "superpowers@superpowers-dev", "enabled"], "value": true}
    ],
    ".pi/settings.json": [
      {"path": ["packages"], "value": "git:github.com/obra/superpowers@522986dabe61efd8bee711a6ffe30df679cf6195"}
    ]
  },
  "ignore": ["/.superpowers/", "/.pi/git/", "!/.claude/settings.json", "!/.codex/config.toml", "!/.pi/settings.json"]
}
```

- [x] **Step 1: 写失败测试**，夹具沿用 `ExternalTarget`，由 `extra` 包使用上面的声明

| 测试 | 断言 |
|---|---|
| `test_settings_install_check_and_second_run` | 三个设置文件和 `.gitignore` 段写入；`check` 退出 0；第二次 `wrote 0, deleted 0` 且字节不变 |
| `test_a_lock_without_settings_adopts_hand_made_values` | 先用无声明的提交安装，手写相同值，再 `apply`：文件只多出缺少的项，`created` 为空 |
| `test_dry_run_reports_the_same_settings_result` | 演练列出的文件、动作、冲突与真实运行一致，且不写入 |
| `test_a_settings_conflict_writes_nothing` | 一项冲突：退出 1，整个快照不变，包文件也没有写 |
| `test_removing_the_pack_removes_only_its_settings` | 从 `packs` 去掉 `extra`：声明项消失，项目自己的键还在，自建的空文件被删 |
| `test_an_ignored_private_copy_stops_the_install` | 被忽略且未跟踪的 `.claude/settings.json` 含 `{"env": {"TOKEN": "secret-x"}}`：退出 1，输出含文件名和 `env`，不含 `secret-x`，文件不变 |
| `test_a_private_copy_in_another_worktree_stops_the_install` | 同一文件只存在于主检出，安装目标是另一个工作树：同样停止 |
| `test_a_private_copy_elsewhere_does_not_block_check_or_later_updates` | 设置文件已受跟踪后，另一个旧工作树里有私人副本：`check` 和再次 `apply` 正常 |
| `test_a_lock_cannot_reach_other_settings` | 锁里写入 `["permissions", "deny"]` 或 `["env", "OTHER"]`：退出 2，快照不变 |
| `test_ignore_rules_are_judged_as_written` | `.claude/*`、`*.json`、`.git/info/exclude` 和全局排除覆盖设置文件：安装成功。这些用例预先跟踪或精确放行其他受管路径，只让设置文件命中忽略规则。原规则覆盖 `settings.local.json` 时，它仍被忽略。其他受管路径（如 `.claude/agents/mercury-dev.md`）仍被忽略时，照旧停止。`.claude/` 或 `.claude/.gitignore` 覆盖它：停止并指出规则。段后另有规则重新忽略设置文件，或放出 `/.superpowers/`：`check` 报告 |
| `test_a_linked_settings_file_is_refused` | 设置文件是链接：停止。系统不允许建链接时跳过 |

把 `test_apply_adds_superpowers_to_an_existing_core_only_project` 改为断言：原有有效设置保留、四个文件含声明项、`check` 退出 0。它现在给设置文件写入 `project owned\n`，改用有效内容。

- [x] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury_install.py`，失败项只应是新增和改写的测试
- [x] **Step 3: 实现接入。** `plan` 用读取目标目录的 `read` 调用 `plan_settings`，冲突并入 `P.conflicts`，状态写入锁。读取前用 `check_inside` 和 `is_link` 检查。写入用 `atomic_write`，在锁之前完成。`report_lines` 用 `<动作>: <文件> (managed settings)`。
- [x] **Step 4: 实现两项只读的本机检查，都不建临时仓库。**
  - `settings_ignore_problems`：把写入后的根 `.gitignore` 和三个目录中的 `.gitignore` 放进临时目录，用目标的 Git 目录和暂存区运行 `git check-ignore`，不按规则写法猜测。三个设置文件不得被忽略，已跟踪的不受忽略规则影响。两个目录必须被忽略。`ignored_paths` 继续检查其余受管路径。
  - `private_settings`：只在安装或演练将首次把某个设置文件纳入管理，且目标中该文件未被跟踪时运行。当前目录中有被忽略的副本时，报告文件和顶层项名。`git worktree list --porcelain` 的其他工作树中有被忽略且未跟踪的副本时，只报告位置，不读内容。目标自己始终检查，不依赖 `git worktree list` 列出它。
- [x] **Step 5: 重跑 Step 2 的命令和 `test_mercury_settings.py`、`test_mercury.py`、`test_mercury_local.py`，全部通过**
- [x] **Step 6: 对 Mercury 自己运行** `apply`，再运行 `check`。Expected: `.claude/settings.json` 只增加 `CLAUDE_CODE_SYNC_PLUGIN_INSTALL`，`.codex/config.toml` 和 `.pi/settings.json` 无差异，`.gitignore` 的两行移入段内，`check` 退出 0
- [x] **Step 7: 提交** `feat(superpowers): let the installer own the host switches (#893)`

### Task 3: 更新 PR 的校验

**Files:**
- Modify: `tools/mercury_update.py`（`raw_changes` 返回值、`validate_update`、PR 正文说明）、`packs/README.md`（更新 PR 可改的文件）
- Test: `tests/tools/test_mercury_update.py`

**Interfaces:**
- Consumes: `inst.plan_settings`、`inst.declared_settings`、`inst.parse_settings_lock`、`inst.CommitSource`。
- Produces: `settings_problems(target, mercury, mb, head, old_doc, new_doc, changes) -> list[str]`；`base_ignored(target, mb, rels) -> set[str]`；`raw_changes` 改为返回 `[(path, old_mode, new_mode)]`，同步修改它的全部调用处。

校验方法：先完成现有的 `source_commit` 格式、发布来源和不回退检查，任何一项不通过就不重算。随后从该提交和基准的 `.mercury/config.json` 选包得到声明，基准文件取自合并基准，旧状态取自旧锁。用 `plan_settings` 重算。四个文件在 head 的字节和新锁的 `settings` 必须与重算结果完全相同，未变化的文件必须等于基准。原有文件的模式不变，新文件为 `100644`。

`base_ignored` 判断基准的忽略规则是否覆盖设置文件：在临时 Git 仓库放入基准的根 `.gitignore` 和 `.claude`、`.codex`、`.pi` 下的 `.gitignore`，关闭全局排除后用 `git check-ignore --no-index`。只有更新工具和测试使用它。

- [x] **Step 1: 写失败测试**

| 测试 | 断言 |
|---|---|
| `test_an_update_may_carry_the_declared_settings` | 新版本首次声明设置：`publish` 成功，`verify` 退出 0，四个文件在 PR 中 |
| `test_extra_changes_in_settings_files_are_refused` | 分别加入另一个键、一条 `permissions.allow`、段外忽略规则、可执行模式：`verify` 都拒绝并点名文件 |
| `test_a_lock_that_misstates_settings_is_refused` | 只改新锁 `settings` 中的一个值：拒绝。旧锁含表外的键：拒绝 |
| `test_an_update_never_creates_a_settings_file_the_project_ignored` | 基准忽略 `.claude/*` 且没有跟踪设置文件：停止，不推送，提示在本机工作树中运行安装器 |

- [x] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury_update.py -k settings`
- [x] **Step 3: 实现，重跑整个 `test_mercury_update.py`，全部通过**
- [x] **Step 4: 提交** `feat(update): replay managed settings when verifying an update (#893)`
- [x] **Step 5: 冻结候选，请求审查点 A。** 审查重点：无损编辑、冲突时零写入、锁与忽略规则的越界、更新 PR 夹带内容。放行后再继续任务 4 和 5。

### Task 4: 插件边界、旧示例退役与 Git 文件监视

**Files:** `packs/superpowers/UPSTREAM.md`、`packs/superpowers/examples/`、`tools/mercury.py`、
`tests/tools/test_mercury_install.py`、本计划和对应设计稿。

依据用户 2026-12-23 的决定，Mercury 只管理项目开关和团队规则，不负责安装或修复插件。

- [x] **Step 1: 先写失败测试。** 已安装的旧示例随更新删除。仓库启用 `core.fsmonitor` 时，安装器的 Git 进程不启用它，仓库原有配置保持不变。
- [x] **Step 2: 实现。** 删除三个示例文件。给 `tools/mercury.py` 的所有 Git 命令加 `-c core.fsmonitor=false`，避免 Windows 新仓库启动文件监视器时卡住。
- [x] **Step 3: 重写 `UPSTREAM.md`。** 不超过 80 行，写清来源、许可证与固定提交、项目设置、Antigravity 由本机用户安装、六个辅助脚本的放行限制和风险、维护者更新固定版本的范围。保留 `#helper-permissions`。
- [x] **Step 4: 验证。** 暂存源文件，再运行 `apply` 和 `check`，运行 `python -B -m unittest discover -s tests/tools -p test_mercury_install.py`。
- [x] **Step 5: 提交** `fix(installer): retire plugin examples and disable Git filesystem monitoring (#893)`

### Task 5: 必须使用的规则与角色预载

**Files:**
- Modify: `tools/mercury.py`（`ROLE_SECTIONS`、`parse_role`、`role_claude`）、`packs/core/roles/dev.md`、`packs/README.md`（角色字段）
- Modify: `packs/superpowers/agents.md`、`packs/superpowers/docs/workflow.md`、`packs/core/docs/mercury-task-contract.md:10-11`、`AGENTS.md`（项目自有段的 Execution）、`.codex/config.toml`（`developer_instructions`）、`packs/paseo/docs/peer-start-prompt.md:10`、`docs/02-guides/git-flow.md:73-74`
- Test: `tests/tools/test_mercury.py`

**Interfaces:**
- Produces: 角色源 `claude.skills`，写作双引号字符串，名称以逗号分隔，每个匹配 `^[a-z0-9-]+(:[a-z0-9-]+)?$`。输出为 `skills: ["a", "b"]`，位于 `permissionMode` 之后。`codex` 段不接受此字段。

- [x] **Step 1: 写失败测试** `test_role_skills_are_preloaded_on_claude_only`：两个名称按顺序输出；空名称、重复名称、换行、`codex.skills` 都报错；没有此字段的角色输出不变
- [x] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury.py -k role`
- [x] **Step 3: 实现，重跑通过**
- [x] **Step 4: 修改 `dev.md`。** `claude` 段加 `skills: "superpowers:test-driven-development, superpowers:verification-before-completion"`。正文加：

```markdown
## Skills

Use `superpowers:test-driven-development` for behavior changes and `superpowers:verification-before-completion` before
reporting. Load `superpowers:systematic-debugging` before fixing a fault. Load them yourself where the host has not
preloaded them. If a skill is unavailable, say so in the report.
```

- [x] **Step 5: `packs/superpowers/agents.md` 改为以下全文**

```markdown
## Native Superpowers

Before starting a task, check the Superpowers skills. Load each one that applies and follow it before acting. Subagents
do the same for their own task. Follow `.mercury/packs/superpowers/docs/workflow.md` for team work and Git limits.
If your session has no Superpowers skills, follow “If the skills are missing” in that workflow. Never skip them silently.
When a team spec is needed, get it reviewed and approved before planning. Only the PR integrator writes Git.
Never use a helper script to run a forbidden command.
```

- [x] **Step 6: 对齐其他文本。** 任务合同写成 “Check the Superpowers skills before starting and load each one that applies, in subagents too. Project and host limits still apply.”。`AGENTS.md` 的 Execution、Codex 说明、席位启动提示和 `git-flow.md` 使用同一含义。`workflow.md` 三处修改：
  - “If the skills are missing” 写明缺少技能时请用户恢复或新开会话再查。代理手工遵守工作流，不自行启动会话，不改设置或权限。Claude Code 的四个只读角色遵循角色文件，不报告技能缺失。
  - “may load applicable skills” 改为必须检查并加载。
  - 网页草图改为 “Offer the visual companion the way the skill describes. Telemetry stays off through `SUPERPOWERS_DISABLE_TELEMETRY=1`. The installer sets it for Claude Code. Set it in the environment on other hosts before starting the companion.”
- [x] **Step 7: 检查。** `git grep -n -i -E "may load|load .*skills|load by"` 逐条检查，不留“可以加载技能”的旧说法。这句话可能跨行，搜索词因此不要求出现完整句子。`apply` 和 `check` 通过，`AGENTS.md` 不超过 24,000 字节
- [x] **Step 8: 提交** `feat(superpowers): require applicable skills in every session and role (#893)`

### Task 6: 计划派工与清理

**Files:**
- Modify: `packs/superpowers/docs/workflow.md`、`packs/paseo/docs/mercury-dispatch.md:50-54`、`packs/core/docs/mercury-harness-ownership.md`（“The Mercury area”、“Everything else” 及其前面）
- Rewrite: `docs/03-decisions/DEC-2026-12-23-superpowers.md`
- Modify: `docs/03-decisions/README.md:8`、`packs/README.md:558-568`、`README.md:52,66,91,102,151`、`AGENTS.md:87`、`docs/02-guides/architecture.md`、`docs/01-rules/principles.md`（P3）、`docs/superpowers/plans/README.md`

- [x] **Step 1: `workflow.md` 的 “Mercury assignment” 模板改为表格**，列为任务、席位、技能、文件、检查、依赖，并在其后加入：

```markdown
After the user approves the plan, the integrator hands each task that belongs to another seat to that seat
and names the skill, files, checks and starting commit. With Paseo, send one request per task.
The integrator does its own tasks locally. Tasks may run at the same time when their dependencies are met
and their files do not overlap. Freeze a candidate while it is reviewed or accepted. The seat returns its
result, evidence and the plugin's own task record. The integrator checks them, commits changes or settles
a read-only result, updates the plan and sends the next task. A result that fails goes back to its seat.
```

- [x] **Step 2: 派工规则只加一句**，指向 `workflow.md` 的这一段，不重复内容，不新增消息字段
- [x] **Step 3: 所有权指南。** “The Mercury area” 的清单加入：三个设置文件中锁所记录的项，以及 `.gitignore` 的 Mercury 段，其余内容仍归项目。“Everything else” 的 “configuration” 同步注明这一例外。再加入长期规则：

```markdown
## Cleaning up after an update

When an update replaces a workflow, Mercury removes its own files. The project's agent removes the rest in the project's
next pull request: duplicated or outdated instructions, switches and scripts that the project wrote itself. Search the
project for the old names and record what remains and why. The adoption is complete only after that search.
```

- [x] **Step 4: 重写决定。** 不超过 30 行：superpowers 随 Mercury 自动配置；安装器管理哪些项；Mercury 只增加团队分工、受控 Git 和独立审查；用户级放行的范围和风险；尚未验证的内容；链接到 #893 的批准记录。删除 `subagent-dev` 迁移和 “Projects own activation”。
- [x] **Step 5: 修改平行表述**，把 “Host activation is project-owned” 和 “inert examples” 改为安装器管理。README 不再称 `.claude/settings.json` 只有权限规则。P3、`AGENTS.md:87` 和 `README.md:102` 写明：选装包可以单独移除；`superpowers` 及其项目开关随 Mercury 下发，Mercury 没有按项目退出的选项。
- [x] **Step 6: 检查。** 对全仓库运行 `git grep -n -i "superpowers\|subagent-dev\|inert example\|activation is project"`，逐条确认有现行用途，把结论写进 PR。`python -B .mercury/packs/kb/scripts/kb_check.py docs`、`apply` 后 `check`、`scripts/toolcall-xml-lint.sh` 和 `python scripts/ci/check-test-coverage.py` 通过
- [x] **Step 7: 提交** `docs(superpowers): connect plans to dispatch and remove pilot leftovers (#893)`

### Task 7: 候选实测

实测结果记在 [#893](https://github.com/392fyc/Mercury/issues/893)。第 4 步的六个直接启动会话已通过，
候选冻结后再验证由 Paseo 启动的 Claude 和 Codex 会话。第 5 步的 Pi 付费推理待用户同意。

**Files:** 只写工作树内被忽略的 `.tmp/893-accept/`。结果写到 Issue，不含本机路径。

安装器只接受已发布的提交。Codex-dev 在 `.tmp/893-accept/` 内克隆候选，只在这个独立克隆里把 `refs/remotes/origin/master` 指向候选，做法与现有测试夹具相同，并确认真实仓库的 `origin/master` 没有变化。不对真实项目这样做。

- [x] **Step 1: 准备（Codex-dev）。** 全新项目和带有原有设置的项目各一个，只运行安装器。为各宿主备好全新的配置目录
- [x] **Step 2: 加载。** 用全新配置目录验证每个项目。Claude 席位测 Claude 非交互启动（`-p`、流式输入）和 Pi（`--approve`，不调用模型）。Claude 终端界面由本机用户按项目安装一次后，检查主检出和关联工作树。Codex-dev 测 Codex 新会话及下载完成后恢复的旧会话。预期均能列出 15 个技能。
- [x] **Step 3: 宿主内运行辅助脚本。** 每个宿主实际运行一次 `sdd-workspace`。Codex-dev 测 Codex、Antigravity，Claude 席位测 Claude 和 Pi。Pi 并入第 5 步。Claude 另测其他目录的同名脚本不会被放行。不复制凭据，不改用户设置。
- [ ] **Step 4: 自然触发（Claude）。** Claude、Codex、Antigravity 各开两个新会话，一个请求修复小错误，一个请求设计小功能，提示中不提技能。Paseo 启动的 Claude 和 Codex 会话同样检查。从会话记录确认先加载了 `systematic-debugging` 或 `brainstorming`。Claude 和 Codex 用 `tools/harness_monitor/`，其他宿主直接查记录
- [ ] **Step 5: Pi 的付费推理（Claude）。** 先向用户说明模型和预计费用。同意后做同样的修复和设计两类请求，并让它运行一次 `sdd-workspace`。没有运行就记为“未通过，未运行”
- [x] **Step 6: 开发子代理（Claude）。** `mercury-dev` 完成一个不提交的小改动，记录中先有失败的测试，后有通过。另在没有插件的环境启动它，确认角色仍能运行并报告缺少技能
- [x] **Step 7: 团队任务。** 用本计划自身作证：规格、计划、审查点 A 和实测交回的请求与记录
- [ ] **Step 8: 冻结。** 在 Issue 逐项记录验收 1 至 6 的结果，有遗漏先报告原因，不临时加规则。勾选计划步骤，提交全部需入库的内容，再运行一次 `apply` 和 `check`，然后请求审查点 B。B 的结果返回后补记到 Issue。B 之后新增的内容除豁免路径外都要复审

### Task 8: 发布与下游

- [ ] **Step 1: PR。** 正文引用 #893，含 `KB:` 行和逐项证据，注明解决 #900 的遥测条目。CI、Argus、审查点 B 全部通过后，由集成者按 PR 规程合并。先把必要证据记到 Issue，核对并清理工作树里的 `.tmp/spike/`、`.tmp/893-codex-readtest/`、`.tmp/893-accept/`、`.superpowers/` 和 `.pi/git/`，再收回工作树
- [ ] **Step 2: 本机放行。** 合并后由 Claude 席位按本机用户的单独同意手工加入规则。先核对六个脚本与固定提交一致，备份设置，保留原有规则，只写完整路径，在 #893 记录核对结果和还原方法，不公开本机路径。
- [ ] **Step 3: 下游更新。** 两个装有 `deploy` 包的项目走自动更新 PR。Argus 没有这个包，由该项目的代理从已发布提交运行 `apply --source-commit <提交>`，再走项目自己的 PR。更新被拦下时，由该项目的代理按提示处理，不绕过
- [ ] **Step 4: 下游清理。** 在每个项目搜索 `superpowers`、`subagent-dev`、`subagent-driven` 和旧示例路径，各开一个 Issue，附实际清单和保留理由。由该项目的代理完成
- [ ] **Step 5: 收尾。** 验收 7 要求每个已接入项目都收到发行版并完成清理。通过后更新 #900 的遥测条目，关闭 #893。本计划和规格在下一批 PR 中按知识库规则移除，持久结论已在决定中

没有远端的项目，等它自己的未提交工作完成后再接入，不阻塞 #893 关闭。
