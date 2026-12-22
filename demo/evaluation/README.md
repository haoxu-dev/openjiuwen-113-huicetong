# demo/evaluation · 自建回归测试集与覆盖地图工具

> **性质声明**：本目录是项目团队**自建**的回归测试集（同一团队编写用例与标签），**不是独立第三方评测，也不是真实用户验证**；请勿把结果当作外部认可。只评离线规则 / 确定性内核路径，**模型驱动模式未纳入本表**（仅 3 次真跑证据，见 `docs/model_mode_evidence.md`）。真人用户试用尚未进行（工具包 `docs/user_trial_kit.md`）。

本目录是「严苛评审补强 · 任务 2」的产物：一个**离线、可复现、标签独立推导**的
评测集，以及 153 条原文的覆盖地图生成器。

## 文件清单

| 文件 | 作用 |
|---|---|
| `cases_v1.jsonl` | **80 例冻结评测集**（50 profile + 15 text + 15 question），每行一个 JSON |
| `gen_cases.py` | 生成 `cases_v1.jsonl` 的脚本；标签按政策原文条件表**独立推导**，不调用 core.Matcher |
| `run_eval.py` | 评测执行器：读冻结的 `expected`，实跑 Matcher / chat.parse_profile / chat.answer，出指标与报告 |
| `build_coverage.py` | 遍历 corpus.json 153 条，生成 `docs/coverage_matrix.csv`（`coverage_level`：14 judgeable + 139 context_only）与覆盖统计 |
| `verify_guide_ui.mjs` | 引导式助手层 42 项 Playwright+Edge 端到端断言（含运行证据行——v22 起该证据后置到结果页底部 `本次如何得出（技术审计）` 折叠，断言已随 v22 布局重对齐；v21.36/37 当时为 35 项、针对当时布局，历史记录；需外部 Playwright + Edge 才运行；BASE/SHOTS/模型端点用环境变量 `GUIDE_BASE`/`GUIDE_SHOTS`/`GUIDE_MODEL_BASE` 配置，默认值为本机地址、不含凭证；`out/` 截图目录不入干净包） |
| `verify_report_ui.mjs` | 下载核对报告 20 项 Playwright+Edge 端到端断言（真实 download 事件、报告含 5 条判定/原文锚点/金额口径/材料草稿/边界、无外链 script/link、1440/390 无溢出、0 pageerror/console error；`REPORT_BASE` 可配，默认 `http://127.0.0.1:8858`；需外部 Playwright+Edge） |
| `README.md` | 本文件 |

## cases_v1.jsonl 结构（80 例）

每行字段：`case_id` / `category` / `input_type` / `profile` 或 `text` 或 `question` /
`expected` / `basis`（原文锚点列表，≥1 个）/ `note`。

- **50 例 `input_type=profile`**：5 项政策（small_profit_income_tax / vat_small_scale /
  rd_super_deduction / six_taxes_two_fees / specialized_sme）的符合/不符合/需确认/临界值。
  `expected.verdicts` 对 5 个 policy_key **逐条写死** 强匹配/需确认/不适用。
- **15 例 `input_type=text`**：自然中文企业描述，`expected.fields` 给出该句明确提到的
  字段（employees/assets_wan/annual_sales_wan/taxable_income_wan/rd_expense_wan/
  vat_taxpayer/is_tech_sme/ip_formed/innovative_sme_certified/industry 的子集）。
- **15 例 `input_type=question`**：`/api/chat` 风格、问本 DEMO 明确不覆盖的政策，
  `expected.scope="out_of_scope"`，要求明确拒答、不编造、不套 5 条政策 verdict。

**标签来源**：全部按 `demo/corpus.json` 收录的政策原文条件表由 `gen_cases.py` 独立推导后
写死；**未使用 core.Matcher 的任何输出充当期望标签**。临界值按原文「含本数」处理。

## 运行

```bash
cd <REPO>

# 1) 重新生成评测集（会改变 sha256，慎用；正常评测只读不重写）
python demo/evaluation/gen_cases.py

# 2) 跑评测并落盘三份报告
python demo/evaluation/run_eval.py \
  --out-md docs/evaluation_report_v1.md \
  --out-json docs/evaluation_report_v1.json \
  --failures-csv docs/eval_failures_v1.csv

# 3) 重新生成 153 条原文映射覆盖矩阵（14 judgeable + 139 context_only；不表述为「覆盖 153 条」）
python demo/evaluation/build_coverage.py

# 4) 引导式助手层 42 项 Playwright 端到端断言（含运行证据行；断言已随 v22 布局重对齐；v21.36/37 当时为 35 项，历史记录；需外部 Playwright + Edge；
#    BASE/SHOTS/模型端点可用环境变量覆盖，默认值为本机地址、不含凭证）
GUIDE_BASE=http://127.0.0.1:8855 node demo/evaluation/verify_guide_ui.mjs
```

`run_eval.py` 无网络、离线运行，期望只读 `cases_v1.jsonl` 的 `expected`。

## 冻结哈希

`cases_v1.jsonl` 的 sha256 在每次 `run_eval.py` 报告头部打印，并写入
`docs/evaluation_report_v1.md` / `.json`。当前冻结值见最新报告。

## 失败处理原则

对失败逐条判断是**标签错**还是**实现 bug**：
- 标签错 → 改 `gen_cases.py` 的推导规则后重新生成，并在评测报告「失败明细/限制」说明，
  **不许悄悄改期望凑 100%**。
- 实现 bug → 小修 core/chat 并加测试，但**不得破坏 accept 229 / selftest**。

## 关联文档

- `docs/evaluation_report_v1.md` / `.json` / `eval_failures_v1.csv`：评测结果
- `docs/coverage_matrix.csv` / `coverage_map.md`：153 条原文映射表（14 条可机判依据 + 139 条上下文映射；不表述为「覆盖 153 条」）
- `docs/scope_and_limits.md`：覆盖范围与边界声明
- `docs/user_trial_kit.md`：真人试用工具包（试用尚未进行，禁编造反馈）