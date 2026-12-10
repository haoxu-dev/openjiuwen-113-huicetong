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
- 当前状态：`v1.0.0 · 审核中`，上架审核状态 `审核中`，发布者 `TurboBrz`，插件类型 `skill`
- 可见性：公开（审核通过后进入公开市场；当前尚未宣称已公开上架完成）

发布回执原文：

> 「huicetong-policy-matcher」v1.0.0 成功上传，已进入审核；私有Skill通过后不会进入公开市场，公开Skill通过后将在市场展示。请前往个人中心查看审核状态。（plugin_id：1c09526b10d24e899446635762f5350a）

社区贡献：发布过程中发现的「切换发布类型清空表单」问题已作为 feature issue 提交至 `https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828`（GitCode API 实测 `state=open`、`issue_state=ACCEPTED`，已受理、尚未合并），未写成已合并。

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
- 若后续审核通过，公开市场会出现正式详情页；在那之前只引用上面的个人中心详情页，不虚构公开市场地址。
- 本仓库不含任何账号 Token 或私有凭证；登录态仅在浏览器会话中使用。
