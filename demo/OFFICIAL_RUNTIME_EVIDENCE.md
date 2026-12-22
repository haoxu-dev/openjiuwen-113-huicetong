# 本地 openJiuwen 框架运行证据 · 可复现证据（OFFICIAL_RUNTIME_EVIDENCE）

> 文件名含 OFFICIAL 是历史命名；本文件记录本地 openJiuwen 开源框架的编排证据，不代表政府官方认证或背书。

> **v22 一致性修订（2026-12-22）**：`openJiuwen Workflow+Runner` 是**本地开源框架**的编排能力（技术审计用），**不是政府官方认证或官方背书**；本文件中的「官方 SDK / 官方引擎 / 官方 Workflow」等历史措辞均指该开源框架，v22 起统一理解为「本地 openJiuwen 框架」。首屏只放主名/副标题/输入/样例/边界；技术证据后置到结果页底部 `本次如何得出（技术审计）` 折叠；材料统一叫 `申报依据与材料草稿（非官方申报表）`。主名、三值术语、判定内核未变。此前平台记录为 v21.37（1/10，2026-12-22 18:34）；本包为 v22 修订提交版。
>
> **v21.36 更新（2026-12-22，历史记录；v22 已将证据后置）**
>
> - **UI 证据前置（v21.36 当时布局，v22 已改为折叠）**：当时的版本曾把 `openJiuwen Workflow+Runner · 4 角色 · 独立 Session` 徽标常驻首屏、运行证据条前置到结果区判定列表上方（4 角色 / trace 行数 / LongTermMemory 条数 / 独立 Session / 本次耗时），可点击展开真实 Workflow 轨迹时间线（Start → PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer → End）。「可选润色（模型辅助）」折叠进高级设置，默认关闭，首屏不出现模型开关。**v22 修订：徽标与证据条不再前置，全部后置到结果页底部 `本次如何得出（技术审计）` 折叠，证据本身不删除。**
> - **引导助手也进框架 Workflow**：`/api/assistant/guide` 新增 `AssistantAdvisorComponent(WorkflowComponent)`，由 `openjiuwen.core.workflow.Workflow + Runner` 调度（每次请求独立 session）；默认离线不调模型，开启时复用 `model_guide` 的严格校验/降级；响应新增 `runtime="openjiuwen.Workflow"` 与只含角色/模式的 `workflow_trace`（不含端点/凭证）。SDK 不可用时兼容回退原实现；主流程 `/api/match` 判定不变。
> - **可复现自检**：`demo/selftest_workflow_evidence.py`（16/0：runtime、4 业务角色 trace + Orchestrator/ExperienceMemory、五条判定 04/01/00、LongTermMemory 首次写入/同画像命中/异画像隔离、AssistantAdvisor 离线与模型降级、非法端点 400、SDK 缺失/Workflow 异常回退 `runtime=direct-fallback` 且 `workflow_trace=[]` 不冒充框架执行）；`demo/evaluation/verify_official_ui.mjs`（v21.36/37 当时 11/0，历史记录；v22 已按新布局重对齐为 16/0）。




> **官方引擎现在是默认**：运行 `python setup_official_runtime.py`（从随包 `vendor/` 的 wheel 本地安装，不联网）后，`server.py` 自动启用 openJiuwen 0.1.21 官方 `WorkflowComponent + Workflow + Runner`，`/api/runtime` 返回 `{"active":"openjiuwen.Workflow","sdk_version":"0.1.21","error":""}`。2026-12-03 主线实测确认。

> 四个业务智能体的判定结果与离线内核**逐项一致**：5 条判定 / 12 门槛 / 默认官方 Workflow 44–45 步轨迹（随画像浮动）（离线内核 33 步）/ 5 个 trace 智能体。`python measure_steps.py` 用四个不同画像实测轨迹步数，输出 `TRACE_STEPS [["A",45],["B",44],["C",44],["D",44]]`，可复跑该范围。

> 官方记忆默认使用 SDK 自带的 `ShelveStore` 文件型 KV（持久化到 Demo 目录下的 `.memory/`），服务重启后经验仍在；可用 `HUICETONG_MEMORY_DB` 改指向别的目录，`python selftest_memory_persist.py write` + `read` 两个独立进程可复现。

