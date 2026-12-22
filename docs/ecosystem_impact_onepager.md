# 两句话看懂生态贡献（ecosystem_impact_onepager）

> 一句话版本，只列可核验事实，不写合并、不写「六类全覆盖」，不拿数量堆成绩。
> 复核时间：2026-12-22（skillhub 4 个修复 PR 与 agent-security 1 个高影响安全修复共 5 个修复 PR，均 open 待审）。

## 两句话

1. **skillhub #383（GitCode !390）**：修掉 playground 的路径规范化绕过（issue #286，攻击者可用路径穿越跳过鉴权与配额检查）与探活异常清空全量活跃会话（issue #285，一次异常导致所有在线会话被清）；23 项本地测试通过（`test_playground_proxy_security.py` + 路径规范化 + 验活）、静态检查 SUCCESS、CLA 已签、已回复复审，open 待审。
2. **agent-security #336（GitCode !247，Fixes #168）**：fetch 类工具的 SSRF 防护原先只拦 4 个精确 host，`127.0.0.2` / `[::1]` / `[fd00::1]` / `10.0.0.5` / `0.0.0.0` / `::ffff:…` 等内网与回环 IP 字面量被默认放行；本 PR 新增本地 IP 字面量分类拦截（保留显式 URL 规则、connection 例外与 runtime 既有契约），43 项回归；静态检查/UT SUCCESS、CLA 已签、审查人 yyuse / 吉烈已指派；AI 审查曾「未发现问题」，head `ad1df44` 已修其 P1（未指定 IPv4 例外），CI SUCCESS、待复审，open 待审。

## 数字一览（全部真实状态）

| 项 | 数量 | 状态口径 |
|---|---:|---|
| 已合并 PR | 1 | jiuwenswarm !12151 / GitHub #12151（文档修复，2026-12-11 由维护者合并） |
| 修复 PR open 待审 | 5 | skillhub #364/!381、#365/!382、#378/!387、#383/!390 + agent-security #336/!247 |
| 社区 PR 合计 | 6 | 1 合并 + 5 修复在审，不写 5 修复全部合并 |
| issue（ACCEPTED） | 1 组 | GitCode #7828 / GitHub #14498（发布类型切换清空表单，已受理指派维护者） |
| Hub 记录 | 19 条 | 仅清单事实：10 Skill / 4 SwarmSkill / 1 Plugin / 2 MCP / 1 专家 / 1 专家团 |
| 已公开 APPROVED | 14 件 | 10 Skill + 4 SwarmSkill |
| 审核中不计入 | 5 条 | 2 MCP / 1 专家 / 1 专家团 / 1 Plugin，通过前不写成已上架 |

## 状态红线（如实声明）

- 5 个修复 PR 全部 **open 待审**，任何文档/PPT/README 不写成「已合并」。
- agent-security #336 当前状态：head `ad1df44`（P1「未指定 IPv4 地址被错误归入私网例外」已修，0.0.0.0/8 保持拒绝）；静态检查/UT SUCCESS、CLA 已签、审查人已指派、open 待审；原 AI 审查曾未发现问题，待复审；不写合并。
- 不表述「覆盖 153 条」「六类全覆盖」「独立第三方评测」「真实用户验证」。
- 本文件是 `docs/ecosystem_report.md`（两副本）与 PPT 第 10 页的浓缩口径，细节以对应文档为准。