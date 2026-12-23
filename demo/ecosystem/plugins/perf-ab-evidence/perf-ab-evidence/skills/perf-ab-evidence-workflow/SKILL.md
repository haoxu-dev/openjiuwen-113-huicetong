---
name: perf-ab-evidence-workflow
description: 性能 A/B 证据闭环工作流。当用户声称某次优化"提升了性能/降低了延迟/提速了 N 倍"、需要对比修复前后性能、审核性能数字是否夸大、或需要可复现的 A/B 实测证据时使用本技能。不用于定位慢点或压测执行。
---

# 性能 A/B 证据闭环工作流

## 何时使用

- 用户声称"优化后性能提升 X%"、"延迟降低 X%"、"提速 N 倍"等量化改善，需要证据支持。
- 需要对同一负载做修复前后对照，并产出可复现、可审计的实测证据。
- 需要审核一段文字里的性能声明是否夸大（防夸大）。
- 需要给结论附上 95% CI 下界以内才可宣称的保守幅度。

**不适用**：定位热点、CPU 采样、执行 benchmark、修改代码——这些由
`performance-profiling-helper` / `web-performance-auditor` 等工具负责；
本插件只负责**核验修复前后证据和限制声明幅度**。

## 强制流程（五步，缺一不可）

1. **定义协议** → 调用 `perf_protocol_build`：
   确定 `workload_id` / `metric` / `unit` / `direction` / `input_hash` /
   `environment_id` / `samples`（≥10 对更稳）/ `warmup` / 修复前后命令模板。
   得到确定性配对顺序（run_plan.sequence）、pass_criteria 与 protocol_hash。
   - `direction`：延迟/耗时/内存等越小越好选 `lower_better`；吞吐/QPS 等越大越好选 `higher_better`。
   - 注意 warnings：samples<10 提示"置信区间可能不稳定"；warmup=0 提示"冷启动可能污染结果"。

2. **同一负载对照执行**（由用户/上游完成，本插件不执行）：
   同一负载、同一输入、同一环境，分别跑修复前/后，保持**相同样本数**；
   按 run_plan.sequence 顺序执行（AB/BA 随机化已固定 seed）。
   保留两侧输出的**正确性证据**：`output_hash_before == output_hash_after`，
   或显式 `correctness_preserved=true`。不 cherry-pick 样本、不改输入/环境。

3. **审计证据** → 调用 `perf_ab_audit`：
   传入 protocol 与 before/after 样本数组（及正确性证据）。只有
   `verdict == "PROVEN"` 才可宣称提升：
   - `INCONCLUSIVE` → 写"证据不足/未证明"，不得宣称提升；
   - `REGRESSION` → 写"实测变慢/回归"，如实报告；
   - `CORRECTNESS_CHANGED` / `INVALID` → 输出正确性未证明或证据无效，**不可比较、不得宣称优化**，补齐证据后重审。

4. **审核声明防夸大** → 写成文字前调用 `perf_claim_audit`：
   声称的百分比/倍数**不得超过 `max_claimable_gain_pct`（95% CI 下界，容忍 1 个百分点）**。
   把 audit 输出的 `evidence_comment` **原样附在回复末尾**（单行 HTML 注释块），
   供运行时护栏与后续复核提取。
   - 倍率声明（"提速 2 倍"）有歧义，**优先用百分比**；倍率按 (N-1)×100% 解释。
   - 声明方向须与指标方向一致（"延迟提升 30%"属方向矛盾，无法核验）。

5. **写报告**：
   写清中位数（before→after+单位）、95% CI、样本量、证据 id、协议哈希；
   声明幅度只在 CI 下界以内；**不编造、不外推未测场景**。

## 边界（必须遵守）

- 不定位热点、不采样、不运行 benchmark、不修代码。
- 不保证未来/生产环境提速；结论仅限**本证据、该负载与环境**。
- 不替代人工性能评审。
- 不预测未测数据；bootstrap 基于"样本可代表总体"的独立性假设，CI 不是概率保证。

## 示例问法

- "我说这次重构让 p95 延迟降了 30%，帮我核验证据并给出可宣称的幅度。"
- "对 checkout 接口做修复前后 A/B 对照，生成测试协议并审计我采集的样本。"
- "这段话里'性能提升 2 倍'有没有证据支持？帮我审核防夸大。"
- "把这次优化的实测结论写成报告，附上可复现的证据块。"