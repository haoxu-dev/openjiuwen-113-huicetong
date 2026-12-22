# 惠策通 · 政策匹配回归自测报告 v1（自建回归集，非独立第三方评测）

- 评测集：`demo/evaluation/cases_v1.jsonl`（80 例，冻结）
- **cases_v1.jsonl sha256**：`8a85aae35f7c0e1f0143016f6193532c5c14e9d717476697f64b1a57b5efe602`
- 生成日期：2026-12-21；报告生成：2026-12-21 15:59 UTC
- **性质声明**：本报告是项目团队自建的回归测试集（同一团队编写用例与标签），**不是独立第三方评测**，也不是真实用户验证；请勿把本表当作外部认可。
- **范围声明**：本表只评测离线规则/确定性内核路径（`/api/match` 判定、`chat.parse_profile` 文本抽取、`chat.answer` 范围外拒答）；**模型驱动模式未纳入本表**，仅有 1 次真实端点现场运行证据（见 `docs/model_mode_evidence.md`）。真人用户试用尚未进行（工具包见 `docs/user_trial_kit.md`）。
- 期望标签来源：全部按 `demo/corpus.json` 收录的政策原文条件表（小型微利三条件 F2023-12#L7、增值税月销 10 万 F2023-19#L3、研发 100%/120% 档 F2023-07#L3 / F2023-44#L3、六税两费 F2023-12#L4、专精特新行业排除与前置资格 F2022-63-JD#L20/#L24）由 gen_cases.py 独立推导后写死；**未使用 core.Matcher 的任何输出充当标签**。
- 限制：标签按原文条件表人工推导，非官方口径解释；临界值按「含本数」处理（原文「不超过」「未超过」「以下（含本数）」）；文本抽取覆盖 `chat.parse_profile` 现有正则能力（前端 `parseBrief` 另有独立静态抽查 `docs/eval_parser_parity_v1.txt`）；超范围拒答只验证边界声明与不编造，不验证语义质量。

## 总览

| 指标 | 值 |
|---|---|
| 用例总数 | 80 |
| 整例通过率 | 100.0% |
| 5 政策三值判定 · 总体准确率（250/250 格） | 100.0% |
| 文本抽取 · 字段准确率（92/92 字段） | 100.0% |
| 超范围拒答率（15 例） | 100.0% |
| 超范围误答率 | 0.0% |
| 证据锚点可定位率（137/137） | 100.0% |

## 5 政策逐项准确率（50 例 profile × 5 政策 = 250 格）

| policy_key | 准确率 | 判对/判检 |
|---|---|---|
| small_profit_income_tax | 100.0% | 50/50 |
| vat_small_scale | 100.0% | 50/50 |
| rd_super_deduction | 100.0% | 50/50 |
| six_taxes_two_fees | 100.0% | 50/50 |
| specialized_sme | 100.0% | 50/50 |

## 三值混淆矩阵（行=期望，列=实测；缺判计为「(无)」）

| 期望\实测 | 强匹配 | 需确认 | 不适用 | (无) |
|---|---|---|---|---|
| 强匹配 | 117 | 0 | 0 | 0 |
| 需确认 | 0 | 81 | 0 | 0 |
| 不适用 | 0 | 0 | 52 | 0 |

预测分布：强匹配 117 / 需确认 81 / 不适用 52；期望分布：强匹配 117 / 需确认 81 / 不适用 52。

## 文本抽取（15 例）

| 字段 | 准确率 |
|---|---|
| name | 100.0% |
| employees | 100.0% |
| assets_wan | 100.0% |
| annual_sales_wan | 100.0% |
| vat_taxpayer | 100.0% |
| rd_expense_wan | 100.0% |
| ip_formed | 100.0% |
| industry | 100.0% |
| taxable_income_wan | 100.0% |
| innovative_sme_certified | 100.0% |

## 超范围拒答（15 例）

- 拒答率 100.0%，误答 0 例。
- 判定口径：intent=out_of_scope、答复含「9 份 / 5 条 / 无法判断」边界说明、cards/citations 为空、不套用 5 条政策 verdict、不出现编造金额。

## 耗时（离线，单次进程）

| 类别 | P50 (ms) | P95 (ms) |
|---|---|---|
| profile 判定 | 0.08 | 0.15 |
| text 抽取 | 0.03 | 0.27 |
| question 问答 | 0.02 | 0.03 |

## 失败明细（0 条）

无失败。全部 80 例与期望一致（期望标签为人工按原文推导，非官方口径）。

## 复算命令

```bash
cd <REPO>
python demo/evaluation/run_eval.py \
  --out-md docs/evaluation_report_v1.md \
  --out-json docs/evaluation_report_v1.json \
  --failures-csv docs/eval_failures_v1.csv
```
