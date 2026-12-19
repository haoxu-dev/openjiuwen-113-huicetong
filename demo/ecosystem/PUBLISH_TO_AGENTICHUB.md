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

社区贡献：发布过程中发现的「切换发布类型清空表单」问题已作为 feature issue 提交至 `https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828`（GitCode API 实测 `state=open`、`issue_state=ACCEPTED`，已受理并指派维护者 zhaohengfei，issue 仍开放；截至 2026-12-19 尚无修复 PR），未写成已合并。
社区 PR：就社区既有 issue #3523（提出者非本队）提交的修复 PR `https://gitcode.com/openJiuwen/jiuwenswarm/pull/12151`（1 个文件 +7/−7，文档类改动）已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。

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
- 公开检索接口：https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a（HTTP 200 / total=1 / moderation_status=APPROVED）；详情页：https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a。政策修订 SwarmSkill（asset_id=576d6b6989a0445eaf0c1c468b21ad64）2026-12-10 20:35 CST 实测也已公开上架（total=1 / APPROVED / public）；合规 MCP 连接器已提交（回执 pending_moderation），截至 2026-12-19 公开接口查不到、审核状态未确认，不冒充已上架。
- 本仓库不含任何账号 Token 或私有凭证；登录态仅在浏览器会话中使用。
