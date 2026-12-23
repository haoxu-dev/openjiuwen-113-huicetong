# 两句话看懂生态贡献（ecosystem_impact_onepager）

> 一句话版本，只列可核验事实，不写未发生的合并、不拿数量堆成绩。
> **当前口径：2026-12-24 复核**。2026-12-23 的旧快照（当时 14 件公开 APPROVED / 9 条审核中）保留在文末「历史快照」一节，不作为当前状态。

## 两句话

1. **skillhub #383（GitCode !390）**：修掉 playground 的路径规范化绕过（issue #286，攻击者可用路径穿越跳过鉴权与配额检查）与探活异常清空全量活跃会话（issue #285，一次异常导致所有在线会话被清）；23 项本地测试通过（`test_playground_proxy_security.py` + 路径规范化 + 验活）、CLA 已签、已回复复审，open 待审。
2. **agent-security #336（GitCode !247，Fixes #168）**：fetch 类工具的 SSRF 防护原先只拦 4 个精确 host，`127.0.0.2` / `[::1]` / `[fd00::1]` / `10.0.0.5` / `0.0.0.0` / `::ffff:…` 等内网与回环 IP 字面量被默认放行；本 PR 新增本地 IP 字面量分类拦截（保留显式 URL 规则、connection 例外与 runtime 既有契约），**本地 57 项回归；当前 GitHub/GitCode PR label 含 `ci-failed`（待复审）**，CLA 已签；原 AI 审查曾「未发现问题」，head `9f2a0d1` 已修其 P1（未指定 IPv4 例外），open 待审，不写合并。

## 数字一览（2026-12-24 复核，全部真实状态）

| 项 | 数量 | 状态口径 |
|---|---:|---|
| Hub 公开资产 | **23 条** | 全部 `APPROVED + public`：10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家（agent-template）/ 1 专家团（agent-group）；安装量合计 44、最高 9 |
| 5 个 Plugin 公开版本 | 1.0.0 | 公开最新均 **1.0.0 APPROVED**；**1.0.1 为 version 级 PENDING**（2026-12-23 提交，等待审核，不写已过审） |
| 已合并 PR | 1 | jiuwenswarm #15048（GitCode !12151，文档修复，2026-12-11 合并；唯一合并 PR；issue #3523 非本队提出） |
| 修复 PR open 未合并 | 5 | skillhub #364/!381、#365/!382、#378/!387、#383/!390 + agent-security #336/!247 |
| 社区 PR 合计 | 6 | GitHub 与 GitCode 为同一 PR 双站镜像，不重复计数；不写 5 修复已合并 |
| issue | 2（均 open） | GitHub #14498：label `sig/jiuwenswarm`、`priority/major`、`status/ACCEPTED` 均为 collaboration-bot 机器人添加（非维护者人工采纳）；GitCode #7828：仅 `sig/jiuwenswarm` 标签，无 ACCEPTED 标签 |
| 源码仓库 | 三站同 main | GitCode https://gitcode.com/TurboBrz/openjiuwen-113-huicetong ｜ AtomGit https://atomgit.com/TurboBrz/openjiuwen-113-huicetong ｜ GitHub https://github.com/haoxu-dev/openjiuwen-113-huicetong |

核对方法：对 GitHub openJiuwen-ai/* 与 GitCode openJiuwen/* 的同名 PR 分别调用公开 API（/pulls/{n}），逐一核对 state/merged 一致；同一修复的双站镜像按 1 个 PR 计数。

## 资产类型清单（2026-12-24，23 条全部 APPROVED + public）

- **Skill ×10**：`huicetong-policy-matcher` v1.1.0（装机 9）、`policy-rule-dsl`、`gov-policy-doc-parser`、`huicetong-enterprise-profile-extractor`、`huicetong-material-checklist`、`huicetong-policy-article-lookup`、`huicetong-policy-change-diff`、`huicetong-policy-citation-auditor`、`huicetong-tax-incentive-calculator`、`openjiuwen-asset-lint`（装机 2）
- **SwarmSkill ×4**：`huicetong-policy-revision-swarm` v1.0.0（装机 8）、`huicetong-policy-application-swarm`、`huicetong-tax-risk-review-swarm`、`policy-evidence-review-swarm`（装机 3）
- **Plugin ×5**（公开 1.0.0 APPROVED；1.0.1 PENDING）：政策插件 `huicetong-policy-toolkit`、`huicetong-policy-evidence-rail`；通用插件 `yagni-scope-gate`、`perf-ab-evidence`、`fresh-eyes-assumption-audit`（2026-12-23 上传，源自开发沉淀，可独立复用）
- **MCP ×2**：`gov-policy-rulebook-mcp` v0.1.0、`policy-compliance-document-gateway` v0.2.0
- **专家（agent-template）×1**：`huicetong-policy-advisor` v1.0.0
- **专家团（agent-group）×1**：`huicetong-policy-team` v1.0.0

## 状态红线（如实声明）

- 5 个修复 PR 全部 **open 未合并**，任何文档/PPT/README 不写成「已合并」；已合并的只有 1 个文档 PR。
- agent-security #336 当前状态：head `9f2a0d1`（P1「未指定 IPv4 地址被错误归入私网例外」已修，0.0.0.0/8 保持拒绝）；**本地 57 项回归；当前 PR label 含 `ci-failed`（待复审）**；CLA 已签、open 待审；不写合并、不写「CI SUCCESS/CI 绿」。
- issue 表述：GitHub #14498 的 `status/ACCEPTED`/`priority/major` 为 collaboration-bot 机器人标签，不写成维护者人工采纳；GitCode #7828 无 ACCEPTED 标签。
- 5 个 Plugin 的 1.0.1 为 version 级 PENDING（2026-12-23 提交），公开最新仍 1.0.0，不写 1.0.1 已过审。
- 不表述「覆盖 153 条」「六类全覆盖」「独立第三方评测」「真实用户验证」。
- 本文件是 `ecosystem/ecosystem_report.md` 与 PPT 第 10 页的浓缩口径，细节以对应文档为准。

## 历史快照（2026-12-23；历史记录，当前以 2026-12-24 复核为准）

- 2026-12-23 时点：Hub 记录 23 条 = 14 件已公开 APPROVED（10 Skill + 4 SwarmSkill）+ 9 条审核中（2 MCP / 1 专家 / 1 专家团 / 5 Plugin）。
- 2026-12-23 上传 3 个通用插件 `yagni-scope-gate`（`bd91b348cd0d4fa0a91be875f1fffae0`，124 tests OK）/ `perf-ab-evidence`（`280e192775674369a3968a2277ecc34c`，94 tests OK）/ `fresh-eyes-assumption-audit`（`766da86500b54109bba79e999a1d5759`，115 tests OK），当时均审核中；其后 5 插件 1.0.0 已全部 APPROVED 公开。
- 政策插件 `huicetong-policy-toolkit`（`2dc52b0f820d4fe0b188b52b98ef0cdd`）、`huicetong-policy-evidence-rail`（`6a66d63e332e420eb27ff0ab79d15c4f`）当时审核中；源码与验证报告在对应插件包及上传回执（源码仓库内），本作品包不含插件代码。
