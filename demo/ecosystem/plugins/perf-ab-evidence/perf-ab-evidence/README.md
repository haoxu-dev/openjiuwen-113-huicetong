# 性能 A/B 证据闭环（perf-ab-evidence）· 内层包

本目录是 `perf-ab-evidence` 插件的负载（payload）。外层 `plugin.yaml` + 本目录
`manifest.json` 构成一个 `agent-plugin` 类型的 Agentic Hub 原生插件包。

## 目录结构

```
perf-ab-evidence/
├── manifest.json              # 插件清单（身份 / tools / rails / skills / tags）
├── README.md                  # 本文件
├── assets/icon.png             # 图标
├── lib/perf_ab_core.py         # 共享纯逻辑（不依赖 openjiuwen，确定性）
├── tools/
│   ├── perf_protocol_build.py  # Tool 1：A/B 协议构建（PerfProtocolBuildTool）
│   ├── perf_ab_audit.py        # Tool 2：A/B 证据审计（PerfAbAuditTool）
│   └── perf_claim_audit.py     # Tool 3：声明防夸大审计（PerfClaimAuditTool）
├── rails/perf_evidence_rail.py # Rail：性能证据护栏（PerfEvidenceRail）
├── skills/perf-ab-evidence-workflow/SKILL.md  # 五步强制工作流
├── examples/                  # 3 个真实示例（input/output 均为实际调用生成）
└── tests/test_plugin.py        # unittest（≥40 项）
```

## 快速开始

```python
# 协议 -> 审计 -> 声明审核（全部确定性、离线）
from tools.perf_protocol_build import PerfProtocolBuildTool
from tools.perf_ab_audit import PerfAbAuditTool
from tools.perf_claim_audit import PerfClaimAuditTool

build = PerfProtocolBuildTool()
audit = PerfAbAuditTool()
claim = PerfClaimAuditTool()

protocol_result = await build.invoke({
    "workload_id": "checkout-api", "metric": "p95_latency", "unit": "ms",
    "direction": "lower_better", "samples": 12, "input_hash": "sha256:...",
})
# ... 用户在同一负载/输入/环境跑修复前后对照，采集 before/after 样本 ...
audit_result = await audit.invoke({
    "protocol": protocol_result["protocol"],
    "before": [...], "after": [...],
    "output_hash_before": "...", "output_hash_after": "...",
})
claim_result = await claim.invoke({
    "claim_text": "本次优化后 p95 延迟降低 35%",
    "evidence": audit_result["evidence_bundle"],
})
```

## 依赖

- 仅 Python 标准库 + 宿主 `openjiuwen` SDK（`openjiuwen.core.foundation.tool`、
  `openjiuwen.core.single_agent.rail`）。无第三方包、无网络。

## 测试

```bash
# 在仓库根目录（含本内层目录的父级）运行；需 PYTHONPATH 指向 openjiuwen SDK
python -m unittest discover -s perf-ab-evidence/tests -v
```

## 边界

只核验修复前后证据和限制声明幅度；不定位热点、不采样、不运行 benchmark、不修代码、
不保证未来/生产提速。详见外层 README 与 SKILL.md。

## 已知限制（补充）

- 实测样本由调用方/模型贴入；本插件重算样本一致性、统计与声明上限，但**无法证明样本确实真实采集过**，也不能阻止伪造一组自洽数据。
- 证据块是自包含 HTML 注释，任何能写回复的人都能生成；生产使用应配合受控 runner/日志留痕。
- 样本量小时置信区间不稳定（samples<10 会警告）；bootstrap 为固定 seed 近似，不是严格概率保证；离群值/顺序效应未做额外检验。
- 中文声明提取优先覆盖百分比/倍数/前后值；英文表述、中文数字（三成/一半）和纯绝对差值（快 30ms）可能不会被识别为量化声明，需改写后再核验。
- strict 模式下内部异常 fail-closed。
