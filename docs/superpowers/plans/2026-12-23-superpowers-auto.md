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
> | 4 本机命令 | Codex-dev | test-driven-development | A 放行 |
> | 5 必须使用的规则与角色预载 | Codex-dev | test-driven-development | A 放行 |
> | 6 计划派工与清理 | Codex-dev | verification-before-completion | 4、5 |
> | 7 候选实测 | Codex-dev 准备样本并执行涉及 Git 或安装的步骤，Claude 执行其余实测并核对结果 | verification-before-completion | 6 |
> | 审查点 B：完整的 `base..head` | Claude | 同审查点 A | 7，候选冻结 |
> | 8 发布与下游 | Codex-dev 合并，Claude 开下游 Issue 并验收 | finishing-a-development-branch | B 放行 |
>
> 审查期间不改同一工作树。
> 每个任务的 Files 就是可改范围，另加 `python tools/mercury.py apply` 重新生成的文件。提交步骤只由集成者执行：
> `guard.ps1 mark-review` 后经 `scripts/codex/git-safe.ps1` 提交。

**Goal:** 安装或更新 Mercury 后，每个项目自动得到 superpowers 的全部原生能力，适用的技能必须使用，批准的计划能派给 Paseo 席位。

**Architecture:** `tools/mercury.py` 增加一个只读输入、只产出结果的“设置变换”，安装、演练、检查和更新 PR 校验共用它。变换不调用 Git。包在 `pack.json` 声明设置项，锁文件记录写过什么。随包的本机命令只做检查和补缺，规则文本负责“必须使用”和“怎样派工”。

**Tech Stack:** Python 3.12（CI）、标准库 `json` 与 `tomllib`、`unittest`、Git、PowerShell 受控脚本。

**Spec:** [2026-12-23-superpowers-auto-design.md](../specs/2026-12-23-superpowers-auto-design.md)

## Global Constraints

- 插件固定为 7.1.0，提交 `522986dabe61efd8bee711a6ffe30df679cf6195`，市场名 `superpowers-dev`。不修改插件文件。
- `tools/mercury.py` 会被单独取出运行，新代码留在这一个文件内，不新增依赖或旁文件。
- 有冲突时退出码为 1，且不写入任何文件。报告给出文件和项名，不输出项目原有的值。
- 安装器只能写入或删除任务 1 表中列出的键和行，锁文件里的内容也按同一张表校验。项目设置里不写权限规则。
- `.codex/config.toml` 需要 Python 3.11 以上才能处理。版本不足时报错，不猜测内容。
- `superpowers_host.py` 少于 200 行，不压缩排版、不拆文件规避。做不到时先向计划作者反馈。生成后的 `AGENTS.md` 不超过 24,000 字节。
- 调用宿主程序一律设超时，到时结束并回收进程。不需要输入的命令用 `stdin=DEVNULL`：2026-12-23 在终端里直接运行 `codex plugin list --json` 超过 120 秒未返回，关闭标准输入后 1.3 秒返回。Claude 的启动探测是唯一例外，用管道写入一条请求，得到结果或到时限后再关闭。
- 对 Mercury 自己运行 `python tools/mercury.py apply --target .` 和 `check --target .`，下文简称 `apply` 和 `check`。安装器按 Git 暂存区列出包文件，因此新增、删除包文件时的顺序是：暂存源文件、`apply`、暂存生成文件、`check`、提交。
- 不使用 `git submodule deinit`、强制推送或 `--admin`。公开内容不含本机路径和私有项目名。

## Review Focus

1. 开发者的主检出里有一份被忽略的 `.claude/settings.json`，安装在干净的任务工作树里进行。合并后 Git 更新主检出时会静默覆盖被忽略的文件。应当停止并指出该文件（任务 2）。
2. 自动更新 PR 在 CI 里运行，看不到开发者电脑上的被忽略文件。项目忽略规则原来覆盖的设置文件，不得由更新 PR 首次创建（任务 3）。
3. 设置文件使用 CRLF、制表符缩进或没有结尾换行。只应出现声明项的差异（任务 1）。
4. 锁文件被改写，把项目自己的设置冒充为“Mercury 以前写过的项”，例如 `env` 里的另一个变量、另一个插件、整个 `packages`。应当拒绝该锁（任务 1、2）。
5. 同一台电脑上，用户在 `allow-helpers` 之后又改过 Claude 设置。撤销只应去掉命令加入的规则，保留后来的修改（任务 4）。

