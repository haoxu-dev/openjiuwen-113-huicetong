# 模型驱动模式现场证据（model_mode_evidence）

> 说明「模型自主决策 + 工具调用」这条路径**如何被真实验证**、**如何用任意 OpenAI 兼容端点复现**，以及**为什么交付包不内置端点或凭证**。
> 配套脚本：`demo/verify_model_mode.py`；现场复验入口见下方。

> **v21.36 更新（2026-12-22）**：`POST /api/assistant/guide` 的模型辅助/离线引导现由官方 `AssistantAdvisorComponent(WorkflowComponent)` 经 `Workflow + Runner` 调度；模型配置只存在于组件实例内（不进入 inputs/trace/文件），默认离线不调模型；模型不可达时组件内降级 `degraded=true` 且不改变 `/api/match` 判定。响应 `workflow_trace` 仅含 `AssistantAdvisor` 角色与 mode，不含端点/凭证。自检：`demo/selftest_workflow_evidence.py`（16/0，覆盖非法端点 400、模型降级、判定不变、SDK/Workflow 回退 direct-fallback 不冒充官方）。UI 将「可选润色（模型辅助，默认关闭）」折叠到高级设置，结果区官方 Workflow 证据条前置到判定列表上方；见 `docs/scoring_evidence_map.md`。

## 一句话

五个角色（调度 / 巡库 / 解析 / 判定 / 备料）由模型驱动协作：模型只负责“想清楚该查什么、怎么解释”，**三值判定、金额、原文锚点全部来自 `core.py` 的确定性内核**，模型无法编造政策数字。端点未配置或调用失败时回退离线内核，判定口径完全一致。

## 本次现场验证（2026-12-21 23:44 北京时间）

- 在本地真实 OpenAI 兼容端点（脱敏，不随包提供）上实际运行 `verify_model_mode.py`，模型 `glm-5.4`，本轮耗时 **12.0 秒**；
- 结果：**`MODEL_MODE_OK`**、`runtime=AgenticOrchestrator (模型+工具)`、`agentic=true`；
- 轨迹 **16 步**、**8 次工具调用**（`survey_corpus` / `extract_gates` / `compare_profile` / `draft_material` 及明细读取；模型未点名关键工具时由调度器按流水线补齐并在 trace 标注）；
- 模型输出调度计划 + 四角色交叉复核 + 企业建议；政策判定来自确定性内核；
- 脱敏证据 JSON：`demo/live_proof/model_live_20261221.json`（sha256 `ecf7bb1163e10bc58718af3b99301a1c77e36eddb9ca725b1e1957d37d0717cb`），**不含端点地址/端口/API key/凭证/本机绝对路径**。

### 3 次复跑（同一画像、真实端点）

| 运行 | 时间（北京时间） | 耗时 | 轨迹步数 | 工具调用 | 5 条判定 |
|---|---|---:|---:|---:|---|
| 1（证据 JSON） | 2026-12-21 23:44:52 | 12.0s | 16 | 8 | 与基线一致 |
| 2 | 2026-12-22 00:01:16 | 9.9s | 16 | 8 | 完全一致 |
| 3 | 2026-12-22 00:01:24 | 8.7s | 16 | 8 | 完全一致 |

三次均 `MODEL_MODE_OK`，模型只做调度计划/交叉复核，三值判定与确定性内核完全一致（不会因模型产生分歧）。

### 引导助手层模型辅助（/api/assistant/guide）真跑（2026-12-22 本地实测）

引导式助手层的模型辅助模式（`demo/assistant.py` 的 `model_guide`，只做画像抽取/追问/建议润色）
在同一本机 OpenAI 兼容端点上真跑成功：耗时 **5.4s**、`model_used: true`、`degraded: false`，
判定仍 04/01/00 不变（三值判定/金额/锚点只来自确定性内核）。脱敏记录
`docs/assistant_model_live_20261222.json`（无 URL/key/凭证）；流程与严格校验说明见
`docs/assistant_guide_evidence.md`；42 项 Playwright 端到端复跑命令
`GUIDE_BASE=… node demo/evaluation/verify_guide_ui.mjs`（需外部 Playwright + Edge，端点/凭证不随包）。
本节为历史模型驱动实录之外的新增引导层实测，不改变上文 3 次 agentic 真跑记录。

v21.35 起新增可见的运行证据行（`#official-runtime`），v22 起后置到结果页底部 `本次如何得出（技术审计）` 折叠（不再前置到结果区顶部或首屏），数据来自 `/api/match` 真实返回的
`runtime/trace/memory.official` 与 `/api/runtime.sdk_version`，离线回退时如实显示「离线回退（未加载
openjiuwen SDK）」；该行说明与字段来源见 `docs/assistant_guide_evidence.md`「结果页『本次如何得出（技术审计）』折叠内的运行证据」一节，
此处不重复。判定口径不变：模型只影响识别/追问/建议文案，三值判定/金额/锚点仍只来自确定性内核。

