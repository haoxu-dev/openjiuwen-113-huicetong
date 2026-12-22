# 一键上架到 openJiuwen Agentic Hub（已真实发布）

> **质量优先口径（不凑数）**：1 个已合并文档 PR（jiuwenswarm#12151）+ 5 个修复 PR 在审（skillhub !381/#364 `17176dd`、!382/#365 `724d7cc`、!387/#378 `70a8ae9`、!390/#383 修 #286 路径规范化绕过与 #285 验活会话释放，23 项本地测试；另 agent-security !247/#336 修 fetch 类工具 SSRF 内网/回环 IP 字面量放行 #168，43 项回归，静态检查/UT SUCCESS、CLA 已签；原 AI 审查曾「未发现问题」，P1（未指定 IPv4 例外）已修并推 `ad1df44`（CI 绿、AI 复审待跑）、审查人已指派、open 待审）。Hub **19 条记录仅清单事实**（5 条审核中不计入已上架：2 MCP、1 专家、1 专家团、1 Plugin），**14 件已公开 APPROVED**。优先突出可复用通用资产（policy-doc-parser / policy-rule-dsl / openjiuwen-asset-lint / Plugin toolkit 工具），不把 19 当成绩堆标题。GitCode issue #7828 / GitHub #14498 已 ACCEPTED。

Skill 包已通过官方 CLI 校验（`agentichub validate` → Plugin validation passed）并打包，随后通过 GitCode OAuth 在 Agentic Hub 完成真实发布。本文件只记录已复现的事实，不含任何 Token 或凭证。

## 真实发布结果（可复现）

- 平台：`https://agentichub.openjiuwen.com/`
- 登录方式：GitCode OAuth，账号 `TurboBrz`
- Skill 包名：`huicetong-policy-matcher`
- 版本：`v1.0.0`（2026-12-21 公开 API 复核最新公开版为 `v1.1.0`）
- 显示名：惠策通政策匹配
- 发布类型：Skill（平台识别结果也是 Skill）
- plugin_id：`1c09526b10d24e899446635762f5350a`
- 详情页：`https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a`
- 个人中心：`https://agentichub.openjiuwen.com/profile`
- 当前状态（2026-12-21 公开 API 复核）：`latest_version=1.1.0`、`moderation_status=APPROVED`、`publish_result=publish_success`、`visibility=public`，已公开上架、出现在公开列表中
- 可见性：公开（已在公开市场列表中，`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / total=1；现场指标 装机7/点赞0/收藏0/浏览1，以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准）

发布回执原文：

> 「huicetong-policy-matcher」v1.0.0 成功上传，已进入审核；私有Skill通过后不会进入公开市场，公开Skill通过后将在市场展示。请前往个人中心查看审核状态。（plugin_id：1c09526b10d24e899446635762f5350a）

社区贡献：发布过程中发现的「切换发布类型清空表单」问题已作为 feature issue 提交至 `https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828`（GitCode API 实测 `state=open`、`issue_state=ACCEPTED`，已受理并指派维护者 zhaohengfei，issue 仍开放；截至 2026-12-19 尚无修复 PR；2026-12-20 已提交修复 PR：`https://gitcode.com/openJiuwen/skillhub/pull/381`（GitHub 镜像 `https://github.com/openJiuwen-ai/skillhub/pull/364`），状态 open、待审），未写成已合并。
社区 PR：就社区既有 issue #3523（提出者非本队）提交的修复 PR `https://gitcode.com/openJiuwen/jiuwenswarm/pull/12151`（1 个文件 +7/−7，文档类改动）已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。
在审修复 PR：`https://gitcode.com/openJiuwen/skillhub/pull/381` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/364`（2026-12-20 提交，分支 fix/publish-keep-form-on-type-switch，首版 0541a3e、按 AI 评审意见修订 17176dd；open、待审，未合并；GitHub CLA 已签）。
在审修复 PR（2）：`https://gitcode.com/openJiuwen/skillhub/pull/382` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/365`（2026-12-20 提交，分支 fix/skill-frontmatter-duplicate-role-ids，提交 724d7cc；修复服务端重复角色 id 校验；bot 审查未发现问题；open、待审，未合并）。
专家资产（审核中）：`huicetong-policy-advisor`（惠策通·政策申报核对专家）v1.0.0，plugin_id `763e6f4a63de4679b2ac9899457ee7c9`；`agentichub validate` 通过，2026-12-20 18:5x 提交，个人中心实读「审核中 · 公开」（公开接口 total=0，通过前不计入已上架）。
专家团资产（审核中）：`huicetong-policy-team`（惠策通·政策申报核对专家团）v1.0.0，plugin_id `f6a7dc14b0bf4598919996120b66c29c`；`agentichub validate` 通过，2026-12-20 20:59 提交，个人中心实读「审核中 · 公开」（公开接口 total=0，通过前不计入已上架）；4 个角色（巡库 / 画像匹配 / 材料草稿 / 合规复核）+ 配套 `huicetong-policy-matcher` Skill。

