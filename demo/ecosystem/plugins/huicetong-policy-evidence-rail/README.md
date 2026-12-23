# 惠策通·政策证据护栏（Huicetong Policy Evidence Rail）

openJiuwen Agentic Hub 原生 `agent-plugin`：政策原文结构化、证据核验、版本比对、运行时护栏。

- 插件 id：`huicetong-policy-evidence-rail`
- 版本：`1.0.1`
- 类别：`compliance-legal`
- 作者：惠策通团队
- 运行时：`agent-plugin`（skills + tools + rails 三类原生组件）
- 依赖：仅宿主提供的 openjiuwen SDK；纯 Python 标准库；无网络、无第三方包、确定性输出。

## 组件清单

| 类型 | 名称 | 文件 | 说明 |
|------|------|------|------|
| Tool | `policy_doc_index` | `tools/policy_doc_index.py` | 政策全文 → 条款/0-based 锚点/规范 token/文号/日期 |
| Tool | `policy_claim_audit` | `tools/policy_claim_audit.py` | 草稿逐条审计：锚点/URL/文号/数字/引文/过度承诺 |
| Tool | `policy_version_diff` | `tools/policy_version_diff.py` | 新旧版本条款差异 + 数字/期限变化 |
| Rail | `PolicyEvidenceRail` | `rails/policy_evidence_rail.py` | AFTER_MODEL_CALL 拦截未通过核验的表述（priority=85） |
| Skill | `policy-evidence-workflow` | `skills/policy-evidence-workflow/SKILL.md` | 强制工作流与边界声明 |
| 共享逻辑 | `policy_evidence_core` | `lib/policy_evidence_core.py` | 纯逻辑核心（不依赖 openjiuwen） |
| 数据 | 9 份 gov.cn 快照 | `data/policy_snapshot.json` | 小微企业所得税/研发加计/小规模增值税/六税两费/专精特新等 |

## 快速开始

```python
# 1. 原文变锚点
from tools.policy_doc_index import PolicyDocIndexTool
idx = await PolicyDocIndexTool().invoke({"text": "<政策全文>", "doc_id": "F2023-06"})
# idx["clauses"][i]["anchor"] 形如 "F2023-06#L3"（0-based）

# 2. 草稿审计
from tools.policy_claim_audit import PolicyClaimAuditTool
audit = await PolicyClaimAuditTool().invoke({"text": "<草稿>"})
# audit["summary"]["overall"] -> "PASS" / "FAIL" / "NEEDS_REVIEW"

# 3. 版本比对
from tools.policy_version_diff import PolicyVersionDiffTool
diff = await PolicyVersionDiffTool().invoke({"old_text": "...", "new_text": "..."})
```

## 锚点约定

- 所有行号 **0-based**，与 `verify_report.py` 的 `F2023-06#L3` 风格一致。
- anchor 格式：`{doc_id}#L{line_no}`。
- 引文/文号/数字核验均为“规范化空白后精确子串”匹配，不改写原文。

## 边界与安全口径

- 仅内置 9 份 gov.cn 快照；非全政策库、非官方认定、不替代主管机关。
- 快照外政策的数字/URL 找不到时降级为 `UNRESOLVED`（需人工核对最新原文，不直接判伪造）；
  有内置政策主体词时，找不到的金额/比例仍判 `FAIL`（疑似编造）。
- 数字支持等价写法（`100万元`=`100万`=`1,000,000元`；`10%`=`10％`；`2023年1月1日`=`2023-01-01`）；
  中文大写数字暂不保证；主体词匹配为启发式。
- gov.cn 白名单接受 `gov.cn` 与所有 `*.gov.cn` 子域；未知 gov URL 为 `UNRESOLVED`，
  非 gov/伪装 host/userinfo/显式端口拒绝。
- Rail `strict=True` 时：有 `FAIL` 或审计组件异常均 fail-closed 拦截整段回复；
  兜底文案明确“已拦截整段回复/以下内容未通过核验”；`strict=False` 只记录不阻断。
- 不编造文号/数字/URL/条款；不保证任何申报/认定结果。
- 未上传平台、未修改仓库、未改动旧插件 `huicetong-policy-toolkit`。

详见内层 `huicetong-policy-evidence-rail/README.md` 与 `examples/`。