## 失败降级（故障注入自检）

`python demo/model_resilience_check.py` → `RESILIENCE_OK`（纯本地回环临时端点，无外网/无凭证）：
- 端点超时（> timeout）→ 自动回退 `offline.Orchestrator (确定性内核)`，`agentic=False`，5 条判定与规则基线一致；
- 端点 HTTP 500 → 同样回退离线内核，不崩溃、不假答；
- 端点返回 3xx 重定向 → 不跟随，直接回退离线内核；
- 端点返回非 JSON 脏内容 → 不崩溃，模型未调用的关键工具由调度器补齐；判定/金额/锚点仍全部来自确定性内核，判定与基线一致，不采信脏文本里的数字。
记录见 `docs/model_resilience_check.txt`。

## 端点安全（SSRF 防护）

- 请求体端点由**服务端**校验与转调（浏览器不直连模型端点）：`validate_llm_base` 仅允许 `http`/`https`，禁止内嵌账号密码、`query`、`fragment`；对公网域名执行 `getaddrinfo` 解析，**任一解析结果不是公网 IP 即拒绝**；拒绝私网/链路本地/组播/未指定/保留 IP 字面量、`.local`/`.internal` 后缀与常见云元数据主机名；非法端点返回 400 `INVALID_LLM_BASE_URL`。
- 不自动跟随 3xx 重定向（`_NoRedirectHandler`），防止公网端点 302 到回环/元数据地址绕过校验；故障注入包含 `redirect` 用例。
- 本机回环地址（`127.0.0.0/8`、`::1`、`localhost`）**默认拒绝**；做本地模型演示（如本机 Ollama / 本地反代）时，启动服务端加环境变量 `HUICE_ALLOW_LOCAL_LLM=1` 才会放行（`verify_model_mode.py` 命令行方式直接读 env，不受此限）。公网端点建议使用 `https://`。
- 本 DEMO 服务默认只监听 `127.0.0.1`；若公网部署，请改用服务端环境变量配置端点并关闭请求体配置。**交付包不含任何端点或凭证**。

## 轨迹摘要（完整 16 步见证据 JSON 的 `trace` 字段）

1. `Orchestrator` 调度思考（模型给出本次调度计划）
2. `PolicyWatcher` 调用 `survey_corpus` → 9 份原文 / 153 条
3. `PolicyParser` 调用 `extract_gates` → 12 个数值门槛
4. `PolicyMatcher` 调用 `compare_profile` → 三值判定
5. `MaterialComposer` 调用 `draft_material` → 申报材料草稿
6. 四角色各自交叉复核 → `Orchestrator` 复核结论 + 企业建议 + 任务完成耗时

## 如何复现（任意 OpenAI 兼容端点）

模型端点由审核方自备、运行时临时传入，**不写死、不落盘、不进交付包**。三选一：

1. **命令行一键验证**：
   ```bash
   python demo/verify_model_mode.py --base-url http://<你的端点>/v1 --model <模型名> --timeout 60
   # 可选：落一份脱敏证据
   python demo/verify_model_mode.py --base-url http://<你的端点>/v1 --model <模型名> --timeout 60 --save-proof demo/live_proof/model_live_<日期>.json
   ```
2. **环境变量**：
   ```bash
   HUICE_LLM_BASE_URL=http://<你的端点>/v1 HUICE_LLM_MODEL=<模型名> python demo/verify_model_mode.py
   ```
3. **主站 UI**：技术记录抽屉 →「模型增强（可选）」填 Base URL + 模型名（API Key 可选，仅当前页面内存）→ 点「用模型自主决策重跑」。请求体临时携带配置，仅本次请求使用，不保存、不写 localStorage、不打印到控制台或 trace。若填本机回环地址（如 `http://127.0.0.1:11434/v1`），服务端需设置 `HUICE_ALLOW_LOCAL_LLM=1`。

服务端也可用环境变量常驻配置：`HUICE_LLM_BASE_URL` / `HUICE_LLM_MODEL` / `HUICE_LLM_TIMEOUT`。`/api/agentic/capability` 的 `model_available` 仍以服务端 env 为准；`request_config_supported=true` 表示支持请求体临时传入端点。

## 边界与合规声明

- **包内不含端点 / 凭证**：代码与交付材料只从环境变量或请求体临时读取模型地址，绝不把 `base_url` / `api_key` 写入日志、文件、trace 或异常文案；审核方需自备端点。
- **默认离线路径不依赖模型**：未配置端点时 `mode=rule` 与 `/api/match` 照常工作；`mode=model` 明确返回 `503 MODEL_ENDPOINT_NOT_CONFIGURED`，绝不静默用规则轨迹冒充模型思考。
- **判定口径一致**：模型路径与规则路径共用同一确定性内核，三值判定、金额、锚点完全相同。