批量新增并保留（2026-12-21，8 件代码型资产，均审核中 · 公开）：6 个 Skill（`huicetong-policy-article-lookup`、`huicetong-enterprise-profile-extractor`、`huicetong-material-checklist`、`huicetong-policy-change-diff`、`huicetong-policy-citation-auditor`、`huicetong-tax-incentive-calculator`）、2 个 SwarmSkill（`huicetong-policy-application-swarm`、`huicetong-tax-risk-review-swarm`）；全部 `agentichub validate` 通过并各自 selftest 通过。同批 10 件仅人设说明、无代码与自测的候选（8 专家 / 2 专家团）已从 Hub 主动删除，不凑数量。个人中心曾共 13 条记录；2026-12-21 又新增并保留第二批 5 件通用代码型资产（3 Skill：`gov-policy-doc-parser`、`policy-rule-dsl`、`openjiuwen-asset-lint`；1 SwarmSkill：`policy-evidence-review-swarm`；1 MCP 连接器：`gov-policy-rulebook-mcp`），全部 validate + selftest 通过；个人中心曾共 18 条记录（10 Skill / 4 SwarmSkill / 2 连接器 / 1 专家 / 1 专家团）；2026-12-21 公开 API 复核 14 件已公开 APPROVED（10 Skill + 4 SwarmSkill），另 4 条（2 MCP + 1 专家 + 1 专家团）尚未公开/待审；清单/plugin_id 见 `docs/ecosystem_new_assets_20261221.json`。

第 6 类 Plugin 资产（2026-12-21 晚新增，审核中 · 公开）：`huicetong-policy-toolkit`（惠策通·政策条款工具包）v1.0.0，`runtime.type=agent-plugin`，`package_type=plugin`，plugin_id `2dc52b0f820d4fe0b188b52b98ef0cdd`；4 个标准库工具（政策条款检索 / 企业画像抽取 / 税费优惠测算 / 引用审计）+ 22 项 unittest 全过，官方 `agentichub validate` 返回 `{"ok": true, "runtime_type": "agent-plugin", "errors": [], "warnings": []}`，`agentichub pack` 产物 `demo/ecosystem/dist/huicetong-policy-toolkit-1.0.0.zip`（38,367 B，sha256 `8e8c8833f45aae634234a6a5054f933c9130e98a709754c031e212b00f580d2f`）；EGO 浏览器上传回执「「huicetong-policy-toolkit」v1.0.0 成功上传，已进入审核……（plugin_id：2dc52b0f820d4fe0b188b52b98ef0cdd）」，个人中心实读 **19 条记录 / 六类均有资产记录（仅清单事实；5 条审核中不计入已上架）**：10 Skill / 4 SwarmSkill / 1 Plugin / 2 MCP 连接器 / 1 专家 / 1 专家团；待审共 5 条（2 MCP + 1 专家 + 1 专家团 + 1 Plugin），审核通过前不计入已上架。存证 `docs/ecosystem_plugin_upload_20261221.txt`。