---

### Task 0: 提交规格与计划

**Files:** `docs/superpowers/specs/2026-12-23-superpowers-auto-design.md`、本计划、两个目录的 `README.md`

- [ ] **Step 1: 用户批准后，计划索引改为 `current`，运行 `kb_check`，提交** `docs(superpowers): approve the automatic setup design and plan (#893)`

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

- [ ] **Step 1: 写失败测试**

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

- [ ] **Step 2: 确认失败**

Run: `python -B -m unittest discover -s tests/tools -p test_mercury_settings.py`
Expected: 失败，`module has no attribute 'edit_json'`

- [ ] **Step 3: 按上面的签名和规则实现**
- [ ] **Step 4: 再次运行，全部通过**
- [ ] **Step 5: 提交** `feat(installer): merge declared project settings without touching the rest (#893)`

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

- [ ] **Step 1: 写失败测试**，夹具沿用 `ExternalTarget`，由 `extra` 包使用上面的声明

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

- [ ] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury_install.py`，失败项只应是新增和改写的测试
- [ ] **Step 3: 实现接入。** `plan` 用读取目标目录的 `read` 调用 `plan_settings`，冲突并入 `P.conflicts`，状态写入锁。读取前用 `check_inside` 和 `is_link` 检查。写入用 `atomic_write`，在锁之前完成。`report_lines` 用 `<动作>: <文件> (managed settings)`。
- [ ] **Step 4: 实现两项只读的本机检查，都不建临时仓库。**
  - `settings_ignore_problems`：把写入后的根 `.gitignore` 和三个目录中的 `.gitignore` 放进临时目录，用目标的 Git 目录和暂存区运行 `git check-ignore`，不按规则写法猜测。三个设置文件不得被忽略，已跟踪的不受忽略规则影响。两个目录必须被忽略。`ignored_paths` 继续检查其余受管路径。
  - `private_settings`：只在安装或演练将首次把某个设置文件纳入管理，且目标中该文件未被跟踪时运行。当前目录中有被忽略的副本时，报告文件和顶层项名。`git worktree list --porcelain` 的其他工作树中有被忽略且未跟踪的副本时，只报告位置，不读内容。目标自己始终检查，不依赖 `git worktree list` 列出它。
- [ ] **Step 5: 重跑 Step 2 的命令和 `test_mercury_settings.py`、`test_mercury.py`、`test_mercury_local.py`，全部通过**
- [ ] **Step 6: 对 Mercury 自己运行** `apply`，再运行 `check`。Expected: `.claude/settings.json` 只增加 `CLAUDE_CODE_SYNC_PLUGIN_INSTALL`，`.codex/config.toml` 和 `.pi/settings.json` 无差异，`.gitignore` 的两行移入段内，`check` 退出 0
- [ ] **Step 7: 提交** `feat(superpowers): let the installer own the host switches (#893)`

### Task 3: 更新 PR 的校验

**Files:**
- Modify: `tools/mercury_update.py`（`raw_changes` 返回值、`validate_update`、PR 正文说明）、`packs/README.md`（更新 PR 可改的文件）
- Test: `tests/tools/test_mercury_update.py`

**Interfaces:**
- Consumes: `inst.plan_settings`、`inst.declared_settings`、`inst.parse_settings_lock`、`inst.CommitSource`。
- Produces: `settings_problems(target, mercury, mb, head, old_doc, new_doc, changes) -> list[str]`；`base_ignored(target, mb, rels) -> set[str]`；`raw_changes` 改为返回 `[(path, old_mode, new_mode)]`，同步修改它的全部调用处。

校验方法：先完成现有的 `source_commit` 格式、发布来源和不回退检查，任何一项不通过就不重算。随后从该提交和基准的 `.mercury/config.json` 选包得到声明，基准文件取自合并基准，旧状态取自旧锁。用 `plan_settings` 重算。四个文件在 head 的字节和新锁的 `settings` 必须与重算结果完全相同，未变化的文件必须等于基准。原有文件的模式不变，新文件为 `100644`。

`base_ignored` 判断基准的忽略规则是否覆盖设置文件：在临时 Git 仓库放入基准的根 `.gitignore` 和 `.claude`、`.codex`、`.pi` 下的 `.gitignore`，关闭全局排除后用 `git check-ignore --no-index`。只有更新工具和测试使用它。

- [ ] **Step 1: 写失败测试**

| 测试 | 断言 |
|---|---|
| `test_an_update_may_carry_the_declared_settings` | 新版本首次声明设置：`publish` 成功，`verify` 退出 0，四个文件在 PR 中 |
| `test_extra_changes_in_settings_files_are_refused` | 分别加入另一个键、一条 `permissions.allow`、段外忽略规则、可执行模式：`verify` 都拒绝并点名文件 |
| `test_a_lock_that_misstates_settings_is_refused` | 只改新锁 `settings` 中的一个值：拒绝。旧锁含表外的键：拒绝 |
| `test_an_update_never_creates_a_settings_file_the_project_ignored` | 基准忽略 `.claude/*` 且没有跟踪设置文件：停止，不推送，提示在本机工作树中运行安装器 |

- [ ] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury_update.py -k settings`
- [ ] **Step 3: 实现，重跑整个 `test_mercury_update.py`，全部通过**
- [ ] **Step 4: 提交** `feat(update): replay managed settings when verifying an update (#893)`
- [ ] **Step 5: 冻结候选，请求审查点 A。** 审查重点：无损编辑、冲突时零写入、锁与忽略规则的越界、更新 PR 夹带内容。放行后再继续任务 4 和 5。

### Task 4: 本机检查与补缺命令

**Files:**
- Create: `packs/superpowers/scripts/superpowers_host.py`
- Rewrite: `packs/superpowers/UPSTREAM.md`；Delete: `packs/superpowers/examples/`（三个文件）
- Modify: `.github/workflows/auto-verify.yml`（把 `tests/superpowers` 加入 `tests/paseo` 所在的两处步骤）
- Test: Create `tests/superpowers/test_superpowers_host.py`；Modify `tests/tools/test_mercury_install.py`（断言 `examples/` 不再安装，已安装的会被删除）

**Interfaces:**
- Produces，在项目根目录运行 `python -B .mercury/packs/superpowers/scripts/superpowers_host.py`：

| 子命令 | 行为 | 退出码 |
|---|---|---|
| `check [--host H] [--retry]` | 只读，只看本机文件和宿主的查询命令，不启动 Claude。报告 `ready`、`missing`、`mismatch` 或 `no-host`。`ready` 表示本机已备齐，不表示当前会话已加载。`--retry` 最多查 3 次，连同宿主命令总共不超过 60 秒 | 全部为 `ready` 或 `no-host` 时 0，否则 1 |
| `repair --host H` | 只处理指定宿主的 `missing`，Claude 即使本机已备齐也探测一次。`mismatch` 先停止并报告，交给升级步骤。产生了可撤销的改动才给出备份编号 | 处理后重新检查，同上 |
| `allow-helpers [--print]` | 核对六个脚本后写入 Claude 用户级放行规则。`--print` 只输出规则，不写入 | 写入、输出或已存在为 0，拒绝为 1 |
| `undo ID` | 撤销一次备份对应的改动 | 成功 0；需要还原整个文件而内容已被他人改动时 1 |

`H` 为 `claude`、`codex`、`pi`、`antigravity`。参数错误或宿主程序超时退出 2。

**固定的判断和动作：**

| 宿主 | 就绪条件 | 补缺 |
|---|---|---|
| Claude | 项目设置有插件开关和自动安装变量，缓存 `plugins/cache/superpowers-dev/superpowers/7.1.0` 的六个脚本校验一致 | 每次都运行启动探测（见下），以探测结果为准。这样也能发现文件齐全但项目未受信任的情况 |
| Codex | `codex plugin list --json` 显示已安装并启用，运行缓存 `plugins/cache/superpowers-dev/superpowers/7.1.0` 校验一致。命令返回的来源目录是市场快照，不能代替缓存 | `codex plugin marketplace upgrade superpowers-dev` |
| Pi | `.pi/git/github.com/obra/superpowers` 的 `HEAD` 等于固定提交 | `pi install -l git:github.com/obra/superpowers@<提交>`。不代替用户信任项目，未信任时说明原因 |
| Antigravity | `agy plugin list --json` 已启用，目录本身是 Git 顶层，`HEAD` 等于固定提交，来源为 `obra/superpowers` 且无改动 | 在临时目录取得固定提交并核对，运行 `agy plugin validate <目录>`，再运行 `agy plugin install <目录>` |

**Claude 启动探测。** Claude 启动时会按项目开关自己补装，所以不需要安装命令。在项目根目录启动 `claude -p --input-format stream-json --output-format stream-json --verbose`，写入一行并刷新：

```json
{"type":"control_request","request_id":"1","request":{"subtype":"initialize"}}
```

技能清单取自 `request_id` 相同的成功应答，之后每个 `commands_changed` 事件带来新的完整清单。清单按名称包含以下全部 15 个技能（前缀 `superpowers:`）时成功，不与缓存目录比较，以免空目录被当成完整：`brainstorming`、`diagnosing-superpowers`、`dispatching-parallel-agents`、`executing-plans`、`finishing-a-development-branch`、`receiving-code-review`、`requesting-code-review`、`subagent-driven-development`、`systematic-debugging`、`test-driven-development`、`using-git-worktrees`、`using-superpowers`、`verification-before-completion`、`writing-plans`、`writing-skills`。只发送这一条请求。`plugin_install` 的 `completed` 只说明下载结束，不作为就绪依据。上限 60 秒，到时仍不完整就报 `missing`，提示检查项目是否已受信任，不算宿主超时。命令不代替用户信任项目。

依据是 2026-12-23 用 2.1.355 的实测，全程不调用模型：

| 环境 | 结果 |
|---|---|
| 全新配置，项目已受信任 | 首次应答 0 个，6.6 秒和 7.6 秒的 `commands_changed` 带来 15 个（后者保留了外层 Claude 会话的环境变量） |
| 同一配置第二次启动 | 0.4 秒的 `commands_changed` 带来 15 个 |
| 全新配置，项目未受信任 | 首次应答 0 个，20 秒内没有后续事件 |
| 正常配置，项目自己没有安装记录 | 约 1 秒的首次应答就有 15 个 |

`claude plugin list` 不能用来判断：它会列出其他项目的安装记录，随启动补装的插件又不出现在列表里。信任按 Git 主仓库根目录记录。

**失败还原和撤销的对象：**

| 宿主 | 本次可能新增或改变的内容 | 失败或撤销时 |
|---|---|---|
| Claude | 共享缓存；项目设置和用户设置应当不变 | 与 Codex 相同：缓存保留并说明。设置文件被改变时还原并报错 |
| Codex | 共享缓存；用户 `config.toml` 应当不变 | 用户配置被改变时还原并报错。缓存由所有项目共用，保留并说明，项目开关由安装器管理 |
| Pi | `.pi/git/` 检出；命令可能改写 `.pi/settings.json` | 先核对设置文件，再用 `pi remove -l` 移除本次新增的检出，然后还原被这条命令改写的设置文件 |
| Antigravity | 用户级插件目录 | 原来没有时用 `agy plugin uninstall superpowers` 移除 |
| 放行规则 | Claude 用户设置中的规则 | 只删除本次新增的规则，原来就有的相同规则保留 |

还原整个文件前，先确认内容仍是命令刚写完时的内容。已被他人改动时停止，保留现状并给出备份位置。放行规则不还原整个文件，按本次新增的条目逐条撤销，后来的无关改动不影响撤销。超时后先重新检查实际状态，再按上表处理。

- 六个脚本在固定提交中的 SHA-256，核对前把 CRLF 折成 LF：

```text
subagent-driven-development/scripts/sdd-workspace   3cfcc391e7239daa7818c234f524ef076b8a588a9805cb297d52ae4f5fb3b8d6
subagent-driven-development/scripts/sdd-repo        6f8256a776968d394bae679572e41ce572fd45c72074b98f9a8eb8b4f160e06f
subagent-driven-development/scripts/task-brief      bb37c1394cbe6509b0cdcacc775fe1cb7e854405892f36c4be1b17025094961b
subagent-driven-development/scripts/review-package  de0843ce7daa96ef261240557771a86c39a9356d42f1548939c50c6fbc29cbae
executing-plans/scripts/task-start                  285c5126779fb5c30456ab3c1808999c7707cb0c8c31bd012bf634b8641937b5
executing-plans/scripts/task-done                   0b25f331d6e49af337ebec5602cf7eed03f7aa557fb111c044fd05025cfe9e33
```

- 放行规则每个脚本两条，路径用正斜杠：`Bash(bash <路径> *)` 和 `Bash(bash "<路径>" *)`。
- `allow-helpers` 读取用户设置、项目设置和 `settings.local.json` 的 `deny`、`ask`。任何规则能匹配将放行的命令，包括 `Bash`、`Bash(*)` 和目录通配，或者无法判断时，都不写入，并说明是哪一条。`repair` 从不修改权限。
- 备份放在 `~/.mercury/backups/superpowers/<UTC 时间>/`，`manifest.json` 记录原有状态、改动后的校验值和本次新增的内容。写入后重新读取核对。
- 设置位置遵守 `CLAUDE_CONFIG_DIR` 和 `CODEX_HOME`。

- [ ] **Step 1: 写失败测试**，用临时用户目录和 `PATH` 中的假宿主程序，假程序记录收到的参数

| 测试 | 断言 |
|---|---|
| `test_ready_hosts_are_left_alone` | 四个宿主就绪：`check` 退出 0，`repair` 只调用查询命令和 Claude 启动探测，不建备份 |
| `test_missing_plugins_use_the_host_command` | 每个宿主收到的参数与上表一致，其他宿主没有被调用 |
| `test_a_failed_repair_undoes_only_its_own_changes` | 假 `pi` 建立检出并改写设置后失败，它的 `remove` 也会改写设置：检出移除，设置文件还原。原来已有的检出保留 |
| `test_claude_is_judged_by_what_it_loads` | 假 `claude` 按上述协议应答：立即给出完整清单；先给旧清单，`completed` 之后才以 `commands_changed` 给出完整清单；始终缺少一个技能；缓存和应答都为空；只有 `started`，之后没有事件。结果依次为 `ready`、`ready`、`missing`、`missing`、`missing`，后三种提示检查信任，进程都已回收 |
| `test_check_never_starts_claude` | `check` 不调用 `claude`。只有其他项目的安装记录时仍按缓存和项目设置判断。在任务工作树中运行结果相同 |
| `test_a_codex_repair_that_touches_user_config_is_reverted` | 用户配置字节还原，退出 1 |
| `test_a_hanging_host_times_out` | 假程序不退出：短超时后退出 2，并点名宿主。`--retry` 总时长不超过上限 |
| `test_another_version_is_reported_not_replaced` | 四个宿主的其他版本都报 `mismatch`，内容不变，退出 1 |
| `test_allow_helpers_writes_exact_rules_once` | 恰好 12 条，均不含通配目录；原有键和规则保留；第二次运行不变 |
| `test_allow_helpers_refuses_changed_scripts_and_denials` | 任一脚本多一个字节，或 `deny`、`ask` 含 `Bash`、脚本目录通配、`task-done`，或规则在 `settings.local.json`：设置不变，退出 1 |
| `test_an_installed_but_denied_plugin_changes_nothing` | 插件就绪且存在明确拒绝：`repair` 和 `allow-helpers` 后所有设置字节不变 |
| `test_undo_keeps_earlier_and_later_rules` | 原来已有其中一条，放行后又加入另一条规则：`undo` 只去掉本次新增的 11 条 |

- [ ] **Step 2: 确认失败** `python -B -m unittest discover -s tests/superpowers`
- [ ] **Step 3: 实现，重跑通过，确认文件少于 200 行**
- [ ] **Step 4: 重写 `UPSTREAM.md`，不超过 80 行。** 只含：来源与固定版本，安装器写入哪些项，四个子命令的用法，放行范围和 `task-done` 的风险，各宿主的有效限制，升级步骤（版本号、固定提交、`pack.json`、六个校验值、技能名单、`upstream-manifest.json`，撤回旧路径的放行规则，处理 `mismatch`，再重测），移除说明。移除说明写明：项目手工删除开关会在下次 `apply` 时写回，改成其他值会报冲突并停止更新；只有以后的 Mercury 版本停止声明时，安装器才会移除。用户级内容用 `undo` 或宿主自己的卸载命令移除，但打开已受信任的项目时宿主可能再次自动安装。`#helper-permissions` 标题保留，`workflow.md` 引用它。
- [ ] **Step 5: 删除 `examples/`，按全局约束的顺序运行 `apply` 和 `check`，安装器测试通过**
- [ ] **Step 6: 提交** `feat(superpowers): check and repair the plugin on this computer (#893)`

### Task 5: 必须使用的规则与角色预载

**Files:**
- Modify: `tools/mercury.py`（`ROLE_SECTIONS`、`parse_role`、`role_claude`）、`packs/core/roles/dev.md`、`packs/README.md`（角色字段）
- Modify: `packs/superpowers/agents.md`、`packs/superpowers/docs/workflow.md`、`packs/core/docs/mercury-task-contract.md:10-11`、`AGENTS.md`（项目自有段的 Execution）、`.codex/config.toml`（`developer_instructions`）、`packs/paseo/docs/peer-start-prompt.md:10`、`docs/02-guides/git-flow.md:73-74`
- Test: `tests/tools/test_mercury.py`

**Interfaces:**
- Produces: 角色源 `claude.skills`，写作双引号字符串，名称以逗号分隔，每个匹配 `^[a-z0-9-]+(:[a-z0-9-]+)?$`。输出为 `skills: ["a", "b"]`，位于 `permissionMode` 之后。`codex` 段不接受此字段。

- [ ] **Step 1: 写失败测试** `test_role_skills_are_preloaded_on_claude_only`：两个名称按顺序输出；空名称、重复名称、换行、`codex.skills` 都报错；没有此字段的角色输出不变
- [ ] **Step 2: 确认失败** `python -B -m unittest discover -s tests/tools -p test_mercury.py -k role`
- [ ] **Step 3: 实现，重跑通过**
- [ ] **Step 4: 修改 `dev.md`。** `claude` 段加 `skills: "superpowers:test-driven-development, superpowers:verification-before-completion"`。正文加：

```markdown
## Skills

Use `superpowers:test-driven-development` for behavior changes and `superpowers:verification-before-completion` before
reporting. Load `superpowers:systematic-debugging` before fixing a fault. Load them yourself where the host has not
preloaded them. If a skill is unavailable, say so in the report.
```

- [ ] **Step 5: `packs/superpowers/agents.md` 改为以下全文**

```markdown
## Native Superpowers

Before starting a task, check the Superpowers skills. Load each one that applies and follow it before acting. Subagents
do the same for their own task. Follow `.mercury/packs/superpowers/docs/workflow.md` for team work and Git limits.
If your session has no Superpowers skills, follow “If the skills are missing” in that workflow. Never skip them silently.
When a team spec is needed, get it reviewed and approved before planning. Only the PR integrator writes Git.
Never use a helper script to run a forbidden command.
```

- [ ] **Step 6: 对齐其他文本。** 任务合同写成 “Check the Superpowers skills before starting and load each one that applies, in subagents too. Project and host limits still apply.”。`AGENTS.md` 的 Execution、Codex 说明、席位启动提示和 `git-flow.md` 使用同一含义。`workflow.md` 三处修改：
  - 新增 “If the skills are missing” 一节，按顺序写：运行 `check --host <自己的宿主> --retry` 等待后台下载；仍为 `missing` 时，有写权限的席位运行 `repair --host <自己的宿主>`；`ready` 只说明本机已备齐，因此还要恢复或重开会话，确认能列出技能；仍没有时，有写权限的 Claude 席位再运行一次 `repair --host claude` 查明是否未受信任，然后报告原因。只读角色，以及受项目限制的角色只报告，由有权限的席位处理。权限拒绝、`ask`、角色和项目限制不靠补装或改权限绕过。`allow-helpers` 需要该电脑用户的明确同意，别人的同意不能代替。
  - “may load applicable skills” 改为必须检查并加载。
  - 网页草图改为 “Offer the visual companion the way the skill describes. Telemetry stays off through `SUPERPOWERS_DISABLE_TELEMETRY=1`. The installer sets it for Claude Code. Set it in the environment on other hosts before starting the companion.”
- [ ] **Step 7: 检查。** `git grep -n -i -E "may load|load .*skills|load by"` 逐条检查，不留“可以加载技能”的旧说法。这句话可能跨行，搜索词因此不要求出现完整句子。`apply` 和 `check` 通过，`AGENTS.md` 不超过 24,000 字节
- [ ] **Step 8: 提交** `feat(superpowers): require applicable skills in every session and role (#893)`

### Task 6: 计划派工与清理

**Files:**
- Modify: `packs/superpowers/docs/workflow.md`、`packs/paseo/docs/mercury-dispatch.md:50-54`、`packs/core/docs/mercury-harness-ownership.md`（“The Mercury area”、“Everything else” 及其前面）
- Rewrite: `docs/03-decisions/DEC-2026-12-23-superpowers.md`
- Modify: `docs/03-decisions/README.md:8`、`packs/README.md:558-568`、`README.md:52,66,91,102,151`、`AGENTS.md:87`、`docs/02-guides/architecture.md`、`docs/01-rules/principles.md`（P3）、`docs/superpowers/plans/README.md`

- [ ] **Step 1: `workflow.md` 的 “Mercury assignment” 模板改为表格**，列为任务、席位、技能、文件、检查、依赖，并在其后加入：

```markdown
After the user approves the plan, the integrator sends one Paseo request for each task that belongs to another seat and
names the skill, files, checks and starting commit in the body. The integrator does its own tasks locally. Tasks may run
at the same time when their dependencies are met and their files do not overlap. Freeze a candidate while it is reviewed
or accepted. The seat returns its result, evidence and the plugin's own task record. The integrator checks them, commits
changes or settles a read-only result, updates the plan and sends the next task. A result that fails goes back to its seat.
```

- [ ] **Step 2: 派工规则只加一句**，指向 `workflow.md` 的这一段，不重复内容，不新增消息字段
- [ ] **Step 3: 所有权指南。** “The Mercury area” 的清单加入：三个设置文件中锁所记录的项，以及 `.gitignore` 的 Mercury 段，其余内容仍归项目。“Everything else” 的 “configuration” 同步注明这一例外。再加入长期规则：

```markdown
## Cleaning up after an update

When an update replaces a workflow, Mercury removes its own files. The project's agent removes the rest in the project's
next pull request: duplicated or outdated instructions, switches and scripts that the project wrote itself. Search the
project for the old names and record what remains and why. The adoption is complete only after that search.
```

- [ ] **Step 4: 重写决定。** 不超过 30 行：superpowers 随 Mercury 自动配置；安装器管理哪些项；Mercury 只增加团队分工、受控 Git 和独立审查；用户级放行的范围和风险；尚未验证的内容；链接到 #893 的批准记录。删除 `subagent-dev` 迁移和 “Projects own activation”。
- [ ] **Step 5: 修改平行表述**，把 “Host activation is project-owned” 和 “inert examples” 改为安装器管理。README 不再称 `.claude/settings.json` 只有权限规则。P3、`AGENTS.md:87` 和 `README.md:102` 写明：选装包可以单独移除；`superpowers` 及其项目开关随 Mercury 下发，Mercury 没有按项目退出的选项。
- [ ] **Step 6: 检查。** 对全仓库运行 `git grep -n -i "superpowers\|subagent-dev\|inert example\|activation is project"`，逐条确认有现行用途，把结论写进 PR。`python -B .mercury/packs/kb/scripts/kb_check.py docs`、`apply` 后 `check`、`scripts/toolcall-xml-lint.sh` 和 `python scripts/ci/check-test-coverage.py` 通过
- [ ] **Step 7: 提交** `docs(superpowers): connect plans to dispatch and remove pilot leftovers (#893)`

### Task 7: 候选实测

**Files:** 只写工作树内被忽略的 `.tmp/893-accept/`。结果写到 Issue，不含本机路径。

安装器只接受已发布的提交。Codex-dev 在 `.tmp/893-accept/` 内克隆候选，只在这个独立克隆里把 `refs/remotes/origin/master` 指向候选，做法与现有测试夹具相同，并确认真实仓库的 `origin/master` 没有变化。不对真实项目这样做。

- [ ] **Step 1: 准备（Codex-dev）。** 全新项目和带有原有设置的项目各一个，只运行安装器。为各宿主备好全新的配置目录
- [ ] **Step 2: 加载。** Claude 席位测 Claude（`-p` 和交互界面）和 Pi（`--approve`，不调用模型，读取技能列表）。Codex-dev 测 Codex：新会话，以及缺插件时创建、下载完成后恢复的旧会话。Expected: 各 15 个技能
- [ ] **Step 3: 本机命令（Codex-dev）。** 不使用第 2 步已经自动装好的环境，也不改动用户正在使用的插件
  - 每个宿主从独立的、已确认缺插件的样本开始：Claude 用新的 `CLAUDE_CONFIG_DIR`，Codex 用新的 `CODEX_HOME`，Pi 用没有 `.pi/git/` 检出的项目，Antigravity 用临时的 `USERPROFILE` 和 `HOME`（已实测此时列表为空）。样本先按宿主的要求信任项目
  - 启动宿主之前先用缓存或检出目录证明缺插件。依次运行 `repair` 到 `ready`、再次 `repair` 无变化，有备份编号的再 `undo`，然后回读状态。Claude 和 Codex 按任务 4 的表保留共享缓存。另让一次安装中途失败，核对还原结果。实际行为与任务 4 的两张表不符时，修改实现或文档
  - 在新的 `CLAUDE_CONFIG_DIR` 中运行 `allow-helpers`，再 `undo` 并核对。然后写入一条拒绝规则再运行一次，确认设置字节不变
- [ ] **Step 3b: 在宿主会话内运行辅助脚本。** 由宿主自己执行 `sdd-workspace`，在普通终端运行不算。隔离目录没有登录，也不复制凭据，因此用已登录的正常环境
  - Claude（Claude 席位）：在已登录环境运行 `allow-helpers --print`，得到指向正常缓存的规则，不写入用户设置。在测试项目中依次测四种会话：没有规则时被拦下；用 `--settings` 传入规则后可以运行；另一目录的同名脚本仍被拦下；加入明确拒绝后不能运行。`--settings` 会与已有设置合并，第一种会话若没有被拦下，说明已有权限干扰，对照无效，先查明原因
  - Codex 和 Antigravity（Codex-dev）：按各自的沙箱和权限方式运行，记录是否需要确认
  - Pi：需要模型，并入第 5 步。没有运行就记为未通过
- [ ] **Step 4: 自然触发（Claude）。** Claude、Codex、Antigravity 各开两个新会话，一个请求修复小错误，一个请求设计小功能，提示中不提技能。Paseo 启动的 Claude 和 Codex 会话同样检查。从会话记录确认先加载了 `systematic-debugging` 或 `brainstorming`。Claude 和 Codex 用 `tools/harness_monitor/`，其他宿主直接查记录
- [ ] **Step 5: Pi 的付费推理（Claude）。** 先向用户说明模型和预计费用。同意后做同样的修复和设计两类请求，并让它运行一次 `sdd-workspace`。没有运行就记为“未通过，未运行”
- [ ] **Step 6: 开发子代理（Claude）。** `mercury-dev` 完成一个不提交的小改动，记录中先有失败的测试，后有通过。另在没有插件的环境启动它，确认角色仍能运行并报告缺少技能
- [ ] **Step 7: 团队任务。** 用本计划自身作证：规格、计划、审查点 A 和实测交回的请求与记录
- [ ] **Step 8: 冻结。** 在 Issue 逐项记录验收 1 至 6 的结果，有遗漏先报告原因，不临时加规则。勾选计划步骤，提交全部需入库的内容，再运行一次 `apply` 和 `check`，然后请求审查点 B。B 的结果返回后补记到 Issue。B 之后新增的内容除豁免路径外都要复审

### Task 8: 发布与下游

- [ ] **Step 1: PR。** 正文引用 #893，含 `KB:` 行和逐项证据，注明解决 #900 的遥测条目。CI、Argus、审查点 B 全部通过后，由集成者按 PR 规程合并。先把必要证据记到 Issue，核对并清理工作树里的 `.tmp/spike/`、`.tmp/893-codex-readtest/`、`.tmp/893-accept/`、`.superpowers/` 和 `.pi/git/`，再收回工作树
- [ ] **Step 2: 本机放行。** Claude 在这台电脑运行 `allow-helpers`（用户 2026-12-23 已同意），把备份编号和撤销命令记到 #893。再运行 `check`，四个宿主都应为 `ready`
- [ ] **Step 3: 下游更新。** 两个装有 `deploy` 包的项目走自动更新 PR。Argus 没有这个包，由该项目的代理从已发布提交运行 `apply --source-commit <提交>`，再走项目自己的 PR。更新被拦下时，由该项目的代理按提示处理，不绕过
- [ ] **Step 4: 下游清理。** 在每个项目搜索 `superpowers`、`subagent-dev`、`subagent-driven` 和旧示例路径，各开一个 Issue，附实际清单和保留理由。由该项目的代理完成
- [ ] **Step 5: 收尾。** 验收 7 要求每个已接入项目都收到发行版并完成清理。通过后更新 #900 的遥测条目，关闭 #893。本计划和规格在下一批 PR 中按知识库规则移除，持久结论已在决定中

没有远端的项目，等它自己的未提交工作完成后再接入，不阻塞 #893 关闭。