> 仅在 Python 版本不符等无法安装 SDK 的情况下，`server.py` 自动回退到本地 `Orchestrator`，判定结果不受影响——这是保底，不是默认。

> 另有一条**无需外部模型的智能体协作路径**：`/api/agentic/run`（页面「现场重跑轨迹」按钮），按画像规划读哪几条原文、调用工具逐条读取、再由四角色交叉复核；runtime 明确标注 `AgenticOrchestrator (规则规划+工具)`，不冒充模型思考，判定与默认路径逐项一致。

> 文件里的路径、端口、端点全部为占位符，符合 Q41 合规要求。



## 一句话结论



四个业务智能体（PolicyWatcher / PolicyParser / PolicyMatcher / MaterialComposer）已包装为官方 `WorkflowComponent`，由官方 `Workflow` 图与 `Runner.run_workflow()` 执行；同一企业画像的判定结果与接入前内核**逐项一致**：`5 条判定 / 12 个门槛`；默认官方 Workflow 轨迹为 `44–45 步`（随画像浮动），离线内核为 `33 步`，两者都有 `5 个 trace 智能体`。



---



## 1. 默认可复现路径（评委机器，随包离线安装官方 SDK）



```bash

cd <DEMO目录>

python -m pip install -r requirements.txt

python setup_official_runtime.py   # 必做：从随包 wheel 离线安装官方 openJiuwen 运行时

python server.py

python accept.py        # 另开一个终端；229/229 全过

```



打开 `http://127.0.0.1:<DEMO端口>/`，直接填表判定。按上面步骤安装后，`/api/runtime` 显示 `openjiuwen.Workflow`，这是**默认路径**。



## 1b. 保底路径（SDK 无法安装时）



```bash

cd <DEMO目录>

python -m pip install -r requirements.txt

python server.py

```



仅在 Python 版本不符等原因导致 `setup_official_runtime.py` 无法安装 SDK 时，服务会自动回退到本地 `Orchestrator`；判定结果与官方 Workflow 路径逐项一致。这是保底，不是默认。



浏览器打开 `http://127.0.0.1:<DEMO端口>/`，在「执行轨迹」tab 顶部可见：



```text

本次运行时  openjiuwen.Workflow

四个业务智能体（加一个 Orchestrator 调度器，共 5 个 trace 节点）由 openJiuwen 官方 Workflow / Runner 编排，图引擎自动生成会话与检查点

官方记忆  openjiuwen.LongTermMemory（ShelveStore 文件持久化；同画像跨请求读取上次缺失字段，写入本次真实判定）

```



机器可读核验：



```bash

curl http://127.0.0.1:<DEMO端口>/api/runtime

```



在**已安装官方 SDK 的现场环境**中的实测输出：



```json

{"active": "openjiuwen.Workflow", "sdk_version": "0.1.21", "error": "", "memory": {"backend": "openjiuwen.LongTermMemory", "available": true, "ready": false, "persistent": true, "error": ""}}

```



在按第 1 节执行 `python setup_official_runtime.py` 的现场环境中 `active` 为 `openjiuwen.Workflow`、`sdk_version` 为 `0.1.21`、`error` 为空字符串。若未执行安装脚本或 SDK 与当前 Python 版本不兼容，`active` 才为 `offline.Orchestrator`、`sdk_version` 为空字符串；这是保底路径，判定结果同样通过全部验收。



三条字段的含义：`active` 为当前实际运行时，`sdk_version` 为官方 SDK 版本（保底离线路径为空），`error` 为空说明官方编排生效；`memory.backend=openjiuwen.LongTermMemory` 说明官方记忆主路径已生效，`available=true` 表示开箱可用（SDK 已导入、后端已挂载），`ready` 表示插件与 store 是否已在首次 `/api/match` 中惰性注册完成——启动后未调用 `/api/match` 时 `ready=false` 是正常状态，不影响可用性；`persistent=true` 表示使用官方文件型 `ShelveStore`，服务重启后经验不丢。SDK 缺失或安装失败时分别显示 `offline.Orchestrator` / `offline.ExperienceLayer`，判定结果与官方路径一致。



---



## 2. 接入前后结果对齐



| 指标 | 接入前（原 Orchestrator） | 接入后（官方 Workflow） |

|---|---|---|

| 政策判定条数 | 5 | 5 |

