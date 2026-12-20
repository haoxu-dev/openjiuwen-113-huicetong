# 一键上架到 openJiuwen Agentic Hub（已真实发布）

Skill 包已通过官方 CLI 校验（`agentichub validate` → Plugin validation passed）并打包，随后通过 GitCode OAuth 在 Agentic Hub 完成真实发布。本文件只记录已复现的事实，不含任何 Token 或凭证。

## 真实发布结果（可复现）

- 平台：`https://agentichub.openjiuwen.com/`
- 登录方式：GitCode OAuth，账号 `TurboBrz`
- Skill 包名：`huicetong-policy-matcher`
- 版本：`v1.0.0`
- 显示名：惠策通政策匹配
- 发布类型：Skill（平台识别结果也是 Skill）
- plugin_id：`1c09526b10d24e899446635762f5350a`
- 详情页：`https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a`
- 个人中心：`https://agentichub.openjiuwen.com/profile`
- 当前状态（2026-12-10 19:35 CST 实测）：`moderation_status=APPROVED`、`publish_result=publish_success`、`visibility=public`，已公开上架、出现在公开列表中
- 可见性：公开（已在公开市场列表中，`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / total=1；现场指标 装机6/点赞0/收藏0/浏览1，以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准）

发布回执原文：

> 「huicetong-policy-matcher」v1.0.0 成功上传，已进入审核；私有Skill通过后不会进入公开市场，公开Skill通过后将在市场展示。请前往个人中心查看审核状态。（plugin_id：1c09526b10d24e899446635762f5350a）

社区贡献：发布过程中发现的「切换发布类型清空表单」问题已作为 feature issue 提交至 `https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828`（GitCode API 实测 `state=open`、`issue_state=ACCEPTED`，已受理并指派维护者 zhaohengfei，issue 仍开放；截至 2026-12-19 尚无修复 PR；2026-12-20 已提交修复 PR：`https://gitcode.com/openJiuwen/skillhub/pull/381`（GitHub 镜像 `https://github.com/openJiuwen-ai/skillhub/pull/364`），状态 open、待审），未写成已合并。
社区 PR：就社区既有 issue #3523（提出者非本队）提交的修复 PR `https://gitcode.com/openJiuwen/jiuwenswarm/pull/12151`（1 个文件 +7/−7，文档类改动）已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。
在审修复 PR：`https://gitcode.com/openJiuwen/skillhub/pull/381` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/364`（2026-12-20 提交，分支 fix/publish-keep-form-on-type-switch，首版 0541a3e、按 AI 评审意见修订 17176dd；open、待审，未合并）。
在审修复 PR（2）：`https://gitcode.com/openJiuwen/skillhub/pull/382` = GitHub `https://github.com/openJiuwen-ai/skillhub/pull/365`（2026-12-20 提交，分支 fix/skill-frontmatter-duplicate-role-ids，提交 724d7cc；修复服务端重复角色 id 校验；bot 审查未发现问题；open、待审，未合并）。
专家资产（审核中）：`huicetong-policy-advisor`（惠策通·政策申报核对专家）v1.0.0，plugin_id `763e6f4a63de4679b2ac9899457ee7c9`；`agentichub validate` 通过，2026-12-20 18:5x 提交，个人中心实读「审核中 · 公开」（公开接口 total=0，通过前不计入已上架）。
专家团资产（审核中）：`huicetong-policy-team`（惠策通·政策申报核对专家团）v1.0.0，plugin_id `f6a7dc14b0bf4598919996120b66c29c`；`agentichub validate` 通过，2026-12-20 20:59 提交，个人中心实读「审核中 · 公开」（公开接口 total=0，通过前不计入已上架）；4 个角色（巡库 / 画像匹配 / 材料草稿 / 合规复核）+ 配套 `huicetong-policy-matcher` Skill。

批量新增并保留（2026-12-21，8 件代码型资产，均审核中 · 公开）：6 个 Skill（`huicetong-policy-article-lookup`、`huicetong-enterprise-profile-extractor`、`huicetong-material-checklist`、`huicetong-policy-change-diff`、`huicetong-policy-citation-auditor`、`huicetong-tax-incentive-calculator`）、2 个 SwarmSkill（`huicetong-policy-application-swarm`、`huicetong-tax-risk-review-swarm`）；全部 `agentichub validate` 通过并各自 selftest 通过。同批 10 件仅人设说明、无代码与自测的候选（8 专家 / 2 专家团）已从 Hub 主动删除，不凑数量。个人中心曾共 13 条记录；2026-12-21 又新增并保留第二批 5 件通用代码型资产（3 Skill：`gov-policy-doc-parser`、`policy-rule-dsl`、`openjiuwen-asset-lint`；1 SwarmSkill：`policy-evidence-review-swarm`；1 MCP 连接器：`gov-policy-rulebook-mcp`），全部 validate + selftest 通过；个人中心现共 18 条记录（10 Skill / 4 SwarmSkill / 2 连接器 / 1 专家 / 1 专家团）；清单/plugin_id 见 `docs/ecosystem_new_assets_20261221.json`。

在审修复 PR（3）：`https://gitcode.com/openJiuwen/skillhub/pull/387`（分支 fix/mcp-builtin-entrypoint-placeholder，修复 #329 `MCP_PACKAGE_ENTRYPOINT` 平台注入占位符被误判为凭据，2 项回归测试，open、待审）。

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
- 公开检索接口：https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a（HTTP 200 / total=1 / moderation_status=APPROVED）；详情页：https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a。政策修订 SwarmSkill（asset_id=576d6b6989a0445eaf0c1c468b21ad64）2026-12-10 20:35 CST 实测也已公开上架（total=1 / APPROVED / public）；合规 MCP 连接器v0.1.0 于 2026-12-10 提交后被审核驳回（登录个人中心实读 `moderation_status=REJECTED`），驳回原文：「该连接器依赖用户环境的 python3，可能导致不可用。建议使用uv 指令启动（exe 版本打包携带）。使用 python3 或者uv 因指令依赖，建议在描述和README中强调下软件环境需求信息。」已按意见修订为 v0.2.0：启动改为 `uv run`（不依赖用户环境的 python3），README 与描述写明软件环境要求，服务器固定 UTF-8 收发，自带协议自测 18 项全过，官方 `agentichub validate/pack` 通过；v0.2.0 已于 2026-12-20 重新提交到 Hub，登录个人中心实读为「审核中」，审核通过前不计入已上架资产；政策匹配 Skill v1.1.0 同日提交审核，线上公开版仍为 v1.0.0。
- 本仓库不含任何账号 Token 或私有凭证；登录态仅在浏览器会话中使用。