在审修复 PR（3）：`https://gitcode.com/openJiuwen/skillhub/pull/387` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/378`（分支 fix/mcp-builtin-entrypoint-placeholder，修复 #329 `MCP_PACKAGE_ENTRYPOINT` 平台注入占位符被误判为凭据；已按 P2 收窄豁免到 stdio-mcp 且 entrypoint 已声明并存在、args 恰出现一次，12 项回归用例 / 相关两文件 53 passed，修订提交 `70a8ae9`；open、待审；GitHub CLAassistant 已签）。
在审修复 PR（4，skillhub）：`https://gitcode.com/openJiuwen/skillhub/pull/390` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/383`（修 #286 playground 路径规范化绕过鉴权配额 + #285 验活异常清空全量会话；23 项本地测试（含 unit 28）；静态检查 SUCCESS、CLA 已签、已回复复审；open、待审，未合并）。
在审修复 PR（5，agent-security 高影响安全修复）：GitCode `https://gitcode.com/openJiuwen/agent-security/pull/247` = GitHub `https://github.com/openJiuwen-ai/agent-security/pull/336`（Fixes #168：fetch 类工具 SSRF 仅拦 4 个精确 host，`127.0.0.2/[::1]/[fd00::1]/10.0.0.5/0.0.0.0/::ffff…` 内网/回环 IP 字面量被默认放行；新增本地 IP 字面量分类，保留显式 URL 规则、connection 例外与 runtime 既有契约，43 项回归；静态检查/UT SUCCESS、CLA 已签；原 AI 审查曾「未发现问题」，P1（未指定 IPv4 例外）已修并推 `ad1df44`（CI 绿、AI 复审待跑）、审查人 yyuse/吉烈已指派；open、待审，未合并，不写合并）。

## 可复现的发布前准备

```bash
# 1. 装官方 CLI（源码在 gitcode.com/openJiuwen/skillhub/cli）
pip install openjiuwen-agentichub

# 2. 校验（已通过）
agentichub validate ./jiuwenswarm_skill/huicetong-policy-matcher
# → Plugin validation passed.

# 3. 打包（产物已存 ecosystem/dist/）
agentichub pack ./jiuwenswarm_skill/huicetong-policy-matcher -o ./ecosystem/dist
# → huicetong-policy-matcher.zip + .sha256
```

## 备注

- 提交包中保留 CLI 校验结果、打包产物与个人中心详情页证据，足以核验真实发布链路。
- 公开检索接口：https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a（HTTP 200 / total=1 / moderation_status=APPROVED）；详情页：https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a。政策修订 SwarmSkill（asset_id=576d6b6989a0445eaf0c1c468b21ad64）2026-12-10 20:35 CST 实测也已公开上架（total=1 / APPROVED / public）；合规 MCP 连接器v0.1.0 于 2026-12-10 提交后被审核驳回（登录个人中心实读 `moderation_status=REJECTED`），驳回原文：「该连接器依赖用户环境的 python3，可能导致不可用。建议使用uv 指令启动（exe 版本打包携带）。使用 python3 或者uv 因指令依赖，建议在描述和README中强调下软件环境需求信息。」已按意见修订为 v0.2.0：启动改为 `uv run`（不依赖用户环境的 python3），README 与描述写明软件环境要求，服务器固定 UTF-8 收发，自带协议自测 18 项全过，官方 `agentichub validate/pack` 通过；v0.2.0 已于 2026-12-20 重新提交到 Hub，登录个人中心实读为「审核中」，审核通过前不计入已上架资产；政策匹配 Skill v1.1.0 已于 2026-12-21 公开 API 复核为 `latest_version=1.1.0` / `APPROVED` / `public`（装机 7）。
- 本仓库不含任何账号 Token 或私有凭证；登录态仅在浏览器会话中使用。