| 运行时抽取的数值门槛 | 12 | 12 |

| 执行轨迹步数 | 33 | 45（官方记忆检索/回写另计 2 步 trace） |

| trace 中出现的智能体 | 5 | 5 |

| 判定等级分布 | 4×强匹配 / 1×需确认 | 4×强匹配 / 1×需确认 |



最后一次 API 实测（官方运行时）：



```text

HTTP 200

runtime=openjiuwen.Workflow

elapsed_ms=10

verdicts=5  gates=12  trace=45（官方记忆检索/回写另计 2 步）

agents=MaterialComposer, Orchestrator, PolicyMatcher, PolicyParser, PolicyWatcher

```



`/api/corpus` 返回 `total_lines=153`，证明语料已更新为 9 份 gov.cn 原文（研发加计切到现行 2023 年第 7 号公告）。



---



## 3. 工程实现要点（可查源码）



| 文件 | 内容 |

|---|---|

| `jiuwen_runtime.py` | `_BizComponent` 把同步业务步骤包装成官方异步 `WorkflowComponent`；`build_workflow()` 构造 `Start → Watch → Parse → Match → Compose → End` 图；`run()` 用 `Runner.run_workflow()` 执行并归一化输出 |

| `server.py` | 启动时构建并注册 workflow，`/api/match` 优先走官方运行时；`/api/runtime` 暴露合规的状态信息；SDK 缺失时自动回退本地引擎 |

| `web/index.html` | 执行轨迹 tab 显示真实运行时；每条原文引用带「复制引用」按钮 |

| `accept.py` | 229 条断言，当前 229/229 全过；HTTP 端点断言验证运行时接入后结果未变 |



关键设计：



1. **业务判定逻辑没有改**。四个类仍从 `agents.py` 原样调用，包装器只负责生命周期和 trace；

2. **数字不在代码里**。12 个门槛仍全部运行时从 gov.cn 原文正则抽取，抽不到抛 `LookupError`；

3. **共享 Tracer**。所有组件持有同一个 `Tracer` 实例，每次请求清空 `trace.steps`，避免串轨迹；

4. **不暴露内部信息**。`api/runtime` 只回状态与版本号，不回路径、端口、环境变量。



---



## 4. 自检命令与当前结果



```bash

cd <DEMO目录>

python accept.py        # 229 项断言

python selftest.py      # 命令行演示

python selftest_memory_persist.py write && python selftest_memory_persist.py read   # 跨进程经验持久化

```



当前 `accept.py` 输出末尾：



```text

通过 229 项，失败 0 项

全部通过

```



当前 `selftest.py` 输出末尾：



```text

四次合计：强匹配 7 / 需确认 7 / 不适用 6

✓ 三个取值全部真实出现

```



---



## 5. 复现所需依赖



- Python 3.11 ~ 3.13

- `fastapi`、`uvicorn`、`requests`

- `openjiuwen==0.1.21`（官方 SDK，`pyproject` 约束 `<3.14,>=3.11`）



随包 `setup_official_runtime.py` 会把官方 SDK 装到隔离目录并自动设置 `OPENJIUWEN_SDK_PATH`；这就是第 1 节的默认路径。若安装失败或未执行安装脚本，服务仍能跑，会回退到离线内核，判定结果相同，只是 `/api/runtime` 显示 `offline.Orchestrator`。
>
> **v21.37 更新（2026-12-22，历史记录；v22 已将证据带改为页尾折叠）**：结果页模块化：总览条 → **全宽证据带**（绿点状态 + `openJiuwen Workflow+Runner` + 4 个业务角色链路 `PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer` + runtime/trace/LongTermMemory/独立 Session/耗时）→ 左「五条判定」/右「助手工作台」收拢卡（默认只显示已识别/待补/建议摘要与「展开助手」，点开显示 chips/追问/建议）。轨迹改为独立抽屉 `#trace-drawer`（数据仍来自真实 `/api/match` trace）；`verify_official_ui.mjs` 当时 11/0 已更新验证（针对当时布局）；`#336` 另修复 P1（未指定 IPv4 例外，`ad1df44`）。**v22 修订：证据带从结果区顶部移除，内容并入页尾 `本次如何得出（技术审计）` 折叠；材料统一叫 `申报依据与材料草稿（非官方申报表）`。**
