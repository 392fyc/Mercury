---
name: web-research
description: |
  回答需要外部查证的问题、综合多个来源，或实现依赖当前 API、SDK、CLI 和包版本时主动使用。用户只描述第三方工具的异常时也要检索上游社区。复杂调查使用 ByteDance DeerFlow 的深度研究方法。
user-invocable: true
upstream_source: "https://github.com/bytedance/deer-flow/tree/95bc9a402fbfef0218ce6f47cfc612864c31f8ea/skills/public/deep-research"
upstream_sha: "95bc9a402fbfef0218ce6f47cfc612864c31f8ea"
upstream_license: "MIT"
cherry_picked_in: 850
cherry_picked_at: "2026-12-02"
---

# 网络查证

调查第三方异常时，从实际版本、平台和症状提取检索词。查维护方文档，并到上游的 Issues、Discussions 或发布记录找相同症状，打开相关原文。报告哪些条件吻合、哪些不同，以及本机证据能否确认原因。没有找到匹配案例时，说明查过哪里、用过哪些关键词。

需要比较多个来源、解释矛盾或综合社区案例时，先阅读本目录的 [DeerFlow 深度研究方法](deerflow.md)，再按照问题需要执行其中的步骤。文中的 `web_search` 和 `web_fetch` 对应当前宿主的搜索和打开网页能力。简单的版本查询可以直接查官方注册表。

## 核验方式

- 优先查产品维护方的官方文档、发行说明和更新记录；包名、版本与发布状态以官方注册表为准。官方仓库可作补充。
- 记录能直接支持关键结论的来源链接，以及页面显示的版本或日期。区分资料明确说明的内容与基于资料的推断。
- 上游源码本身不能证明某版本已发布，也不能单独证明实际运行行为。
- 来源缺失、冲突或无法访问时，将相关说法标为 UNVERIFIED，并简述原因；不要编造链接或声称已验证。
- 证据足以支持本任务的决定后即可停止。列出仍未解决的问题；不设固定搜索次数或机械通过门槛。

## 结果

将来源放在相关结论旁，说明证据适用的版本或时间范围。
