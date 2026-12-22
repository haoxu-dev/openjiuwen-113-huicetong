# 系统架构说明（architecture）

> **v21.37 模块化结果页（2026-12-22）**：结果区从“纵向堆叠”改为模块化——总览条 + 全宽官方证据带（官方智能体已运行 + 4 角色链 + 真实指标）+ 左「五条判定」/右「助手工作台」收拢卡（默认只显示摘要，点「展开助手」显示 chips/追问/建议）+ 独立轨迹抽屉；移动端单列，判定/金额/锚点不变。


> **v21.36 更新（2026-12-22）**：主流程仍为 `Workflow + Runner` 调度 4 个业务 `WorkflowComponent`（PolicyWatcher/Parser/Matcher/MaterialComposer），每请求独立 session；`/api/assistant/guide` 新增第 5 个官方组件 `AssistantAdvisorComponent`（默认离线不调模型，开启可选润色时只润色识别/追问/建议、不改判定/金额；响应含 `runtime=openjiuwen.Workflow` 与角色级 `workflow_trace`）；前端首屏常驻官方徽标，结果区官方证据条前置到判定列表上方并可展开真实 Workflow 轨迹；「可选润色」折叠进高级设置。SDK 缺失或官方 Workflow 异常时 `/api/assistant/guide` 回退直接调用并返回 `runtime="direct-fallback"`、`workflow_trace=[]`，不冒充官方执行；详见 `docs/scoring_evidence_map.md` 与 `demo/OFFICIAL_RUNTIME_EVIDENCE.md`。


> 配套图示：`补充材料/01_系统架构图.png`（位于赛事提交包同级目录）。本文件只讲清分层与数据流。

## 一句话

惠策通是一套"政策原文 → 硬门槛 → 三值判定 → 原文证据链"的确定性推理系统，四个业务智能体由 openJiuwen 官方 Workflow 编排执行。

## 分层

```
┌─────────────────────────────────────────┐
│ 展示层  web/index.html（单页，无框架）      │
│   企业画像输入 / 判定结果 / 原文锚点展开     │
└──────────────────┬──────────────────────┘
                   │ POST /api/match  (FastAPI)
┌──────────────────▼──────────────────────┐
│ 接入层  server.py                        │
│   输入校验 / 引擎选择 / 异常兜底 / 静态服务  │
└──────────────────┬──────────────────────┘
                   │ jiuwen_runtime.run()
┌──────────────────▼──────────────────────┐
│ 编排层  openJiuwen 0.1.21 官方引擎         │
│   WorkflowComponent ×4 → Workflow → Runner │
└──────────────────┬──────────────────────┘
                   │
┌──────────────────▼──────────────────────┐
│ 业务层  agents.py / core.py              │
│   PolicyWatcher → Parser → Matcher       │
│   → MaterialComposer                     │
│   corpus.json（9 份 gov.cn 政策原文）      │
└──────────────────┬──────────────────────┘
                   │
┌──────────────────▼──────────────────────┐
│ 辅助层  chat.py / memory_layers.py /      │
│   watchlist.py / agentic.py（可选模型路径） │
└─────────────────────────────────────────┘
```

## 四个业务智能体（官方 WorkflowComponent）

| 组件 | 职责 | 输出 |
|---|---|---|
| PolicyWatcher | 扫描语料库 | 9 份文件 / 153 行原文清单 |
| PolicyParser | 正则抽取硬门槛 | 12 个门槛（300万/300人/5000万/25%/20%…），每个带原文行号 |
| PolicyMatcher | 画像比门槛 | 5 条三值判定（强匹配/需确认/不适用），带证据与金额 |
| MaterialComposer | 组织申报材料 | 申报依据分段 + 待补字段清单 |

每个组件的 `trace_metadata()` 向官方可观测链路上报处理量：离线内核路径为 33 步执行轨迹；默认官方 `openJiuwen.Workflow` 路径（含画像驱动的规则规划、规划步骤与四角色交叉复核）实测为 44–45 步（随画像浮动）。两者判定结果逐项一致，仅可观测步骤数不同。

## 关键设计

- **门槛来自原文，不写死**：所有阈值运行时从 `corpus.json` 正则抽取，抽不到即报错，不猜数。
- **判定可追溯**：每条结论附 `doc_id#L行号` + gov.cn URL，前端点开即读原文逐字核对。
- **引擎可降级**：官方 SDK 装不上时自动回退本地 `Orchestrator`，判定结果一致——保底，不是默认。
- **输入严格校验**：负数、NaN、Infinity、超大数一律返回 422，不产生"没填反而强匹配"。
