# 性能 A/B 证据闭环（perf-ab-evidence）

> 同一个问题，在隔离副本跑修复前后对照，并**证明省了多少**——本插件把这一概念做成
> 原生插件：**协议 → 实测数据核验 → 统计判定 → 声明防夸大** 的可复现证据闭环。

## 定位与边界

- **本插件只负责核验"声称的性能提升"是否有合格的同负载 A/B 证据支持，并限制声明幅度。**
- **不是** profiler / 性能监测 / 压测工具：不采样 CPU、不找热点、不执行 benchmark、不改代码。
- 与 `performance-profiling-helper` / `web-performance-auditor` 的分工：
  - 它们负责**找慢点 / 审计**（定位瓶颈、给出优化建议）；
  - 本插件只负责**核验修复前后证据和限制声明幅度**（有没有证据、能宣称多少）。

## 组成

| 组件 | 类型 | 作用 |
| --- | --- | --- |
| `perf_protocol_build` | Tool | 构建确定性配对 A/B 协议（run_plan、pass_criteria、protocol_hash、中文摘要） |
| `perf_ab_audit` | Tool | 核验实测样本：哈希/样本/元数据/正确性校验 + 中位数相对改善 + 确定性 bootstrap 95% CI + 证据 bundle/注释 |
| `perf_claim_audit` | Tool | 审核量化性能声明（百分比/倍数/前后值）是否被证据支持，防夸大 |
| `PerfEvidenceRail` | Rail | 运行时护栏：拦截缺证据或超过 95% CI 下界可支持上限的性能提升声明 |
| `perf-ab-evidence-workflow` | Skill | 五步强制工作流与边界说明 |

## 判定规则（perf_ab_audit）

`verdict` 取值：`PROVEN` / `INCONCLUSIVE` / `REGRESSION` / `INVALID` / `CORRECTNESS_CHANGED`。

- 仅当 95% CI 下界 > 0 且实测相对改善 ≥ `min_relative_gain` 阈值时为 `PROVEN`；
- `max_claimable_gain_pct` = PROVEN 时的 95% CI 下界（保守可宣称上限），其余为 0；
- 正确性证据：两侧输出哈希相等，或显式 `correctness_preserved=true`；
  哈希不等且未声明 → `CORRECTNESS_CHANGED`；证据缺失/非法 → `INVALID`。

## 声明防夸大（perf_claim_audit / Rail）

- 声明的改善幅度不得超过 `max_claimable_gain_pct + 1`（容忍 1 个百分点）；
- 倍率声明（"提速 2 倍"）有歧义，**优先用百分比**（倍率按 (N-1)×100% 解释）。

## 使用

```
# 1) 构建协议
perf_protocol_build(workload_id, metric, unit, direction, samples, input_hash, ...)
# 2) 用户/上游在同一负载/输入/环境跑修复前后对照（本插件不执行），采集样本
# 3) 审计证据
perf_ab_audit(protocol, before, after, output_hash_before, output_hash_after, ...)
# 4) 审核声明
perf_claim_audit(claim_text, evidence)
```

## 特性

- 纯 Python 标准库 + 宿主 openjiuwen SDK；**离线、确定性、无第三方包、无网络**。
- 固定 seed 同输入逐次一致（protocol_hash / run_plan.sequence / bootstrap CI / evidence_id）。
- 不改仓库 / 旧插件；不抄外部源码；证据块以单行 HTML 注释内嵌，可被正则提取还原。

## 已知限制

- 未上传平台、未改仓库、未动旧插件；不执行 benchmark。
- bootstrap 基于"样本可代表总体"的独立性假设；CI 不是概率保证。
- 倍率声明有歧义，优先百分比。结论仅限本证据、该负载与环境，不替代人工性能评审。

## 已知限制（补充）

- 实测样本由调用方/模型贴入；本插件重算样本一致性、统计与声明上限，但**无法证明样本确实真实采集过**，也不能阻止伪造一组自洽数据。
- 证据块是自包含 HTML 注释，任何能写回复的人都能生成；生产使用应配合受控 runner/日志留痕。
- 样本量小时置信区间不稳定（samples<10 会警告）；bootstrap 为固定 seed 近似，不是严格概率保证；离群值/顺序效应未做额外检验。
- 中文声明提取优先覆盖百分比/倍数/前后值；英文表述、中文数字（三成/一半）和纯绝对差值（快 30ms）可能不会被识别为量化声明，需改写后再核验。
- strict 模式下内部异常 fail-closed。
