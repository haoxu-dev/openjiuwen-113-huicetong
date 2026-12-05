# 一键上架到 openJiuwen Agentic Hub

Skill 包已通过官方 CLI 校验（`agentichub validate` → Plugin validation passed）并打包。
发布到公开市场需要**官方账号 Token**（平台不提供匿名发布；Token 需本人注册获取，不可写在仓库里）。

## 已完成的准备（可复现）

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

## 上架（拿到 Token 后，一条命令）

```bash
# 用市场根地址 + 你自己的 Token
export OPENJIUWEN_MARKET_URL=https://agentichub.openjiuwen.com
export OPENJIUWEN_USER_TOKEN=<你的 Token>

# 方式一：从目录发布（先 pack 再上传）
agentichub publish ./jiuwenswarm_skill/huicetong-policy-matcher \
  --market-url $OPENJIUWEN_MARKET_URL --token $OPENJIUWEN_USER_TOKEN

# 方式二：直接上传已打好的包（推荐，包已验过）
agentichub publish -f ./ecosystem/dist/huicetong-policy-matcher.zip \
  --market-url $OPENJIUWEN_MARKET_URL --token $OPENJIUWEN_USER_TOKEN
```

发布后用 `agentichub search huicetong --market-url $OPENJIUWEN_MARKET_URL` 可查到资产 ID，
把公开链接填进 `ecosystem/ecosystem_report.md` 即完成"生态贡献"的正式证明。

## 当前状态

- 市场在线：`https://agentichub.openjiuwen.com/` 实测 HTTP 200，`/api/v1/skills` 返回在架 Skill 列表（已确认无同名 huicetong，未重复上架）。
- 包已验证可上传：validate/pack 全部 EXIT=0。
- 缺：官方账号 Token（需用户本人注册获取；本仓库不含任何凭证）。
- 官方规则允许"尚未完成发布的贡献内容提交源码/配置/说明文档作为阶段性证明"——本目录即该证明。
