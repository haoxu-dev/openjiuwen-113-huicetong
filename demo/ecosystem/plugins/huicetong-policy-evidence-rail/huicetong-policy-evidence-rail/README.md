# 惠策通·政策证据护栏（内层组件包）

本目录是 `huicetong-policy-evidence-rail` 的原生组件包（agent-plugin）。

## 目录结构

```
huicetong-policy-evidence-rail/
├── manifest.json          # agent-plugin 组件声明（tools/rails/skills）
├── README.md             # 本文件
├── assets/icon.png        # 图标
├── lib/policy_evidence_core.py   # 共享纯逻辑（不依赖 openjiuwen）
├── data/policy_snapshot.json     # 9 份 gov.cn 政策快照（doc_id/url/page_title/lines）
├── tools/policy_doc_index.py     # Tool 1：政策原文结构化索引
├── tools/policy_claim_audit.py   # Tool 2：政策主张逐条审计
├── tools/policy_version_diff.py  # Tool 3：政策版本差异比对
├── rails/policy_evidence_rail.py # Rail：AFTER_MODEL_CALL 证据护栏（priority=85）
├── skills/policy-evidence-workflow/SKILL.md  # 强制工作流
├── examples/                # ≥3 个真实示例 JSON
└── tests/test_plugin.py    # unittest（≥35 断言，纯标准库+SDK）
```

## 三个原生 Tool

### 1. `policy_doc_index`（PolicyDocIndexTool）

输入：`{"text": str, "doc_id"?: str, "source_url"?: str}`
输出：`doc_id` / `line_count` / `doc_meta{title,doc_number,dates,source_url}` /
`clauses[{clause_id,article_no,line_start,line_end,anchor,text}]` /
`norms[{type,value,line_no,anchor,text}]` / `warnings`。

- 行号一律 0-based；anchor = `{doc_id}#L{line_no}`。
- 处理 BOM/CRLF/空行/无标记连续文本/单行多句；超 200000 字符报错。
- norms 至少抓到 `100万元`/`20%`/`2023年1月1日`/`300万元`/`3%`/`1%` 等。

### 2. `policy_claim_audit`（PolicyClaimAuditTool）

输入：`{"text": str, "documents"?: [...], "strict"?: bool}`
输出：`claims[{claim_id,sentence,claim_type,status,reason,evidence,fix_hint}]` /
`summary{claims,passed,failed,unresolved,blocked,overall}` / `non_policy_sentences` / `corpus_source`。

六类检查：显式锚点、gov.cn 主机白名单、文号、政策数字/比例/日期、过度承诺、引号引文。
`overall`：有 FAIL→FAIL；否则有 UNRESOLVED→NEEDS_REVIEW；否则 PASS。`blocked = failed`。

- **数字等价写法**：金额按“元”归一（`100万元` = `100万` = `1,000,000元`；`1亿元` = `10000万元`），
  百分比支持全角（`10%` = `10％`），日期支持 `2023年1月1日` = `2023-01-01` = `2023/01/01`；
  不等价写法（如 `100万` vs `1000万`、`10%` vs `20%`）不会被当成同一数字。中文大写数字
  （如“一百万元”）暂不保证支持。
- **主体匹配（启发式）**：句中出现内置政策主体词（小型微利企业/小规模纳税人/个体工商户/
  研发费用/科技型中小企业/六税两费/专精特新/小微企业）时，证据行必须含同句主体词之一，
  防止跨政策借用真实数字；未出现主体词时不做主体匹配，因此不保证覆盖所有语义偷换。
- **快照外政策降级**：未在内置 9 份快照找到的金额/比例，如果句中有内置政策主体词 → `FAIL`；
  如果没有内置主体词 → `UNRESOLVED`（可能属快照外政策，需人工核对最新原文，不直接判伪造）。
  日期找不到 → `UNRESOLVED`（年份 > 2050 → `FAIL`）。
- **gov.cn 白名单**：接受 `gov.cn` 与所有 `*.gov.cn` 子域（如 `mof.gov.cn`、`beijing.gov.cn`）；
  未知 gov.cn URL → `UNRESOLVED`；非 gov.cn、`evilgov.cn`、`gov.cn.evil.com`、带 userinfo
  （`evil.com@www.gov.cn`）或显式端口（`:8443`）→ `FAIL`。

### 3. `policy_version_diff`（PolicyVersionDiffTool）

输入：`{"old_text": str, "new_text": str, "old_doc_id"?: str, "new_doc_id"?: str}`
输出：`summary{old_clauses,new_clauses,added,removed,changed,unchanged,material_changes}` /
`changes[{change_type,old_article,new_article,old_anchor,new_anchor,old_text,new_text,numeric_changes,material,reason}]`。

## 原生 Rail

`PolicyEvidenceRail(AgentRail)`，`priority=85`，实现 `after_model_call(ctx)`：
- **strict=True 且有 FAIL** → `ctx.request_force_finish({...policy_evidence_blocked: True...})`，
  兜底文案明确“已拦截整段回复（不会只删一句）/以下内容未通过核验”，并附失败原因摘要。
- **PASS / NEEDS_REVIEW / 无政策主张 / 仅 tool_calls** → 不阻断，只记录 `last_audit` 与 `ctx.extra`。
- **审计组件异常（strict=True）→ fail-closed**：快照读不到/内部异常时写 `ctx.extra` 的
  `policy_evidence_audit.error`，调用 `request_force_finish`，输出
  “政策证据核验组件异常，已保守拦截整段回复；请稍后重试并核对 gov.cn 原文”；
  `strict=False` 时只记录不阻断。该行为有单测覆盖。

## 测试

```bash
# Windows
set PYTHONPATH=<sdk路径>
python -m unittest discover -s tests -v

# Linux/Mac
export PYTHONPATH=<sdk路径>
python -m unittest discover -s tests -v
```

≥100 项测试，覆盖三 Tool 的 isinstance/card.id/asyncio.invoke/importlib 动态加载、
Rail 的 AgentRail 子类/get_callbacks/伪造触发 force_finish/正常不触发/tool_calls-only 不触发/
审计异常 fail-closed，以及审计六检查、数字等价写法、快照外降级、版本差异、错误路径。

说明：PYTHONPATH 指向 openjiuwen SDK 路径（宿主环境提供），测试依赖 SDK 中的 Tool/AgentRail 基类。

## 范围、限制与非官方声明

- 仅内置 **9 份 gov.cn 快照**（小微企业所得税、研发加计扣除、小规模增值税、六税两费、专精特新等）；
  非全政策库、非官方认定、不替代主管机关；政策适用结果由税务机关等依法判定。
- 快照外政策：数字/URL 找不到时降级为 `UNRESOLVED`，不是“已核实”，也不是“伪造”；需人工核对最新原文。
- 引文要求逐字（仅归一头尾空白）匹配锚点行/快照行，全角半角/标点差异可能判 `FAIL`（宁可提示人工核对）。
- 数字主体词匹配与“疑似张冠李戴”判断为启发式，不保证覆盖所有语义改写。
- 不编造文号/数字/URL/条款；不保证任何申报/认定结果。
- 离线、纯 Python 标准库（运行时依赖宿主 openjiuwen SDK）；确定性；无网络、无第三方包；
  运行时只使用包内相对资源，无 token、无本机绝对路径。