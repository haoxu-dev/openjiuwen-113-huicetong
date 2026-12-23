# 惠策通 · 政策兑现智能体 — openJiuwen 智能体创新大赛复赛 DEMO（v25 修订版，2026-12-24）

> **v25 修订提交包（2026-12-24，已上传华为云 DEMO 阶段，状态「评分中」；上传次数以平台记录为准）**：提交到华为云的 zip 作品包**不含代码类文件**（不含 `.py/.mjs/.js/.html/.css/.json/.jsonl/.yaml/.yml/.whl/.zip/.patch/.csv/.txt` 等）；源码与可运行原型（含 demo 代码）统一托管在本仓库（GitCode/AtomGit/GitHub 三站同 main）。包内只保留文档、答辩 PPT（`.pptx`）、界面截图（`.png`）与演示视频（`.mp4`）。此前含代码的 v22/v23 提交已按群通知重新提交为 v24（2026-12-23）。
>
> 全部源码、可运行原型、测试、插件与 Skill 源码统一托管于源码仓库（三站内容一致、可匿名访问；AtomGit 已获主办方群主确认可替代 GitHub，GitHub 为群公告原要求，两者均可用于源码托管）：
> - GitCode（主）：https://gitcode.com/TurboBrz/openjiuwen-113-huicetong
> - AtomGit 镜像：https://atomgit.com/TurboBrz/openjiuwen-113-huicetong
> - GitHub 镜像：https://github.com/haoxu-dev/openjiuwen-113-huicetong
>
> **当前生态状态（2026-12-24 复核）**：AgenticHub 公开资产 **23 条，全部 APPROVED + public**（10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家（agent-template）/ 1 专家团（agent-group））；5 个 Plugin 公开最新版本 **1.0.0 APPROVED**，**1.0.1 为 version 级 PENDING**（2026-12-23 提交，等待审核，不写已过审）；安装量合计 44、最高 9。社区 PR **6 个**（GitHub 与 GitCode 为同一 PR 双站镜像）：**1 个已合并**（jiuwenswarm #15048/!12151 文档 PR，2026-12-11 合并；唯一合并 PR）+ **5 个修复 PR open 未合并**（skillhub #364/!381、#365/!382、#378/!387、#383/!390、agent-security #336/!247）；#336/!247 当前 label 含 `ci-failed`（待复审；本地 57 项回归）。issue：GitHub jiuwenswarm #14498 open，label `sig/jiuwenswarm`、`priority/major`、`status/ACCEPTED`（均为 collaboration-bot 机器人添加，非维护者人工采纳）；GitCode jiuwenswarm #7828 open，仅 `sig/jiuwenswarm` 标签。平台：v25 修订版（2026-12-24，已上传华为云 DEMO 阶段，状态「评分中」；上传次数以平台记录为准）；v24（2026-12-23 18:24，4/10，状态「评分中」）为历史提交。
>
> 三站内容一致、可匿名访问；AtomGit 已获主办方群主确认可替代 GitHub，GitHub 为群公告原要求，两者均可用于源码托管。完整运行方式、依赖清单、测试命令与全部代码以源码仓库 README 为准。
> 此前 v22/v23 含代码的提交包已按群通知重新提交为 v24 无代码合规包（本 v25 修订版沿用无代码格式）。

## 评审 90 秒快速路径（v25 文档包）

1. 本包直接可看：答辩 PPT `presentation/defense.pptx`、演示视频 `demo/video/*.mp4`、5 张界面截图 `补充材料/界面截图/`、作品简介与 `docs/` 文档。
2. 想运行可运行 DEMO：请访问上方 GitCode/AtomGit/GitHub 源码仓库，按仓库 `README.md` 的「一分钟跑起来」：`cd demo` → `python -m pip install -r requirements.txt` → `python start.py` → 打开 <http://127.0.0.1:8848/>（源码、依赖、语料与测试都在仓库，不在本包）。
3. 核心口径不变：一句话输入企业情况，输出 5 条政策三值判定（强匹配 / 需确认 / 不适用）+ 原文锚点 + 依据与材料草稿（非官方申报表）。

## 评审 90 秒快速路径（v22，历史记录；当前见上方 v25 路径）

1. 本机启动：`cd demo` → `python -m pip install -r requirements.txt` → `python start.py` → 打开 <http://127.0.0.1:8848/>。
2. 首屏点「开始核对」→ 看 `强匹配 4 条 / 需确认 1 条 / 不适用 0 条`；点任意「原文锚点」核对 gov.cn 原文与金额口径。
3. 点「查看申报依据与材料草稿」看材料清单（非官方申报表）；点「下载核对报告」保存本地 HTML（含 5 条判定/锚点/材料/边界，`Ctrl/Cmd+P` 可存 PDF）。
4. 点「技术记录与说明」或结果底部「本次如何得出（技术审计）」→ 看真实 `openJiuwen Workflow+Runner` trace、4 个业务组件、Session、LongTermMemory；返回首屏点「填入样例 C：杭州味远餐饮」再核对 → `00/00/05`，不适用组自动展开。

## 项目文档（FAQ Q18 对 README 的要求逐项对应）

> 注：下表列出的源码/依赖/测试路径均在源码仓库（GitCode/AtomGit/GitHub）；本 v24 文档包内只包含 `docs/`、`补充材料/`、`presentation/` 与视频/截图。

| 要求 | 位置 |
|---|---|
| 作品名称 | 惠策通 · 政策兑现智能体 |
| 项目介绍 | 本文件「包内目录」；`作品简介与创意说明.md` |
| 技术架构 | `docs/architecture.md`；架构图 `补充材料/01_系统架构图.png`；`docs/scoring_evidence_map.md`（评分点→证据） |
| 应用场景 | `作品简介与创意说明.md` 第三节；`补充材料/03_需求与场景分析.md` |
| 依赖清单 | `demo/requirements.txt`；第三方依赖的来源/版本/协议/用途见 `补充材料/06_数据来源与合规说明.md` 1.3 节 |
| 部署步骤 | `docs/deployment.md`；本文件「一分钟跑起来」 |
| 快速上手教程 | `cd demo` → `python -m pip install -r requirements.txt` → `python start.py` → 浏览器打开 <http://127.0.0.1:8848/> |

## 定位与边界（v22）

- **给谁用**：主要 `10–200 人、没有专职政策专员的中小微企业负责人 / 行政或财务兼职人员`；次要：园区招商与企业服务站、代账公司、行业协会。输入一句企业情况，先看 5 条政策哪些按原文条件强匹配、还差什么、依据哪句。
- **首屏（v22 定稿）**：主名 `惠策通 · 政策兑现智能体`；副标 `小微企业政策核对助手（当前版本）`；一句话 `一句话说清企业情况，先看 5 条政策哪些按原文条件强匹配、还差什么、依据哪句。`；输入框 + 两个样例按钮 `填入样例 A：常州阿尔法（86人）`、`填入样例 C：杭州味远餐饮` + `开始核对`；边界常显：`只基于 9 份 gov.cn 原文 / 5 条政策；库外直接拒答；三值为原文条件初步核对，不代表资格认定、审批结果、必然能领或资金到账；不代申报、不碰资金账户、不汇总金额、不构成法律/税务意见。` 首屏不再展示 runtime/4 角色徽标/证据带。
- **结果页（v22 定稿）**：`本次核对结论` → `强匹配（4 条）`（组内固定顺序，标注「顺序仅表示核对状态，不是推荐或优先级；4 条为样例 A 口径」）→ `需确认（补齐后重算）`（显示缺失字段）→ `不适用（展开看原因）`（折叠，切杭州味远餐饮 0/0/5 可查看）→ `办理前边界`常显 → `本次如何得出（技术审计）`折叠（4 个业务组件对应：建档 / 巡库（本地目录）/ 匹配 / 备料 = 可运行；本地模块：本地提醒文本 / 三层记忆；未实现（路线图）：真实政务源抓取 / IM 与账号推送 / 定时任务 / 真实复盘。 + openJiuwen 编排证据 + 9 份/153 映射/229 断言/80 例自建回归等）。
- **输出**：5 条政策逐条三值判定（强匹配 / 需确认 / 不适用）+ 原文锚点 + 需确认项缺失字段 + `申报依据与材料草稿（非官方申报表）`；金额带口径、不可相加，不汇总、不承诺到账。可下载核对报告（本地 HTML，含 5 条判定/原文锚点/金额口径/材料草稿/边界，可打印 PDF）。
- **强匹配定义**：`"强匹配"指填报信息与原文全部硬性条件初步相符，不代表资格认定、审批结果、必然能领或资金到账。`
- **不覆盖**：仅 9 份 gov.cn 原文 / 5 条政策；库外政策问题明确拒答并说明边界，不编造、不套 5 条政策判定。
- **边界文档**：`docs/scope_and_limits.md`（给谁用 / 输入输出 / 5 条政策 / 不覆盖 / 失败边界 / 不代申报不构成法律意见）；`docs/user_trial_kit.md`（真人试用工具包，试用尚未进行，禁止编造反馈；80 例/229 断言全部为团队自建）。

## 引导式助手层与运行证据（v21.34 新增；v22 起证据后置到结果页折叠）

- **流程**：产品从「单输入框 → 结果墙」升级为引导式助手层，状态机 IDLE → PARSED → ASKING → READY/RESULT。一句企业情况进来，助手先**识别**已明确字段（chips，可直接点开修改、即时重算），再对缺失/不确定关键字段**追问**（最多 3 题选择题，含「不确定 / 先看结果」跳过项），最后给**固定三槽位建议**（先补哪项 / 风险与边界 / 下一步）。
- **即时重算**：作答或 chip 修改当场重算判定（如「已认定」→ 04/01/00 → 05/00/00，反馈「第 5 条已更新」；chip 改一般纳税人 → 默认画像 03/01/01、已认定后 04/00/01）；「不确定」置回缺失、判定保持「需确认」，不强判。
- **默认离线**：`POST /api/assistant/guide` 在 SDK 可用时也由官方 `AssistantAdvisorComponent(WorkflowComponent)` 经 `Workflow + Runner` 执行；默认 `mode=offline` 不发起模型请求，模型端点不可达时组件内降级且不改变判定；可选润色（模型辅助）为显式可选（`mode=model`），只做画像抽取 / 追问 / 建议润色，严格白名单 + 原话 grounding + 单位校验 + 否定语义 + 跨字段覆盖保护 + 建议禁止数字与判定词 + 超时降级（`HUICE_GUIDE_TIMEOUT` 默认 8s）+ SSRF 复用 `validate_llm_base` + 隐私脱敏（手机号/统一社会信用代码发往端点前隐去）+ 不落盘不回显。
- **判定不变**：三值判定、金额、税率、政策编号只来自 `core.py` 确定性内核（`/api/match`），助手层绝不输出 verdict/金额；模型模式真实 5.4s 实测（2026-12-22 本地，判定仍 04/01/00），脱敏记录 `docs/assistant_model_live_20261222.json`（无 URL/key）。
- **运行证据后置（v22 定稿）**：首屏**不再展示** runtime/4 角色徽标/证据带；技术证据（openJiuwen Workflow+Runner、4 业务组件、Session、LongTermMemory）后置到结果页底部 `本次如何得出（技术审计）` 折叠（4 个业务组件对应：建档 / 巡库（本地目录）/ 匹配 / 备料 = 可运行；本地模块：本地提醒文本 / 三层记忆；未实现（路线图）：真实政务源抓取 / IM 与账号推送 / 定时任务 / 真实复盘。 + openJiuwen 编排证据 + 9 份/153 映射/229 断言/80 例自建回归等；展开可见 `Start → PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer → End` 时间线）。这是开源框架（`openJiuwen Workflow+Runner`）的本地运行证据，用于技术审计，**不是政府官方认证或官方背书**。数据全部来自 `/api/match` 真实返回（`runtime/trace/memory.official` + `/api/runtime.sdk_version`），离线回退如实显示。「可选润色（模型辅助，默认关闭）」折叠进高级设置。
- **证据**：`docs/scoring_evidence_map.md`（评分点→证据索引）、`docs/assistant_guide_evidence.md`（流程 / 严格校验 / 实测 / 测试 / 边界）；回归 `demo/selftest_guide.py` 68/0、`demo/selftest_ui.py` 60/0（界面回归）、`demo/selftest_workflow_evidence.py` 16/0（官方 Workflow / 记忆 A/B / AssistantAdvisor）、`demo/evaluation/verify_guide_ui.mjs` 44/0（v22 基线 42 + v23 2 条隐私断言）、`demo/evaluation/verify_official_ui.mjs` 16/0、`demo/evaluation/verify_report_ui.mjs` 20/0（下载核对报告 UI 实测；Playwright+Edge，需外部 Playwright + Edge 才运行，BASE/SHOTS/模型端点 env 可配、默认值不含凭证；均为团队自建测试，非第三方/真实用户评测）。

- **生态贡献（2026-12-23；历史记录；当前 2026-12-24 状态见顶部「当前生态状态」段：23 条全部 APPROVED public，5 个 Plugin 公开 1.0.0、1.0.1 PENDING）**：`docs/ecosystem_impact_onepager.md` 已更新为最新口径：社区 6 个 PR（1 个已合并 + 5 个修复待审）、1 组 ACCEPTED issue、AgenticHub 个人中心 23 条记录（14 件已公开 APPROVED：10 Skill + 4 SwarmSkill；9 条审核中：2 MCP / 1 专家 / 1 专家团 / 5 个 Plugin）。5 个审核中 Plugin 为 2 个政策插件（`huicetong-policy-toolkit`、`huicetong-policy-evidence-rail`）与 3 个通用插件（`yagni-scope-gate`、`perf-ab-evidence`、`fresh-eyes-assumption-audit`，2026-12-23 上传，当时均审核中、不写成已上架；历史口径，截至 2026-12-24 已 APPROVED public，1.0.1 PENDING）。

## v21.36 满分作战补强（2026-12-22，历史记录；v22 已将证据后置）

- **UI 叙事（v21.36 当时）**：首屏官方徽标常驻；结果区运行证据条前置到判定列表上方，可展开真实 Workflow 轨迹时间线；「可选润色（模型辅助，默认关闭）」折叠进高级设置，开启后显示灰区声明「仅润色识别/追问/建议文案，不改变三值判定、金额与原文锚点」。**v22 起徽标与证据条不再前置，全部后置到「本次如何得出（技术审计）」折叠。**
- **引导助手也进官方 Workflow**：`/api/assistant/guide` 新增 `AssistantAdvisorComponent(WorkflowComponent)`，由官方 `Workflow + Runner` 调度（每请求独立 session），默认离线不调模型；响应 `runtime="openjiuwen.Workflow"` 与只含角色/模式的 `workflow_trace`（不含端点/凭证）；SDK 缺失时兼容回退。主流程 `/api/match` 判定逻辑不变。
- **可复现证据（v21.36 当时记录）**：`docs/scoring_evidence_map.md`（5.1–5.4 评分点 → 文件/接口/测试/实测索引）；`demo/selftest_workflow_evidence.py` 16/0（runtime、4 角色 trace、04/01/00、LongTermMemory 首次写入/同画像命中/异画像隔离、AssistantAdvisor 离线与降级、非法端点 400）；`demo/evaluation/verify_official_ui.mjs` 当时 11/0（v21.36 当时断言：首屏徽标、证据条在判定上方、展开轨迹、模型开关折叠、灰区声明、响应式、0 报错；历史记录；v22 已按新布局重对齐为 16/0）。
- **媒体（v21.36 当时记录，历史记录）**：当时 5 张截图与 62s DEMO 按 v21.36 界面重拍/重录、PPT 更新至 v21.36；**该批媒体已于 2026-12-22 被 v22 重拍/重录版本覆盖，当前包内为 v22 媒体（见下方「v22 媒体」一节与交付物清单）**。

## v21.37 模块化结果页（2026-12-22，历史记录；平台已上传的即此版）

- **结果页按模块重排**：顶部「本次核对完成 · 五条判定」总览条（计数 04/01/00 + 生成材料草稿 / 技术记录）→ 全宽证据带（绿点状态 + `openJiuwen Workflow+Runner` + 4 个业务角色链路 + runtime/trace/LongTermMemory/独立 Session/耗时，全部来自真实 `/api/match` 与 `/api/runtime`）→ 左侧「五条判定」主列 + 右侧「助手工作台」收拢卡（默认只显示 `已识别 N 项 · 待补 M 项 · 建议 K 条` 与「展开助手」按钮；点开才展示 chips/追问/三槽位建议）。**v22 修订：证据带从结果区顶部移除，内容并入页尾 `本次如何得出（技术审计）` 折叠；材料命名统一为「申报依据与材料草稿（非官方申报表）」。**
- **轨迹独立抽屉**：证据带「查看运行轨迹 →」在右侧抽屉展示 `Start → PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer → End` 与真实 trace 分组，不再内联挤压判定列表。
- **移动端单列**：总览 → 证据带 → 判定 → 助手；1440/390 无横向溢出，0 控制台报错；「可选润色（模型辅助，默认关闭）」继续折叠在高级设置。（v21.37 布局记录；v22 已将证据带并入页尾折叠。）
- **证据/测试（v21.37 当时记录）**：`verify_official_ui.mjs` 当时 11/0（v21.37 当时断言：模块化布局助手默认收拢、证据带角色链、轨迹抽屉；针对当时布局，v22 证据已并入页尾折叠、UI 测试已重对齐为 16/0）；`verify_guide_ui.mjs` 当时 35/0（先展开助手；v22 已重对齐为 42/0）；`selftest_workflow_evidence.py` 16/0、`selftest_guide` 68/0、`selftest_ui` 当时 31/0（v22 为 52/0，下载核对报告增量后 60/0）、`accept` 229/0、`run_eval` 80/80、`PARSE_UI_PARITY_OK`。均为团队自建测试。
- **媒体/PPT（v21.37 当时记录，历史记录）**：当时 5 张截图与 62s DEMO 按 v21.37 界面重拍/重录、PPT slide1/8/10 更新；**该批媒体已于 2026-12-22 被 v22 重拍/重录版本覆盖，当前包内为 v22 媒体（见下方「v22 媒体」一节与交付物清单）**。

## v22 媒体（2026-12-22 重拍/重录，已覆盖包内文件）

- **5 张截图**（`补充材料/界面截图/`，1920×1080，按 v22 UI 重拍）：图1 首屏（主名「惠策通 · 政策兑现智能体」/副标/默认样例 A 常州阿尔法精密机械有限公司（演示样例）/样例按钮/边界行）、图2 结果总览（本次核对结论 04/01/00 + 强匹配 4 条 + 需确认）、图3 申报依据与材料草稿（非官方申报表）、图4 技术审计展开（`#audit-details`）+ `openJiuwen Workflow 运行轨迹（技术审计）` 轨迹抽屉、图5 样例 C 杭州味远餐饮管理有限公司 00/00/05 不适用组自动展开。
- **62s DEMO 视频**（`demo/video/惠策通_DEMO_运行录像_1080p字幕版.mp4` 及硬字幕版/`demo/demo_video.mp4`）：v22 流程重录——首屏默认样例 A → 开始核对 04/01/00 → 第一条强匹配详情 → 展开「本次如何得出（技术审计）」→ 申报依据与材料草稿（非官方申报表）overlay → 样例 C 00/00/05 不适用组展开 → 一条不适用详情 → 回首页收尾。视频流程不含助手交互/模型模式/技术记录按钮。

> 说明：演示视频、PPT 录制/制作于 v22 早期（2026-12-22，结果页“下载核对报告”按钮加入之前）；当前结果页新增“下载核对报告”按钮，见 `补充材料/界面截图/图2_解析出的门槛.png`，其余流程与视频一致。

## 模型模式（v21.33 新增）

- **默认离线确定性内核**：规则 + 原文可审计，不调用大模型；判定 / 金额 / 锚点全部来自 `core.py` 确定性内核。
- **模型增强（可选）**：UI 技术抽屉「模型增强（可选）」填 OpenAI 兼容 Base URL + 模型名（API Key 可选，仅当前页面内存、不落盘、不上传）后，「用模型自主决策重跑」按钮启用，按请求体携带端点现场跑 `mode=model`；也可设服务端环境变量 `HUICE_LLM_BASE_URL` / `HUICE_LLM_MODEL`。模型只做 PLAN / 调度 / REVIEW，判定 / 金额 / 锚点仍来自确定性内核。
- **SSRF 防护**：请求体端点仅 http/https 公网域名（getaddrinfo 全部 IP 须为公网）或本机回环（默认拒绝，需服务端 `HUICE_ALLOW_LOCAL_LLM=1` 才放行本地模型）；不跟随 3xx；非法返回 400 `INVALID_LLM_BASE_URL`；包内无端点 / 凭证。
- **3 次真跑证据**：真实 OpenAI 兼容端点（glm-5.4）现场跑通 `MODEL_MODE_OK` 3 次——2026-12-21 23:44:52 12.0s、2026-12-22 00:01:16 9.9s、00:01:24 8.7s；均 16 步 / 8 工具 / 5 条判定与确定性内核一致。脱敏证据 `demo/live_proof/model_live_20261221.json`（sha256 `ecf7bb1163e10bc58718af3b99301a1c77e36eddb9ca725b1e1957d37d0717cb`）、`docs/model_mode_evidence.md`。
- **故障注入**：`python demo/model_resilience_check.py` → `RESILIENCE_OK`（timeout / http_500 / redirect 3 例自动回退 `offline.Orchestrator`，garbage 不崩溃不采信脏数字，判定均与基线一致），记录 `docs/model_resilience_check.txt`。
- **现场实录视频**：`demo/video/惠策通_模型驱动现场实录_1080p.mp4`（约 35s，配置端点→模型 PLAN→工具→REVIEW，判定仍来自确定性内核）。**辅助素材**：无音轨、无字幕轨/硬字幕；主 DEMO 为带字幕的 62s 段（惠策通_DEMO_运行录像_1080p字幕版.mp4 及硬字幕版）与 147s 段（惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4 及硬字幕版）（详见 `提交说明.md` 视频合规说明）。

## 回归自测（v21.33 自建，非独立第三方评测）

- **性质**：项目团队自建回归测试集（同一团队编写用例与标签），**不是独立第三方评测，也不是真实用户验证**；模型驱动模式未纳入本表（仅 3 次真跑证据）；真人用户试用尚未进行。
- **引导式助手层回归（v21.34 当时，v21.36 当时增至 35 + 11 项 + 16 工作流证据；以下为历史记录，v22 已重对齐为 42 + 16 + 20 项 Playwright + 60 项界面回归）**：`demo/selftest_guide.py` 68/0（识别 / 追问优先级 / 跳过 / 行业排除 / 建议三槽位 / 模型校验白名单 / grounding / 否定 / 覆盖保护 / 超时降级 / 脱敏）；`demo/evaluation/verify_guide_ui.mjs` 当时 35/0（Playwright+Edge 端到端：默认示例 / 已认定 / chip 重算 / 味远 / 缺字段 / 跳过 / 模型模式判定不变 / 坏端点降级 / 响应式 / 0 控制台错误 / 运行证据行；v22 已重对齐为 42/0）；`demo/evaluation/verify_official_ui.mjs` 当时 11/0（v21.36 当时断言：徽标、证据条位置、轨迹时间线、模型开关折叠、灰区声明、响应式；针对当时布局，v22 已重对齐为 16/0）；`demo/selftest_workflow_evidence.py` 16/0。以上全部为**团队自建**测试。
- **结果**：80 例冻结回归集 `demo/evaluation/cases_v1.jsonl`（sha256 `8a85aae35f7c0e1f0143016f6193532c5c14e9d7174766770f2e7dc3ba9b7a5542`）80/80 整例通过；5 政策 250/250 判定格；文本抽取 `chat.parse_profile` 92/92；前端 `parseBrief` 静态核对 92/92（`docs/eval_parser_parity_v1.txt`）；超范围拒答 15/15；锚点可定位 137/137；0 失败。
- **命令**：`python demo/evaluation/run_eval.py --out-md docs/evaluation_report_v1.md --out-json docs/evaluation_report_v1.json --failures-csv docs/eval_failures_v1.csv`（只评离线规则路径）；`node demo/evaluation/check_ui_parser.mjs`（可选 Node，前端 parseBrief 静态核对）。
- **报告**：`docs/evaluation_report_v1.md` / `.json`、`docs/eval_failures_v1.csv`（仅表头）。

## 覆盖口径（v21.33 更正）

- `docs/coverage_matrix.csv` 153 行，`coverage_level` 列区分：**14 条 judgeable（可机判依据）+ 139 条 context_only（上下文映射，仅检索 / 背景，不参与机判）**。
- `docs/coverage_map.md` 标题「153 条原文映射表（14 条可机判依据 + 139 条上下文映射）」——**不表述为「覆盖 153 条」**。

## 一分钟跑起来

当前界面/材料基线 **v22**（2026-12-22 一致性修订：首屏只放主名/副标题/输入/样例/边界，技术证据后置到结果页底部「本次如何得出（技术审计）」折叠；材料统一叫「申报依据与材料草稿（非官方申报表）」）；当前最新提交为 v25 修订版（2026-12-24，已上传华为云 DEMO 阶段，状态「评分中」；上传次数以平台记录为准）；v24（2026-12-23 18:24，4/10）与更早 v21.37（1/10，2026-12-22 18:34）均为历史提交。界面为单文件 `demo/web/index.html`。

```bash

cd demo

python -m pip install -r requirements.txt

python start.py    # 一键：从源码仓库 wheel（vendor/，源码仓库内）离线装官方 openJiuwen 运行时 + 启动服务（本节命令在源码仓库执行）

```

> `start.py` 会自动先跑 `setup_official_runtime.py`（本地 wheel、不联网、幂等）再启动服务。也可以分步执行 `python setup_official_runtime.py` + `python server.py`，效果相同。

> `setup_official_runtime.py` 用 zipfile 直接把源码仓库的 wheel（`vendor/`，随仓库提供）解到 `.sdk/`，不调用 pip、不写系统临时目录；只有 wheel 缺失或损坏才回退离线内核，判定结果逐项一致。

浏览器打开 <http://127.0.0.1:8848/>：当前界面为单文件 `demo/web/index.html`，视觉基底来自 MotionSites AI Runtime 免费原版风格。全屏 10s 沙丘+二进制数字背景视频以 base64 内嵌 720p，页面使用 `<video autoplay muted loop playsinline>`，整个页面共用 fixed 背景视频；首屏 100svh。顶部居中是圆形 logo + 白色胶囊导航（政策核对 / 原文库 / 判定演示 / 技术说明）+ 右侧深色胶囊「本地运行」。信任胶囊显示 `9 份 gov.cn 原文 · 153 条原文映射`，并在运行时读取 `openjiuwen.Workflow · SDK 0.1.21`（来自 GET /api/runtime）。

大品牌标题「惠策通」为 C v9 硬矩阵 LED 品牌：纯 Canvas 采样点阵字、无任何实心 DOM 文字层、无暖沙外环、无逐点闪烁、无动态 0/1 数字层。桌面字号 clamp(W*0.078,108,120)≈112px / 手机 clamp(W*0.165,60,66)≈64px（900 字重），桌面点距 step 4.6px / 点半径 1.78px、手机 step 3.6px / 点半径 1.35px（直径/点距≈0.77）；白点 rgb(255,248,236) alpha .96，边缘点（8 邻域缺点的点）alpha .84；每点先绘深色底影 rgba(22,15,36,.30)（y+1.2px、半径 +0.08，先影后点两遍绘制，底影不参与扫光）再绘点；整字行扫光 rowMod=.965+.035*sin(now*.0028 − y*.016)（桌面相位系数，手机上调为 *.045），周期约 2.2s、±3.5% 缓慢扫过；鼠标推开半径 80px、最大位移 6px，入场 0.55s 按字形 bbox 错峰点亮。强制动效保留（reduceMotion=false、CSS media 中和为 min-width:999999px）。首屏没有任何动态 0/1 数字层。下方 slogan 为清晰正文「让每条政策 · 有据可查」（桌面 clamp(20px,1.55vw,24px) / 手机 clamp(15px,4.2vw,17px)，暖米白 + 黑阴影）。副说明为「规则引擎 + openjiuwen.Workflow 编排，对照 153 条 gov.cn 公开原文给出 5 条判定；本地运行，不上传。」深色玻璃输入面板中预填示例企业 `#brief`（唯一 textarea），v22 样例按钮为 `填入样例 A：常州阿尔法（86人）`、`填入样例 C：杭州味远餐饮` + 白胶囊`开始核对`与解析摘要（样例 A 对应常州阿尔法精密机械有限公司（演示样例））。首屏底部是一条细长玻璃数据条（小字）：`09 份 gov.cn 原文 | 153 条政策条款 | 05 条判定输出 | 0 条数据上传`，进入视口时数字从 0 滚到目标，一次，约 600–800ms。首屏不再展示 runtime/4 角色徽标/证据带。

点 `开始核对` 后页面平滑滚到结果区，与首屏同一世界观，不再跳纯黑后台页。结果区继续使用同一固定视频背景 + 紫粉/沙色径向暖光 + 透明暗层；内容放在玻璃卷宗面板 `.result-shell` 与右侧抽屉统一材质：`rgba(10,10,12,.62)`、1px `rgba(255,255,255,.10)` 边框、圆角 26px、`backdrop-filter:blur(20px) saturate(1.08)`、`box-shadow:0 24px 80px rgba(0,0,0,.42),inset 0 1px 0 rgba(255,255,255,.06)`；结果区宽 min(1160px,100%)。结果区标题「五条判定，逐条回到原文。」（桌面 40px / 手机 25px）；右侧 3 个玻璃小胶囊计数 `04 强匹配 / 01 需确认 / 00 不适用`，保留 `#count-strong`、`#count-check`、`#count-na`。5 条判定为圆角玻璃卡片 `.verdict-row`（强匹配沙色点 / 需确认玫瑰圈 / 不适用灰点）；`生成申报依据与材料草稿` 白胶囊、`技术记录` 玻璃描边胶囊。右侧抽屉（详情/原文库/技术记录）桌面宽 `min(760px,56vw)`（1440 下 760px）、header 66px 轻玻璃 + 6px 沙色圆点、body padding 26/30/34、详情标题 clamp(24px,2vw,28px)、正文 15px、证据卡圆角 18px，300ms 同族转场；手机为 92dvh 底部卷宗（顶部 26px 圆角 + 36×4px 沙色拖拽条）。「申报依据与材料草稿（非官方申报表）」为居中玻璃面板（min(1080px,100%)、圆角 26px、rgba(8,8,10,.72)、blur(18px)）。

交互口径保持：样例 A（常州阿尔法（86人））→ 04/01/00；第 5 条「专精特新中小企业认定」补「已认定」→ 05/00/00；样例 C（杭州味远餐饮）→ 00/00/05；「填入样例 A」→ 04/01/00。技术记录抽屉提供 `重新跑一次核对过程`（POST /api/agentic/run?mode=rule，31 行 trace）、`用模型自主决策重跑`（`#run-agentic-model`，读取 `/api/agentic/capability`，默认未配置模型端点时按钮禁用、角标显示「模型端点未配置 · 可用规则重跑」；技术抽屉「模型增强（可选）」填入 OpenAI 兼容 Base URL + 模型名（API Key 可选，仅内存不落盘）后按钮启用，或设服务端环境变量 HUICE_LLM_BASE_URL / HUICE_LLM_MODEL）、`查看模型协作实录`（GET /static/agentic_proof.json，16 行，明确标注「历史真实运行 · 非本次现场实时模型调用」）、`批量对比`（POST /api/batch，2 家+汇总）、`通知模板`（GET /api/channels，企微/钉钉/飞书，仅生成不发送）；原文抽屉 GET /api/corpus/full，9 份 153 条。reduced-motion：页面强制保持动效，CSS media 中和为 `and (min-width:999999px)`，JS `reduceMotion=false`，不因系统减少动态而静态化；桌面/手机首屏与结果区均一屏布局不溢出。

评测页：<http://127.0.0.1:8848/static/zero.html>

自检：

```bash

python accept.py                 # 229 项全过
python demo/evaluation/run_eval.py --out-md docs/evaluation_report_v1.md --out-json docs/evaluation_report_v1.json --failures-csv docs/eval_failures_v1.csv   # 80 例自建回归（非独立评测）
python demo/model_resilience_check.py            # 模型模式故障注入 RESILIENCE_OK
node demo/evaluation/check_ui_parser.mjs         # 前端 parseBrief 静态核对（可选 Node）

python selftest_ui.py            # 界面回归 60 项（单文件首屏/固定视频背景/硬矩阵 LED 点阵品牌/输入面板/结果区玻璃卷宗/计数/统一抽屉/技术记录/下载核对报告/响应式/单位/文案/解析）

python selftest_guide.py         # 引导式助手层回归 68 项（识别/追问/跳过/建议三槽位/模型校验/超时降级/脱敏）

GUIDE_BASE=http://127.0.0.1:8855 node demo/evaluation/verify_guide_ui.mjs  # 引导层 44 项 Playwright+Edge 端到端（需外部 Playwright + Edge；env 可配、不含凭证）

python selftest.py               # 四企业形态判定分布：7/7/6

python selftest_watchlist.py     # 巡检/去重/批量/IM 模板/向量记忆自检：25/0

python selftest_memory_layers.py # 记忆层自检：7/12/1

python selftest_official_memory.py  # OFFICIAL_MEMORY_OK

python healthcheck_zero.py       # 评测页端到端自检 PASS（需 server.py 已启动）

python verify_ecosystem_evidence.py  # 生态贡献外部证据现场复核（只读 GET）

```

## 源码仓库 v23 改动（已推送；不进入 v24 文档包）

> 以下为已推送到源码仓库（GitCode/AtomGit）的 v23 源码改动说明（commit `1e61d2c` 及后续文档提交）；源码文件、测试与依赖不包含在本 v24 文档包内，详见仓库。

- **B · 报告独立复核 CLI**：新增 `demo/verify_report.py`（纯标准库、离线、不执行 JS、不联网、不改报告文件）。评委下载「惠策通核对报告-*.html」后可本地复核报告里的判定/证据是否真实，防止伪造引用：
  ```bash
  python demo/verify_report.py <报告.html>          # 人话摘要 + 通过/失败
  python demo/verify_report.py <报告.html> --json   # 结构化结果（ok/report/counts/citations/failures）
  python demo/verify_report.py <报告.html> --corpus <corpus.json>  # 可选，默认脚本同目录 corpus.json
  ```
  校验摘要计数与 5 张判定卡一致、每张卡 ≥1 条证据、锚点 `<doc_id>#L<n>`（**0 基内部锚点**，与 `demo/README.md` 口径一致；`/api/corpus/line` 入参为 1 基，查同一行需 +1）与行号/引句/URL 与 `corpus.json` 精确一致、全报告链接仅 gov.cn 或其子域；材料草稿引用与同区 ev-url 配对后同样校验锚点/引句/URL（不存在不报错，兼容 v22 报告）。退出码 0 全过 / 1 证据或结构失败 / 2 用法错误。配套自测 `demo/evaluation/selftest_verify_report.py`（含篡改 quote/行号/锚点/URL/域名绕过/摘要计数/缺证据/材料引用等反例）。
- **C · 模型辅助上下文最小化**：`demo/assistant.py` 新增 `LLM_PROFILE_FIELDS` 白名单（`PROFILE_FIELDS` 去掉 `name`）与 `_profile_for_model()`；`model_guide` 发往模型的画像 JSON 只含白名单内非空字段（不含 `name`/未知字段），发送前对已识别企业名（长度≥2 且非“公司/科技”等通用泛词，完整精确替换 `[企业名称已隐去]`）与手机号/统一社会信用代码脱敏；本地 `profile.name` 完整保留，判定与 `/api/match` 不变。**边界**：未在画像中识别到的自由文本企业名/人名/地址仍按原话发送；UI 只写「已识别企业名」。页面 `setGuideMode()` 两条模型提示补充隐私口径「仅发送核对所需字段；手机号、信用代码、已识别企业名发送前脱敏；不发送判定与金额」。配套自测 `demo/evaluation/selftest_model_privacy.py`（本地 mock 端点捕获请求体，20 项断言）。
- **A · 首屏能力来源 + C · 一页办事清单（UI 打磨，纯前端静态展示）**：首屏右上角 `.hero-top` 内来源标 `#built-with`（`role="note"` 胶囊，暗底 `rgba(24,24,26,.82)` + 暖沙边框 + blur(10px)）：`由 openJiuwen 开源智能体框架打造 · 本地运行`，其中 `openJiuwen` 链接到 `https://www.openjiuwen.com/`，装饰圆点 `aria-hidden`（v23 起从 `hero-positioning` 副标下移至右上角，同时删除原重复的「查看技术说明」顶部 pill——导航内「技术说明」保留，仍开技术抽屉；不写「官方认证/官方背书/官方指定」，不堆 Workflow+Runner 等术语，390 移动端不溢出）。结果页 `result-overview` 与 `result-grid` 之间新增 `#onepager` 「一页办事清单」暖调暗玻璃卡（与主壳同一暗色玻璃体系，略暖略浅一档；v23 已删除横线纹理 `repeating-linear-gradient`，仅保留渐变/暖沙边/圆角/轻阴影；虚线提示印章「先核对 / 再办事」，`aria-label` 标明非官方印章；标题旁常显 `非官方表格 · 供核对使用`）：`#op-company` 企业名、`#op-summary` 动态人话摘要、`#op-strong` 强匹配政策 chip（空态「暂无强匹配政策」）、`#op-next` 需确认缺失字段汇总（复用现有 `fieldLabel()` 映射、去重；`check > 0` 时加 `has-gap` class 强化「先补：…」提醒层级）、`#op-footnote` 以「非官方表格，仅供核对使用」开头的固定边界、`#download-onepager` 文案「导出完整核对报告（HTML）」并调用现有 `downloadReviewReport()`（与 `#download-report` 同一函数，报告内容/文件名/ID 不变）。清单数据全部从 `renderMatch(data,profile)` 现有 verdicts/profile 计算，**不新增后端接口、不改 `/api/match` 数据结构、不改下载报告 HTML 结构**；verdicts 为空时清单显示企业名/暂无/先核对空态。既有主名/副标/一句话/输入区/样例按钮/边界声明/技术审计折叠与判定内核（5 条政策/三值/边界）均未动，「结论→清单→判定+小助手」顺序不变。右侧小助手卡 `.guide-card` 改为玫瑰灰暗玻璃体系（顶部玫瑰光条、暖沙圆点标题、`核对小助手` 小标），标题仍为 `补信息 / 追问`。配套新测试 `demo/evaluation/verify_ui_polish.mjs`（Playwright+Edge，18 项断言：#built-with 位于 .hero-top/可见/字号≥11/文案与来源链接合规/无「官方」/无旧 .local-pill 且 nav 仍含「技术说明」、onepager 暗玻璃计算样式与非官方标签/印章/无横线纹理、guide-card 玫瑰灰玻璃与小助手标签、样例 A 4 chip/缺字段提示、真实 download 可重复、跨 verdict 缺失字段去重、样例 C 空态、1440/390 无横向溢出且 #built-with 完整可见、0 报错、既有 `#download-report` 行为不变）；`verify_guide_ui.mjs`/`verify_official_ui.mjs` 首屏断言同步改为查 `#built-with`（含 openJiuwen 外链与「本地运行」、断言无 `.local-pill`）：
  ```bash
  POLISH_BASE=http://127.0.0.1:8861 node demo/evaluation/verify_ui_polish.mjs
  ```

## 包内目录（v25 仅文档/媒体）

| 目录/文件 | 内容 |
|---|---|
| `README.md` / `提交说明.md` / `作品简介与创意说明.md` | 参赛说明、提交说明与作品简介 |
| `presentation/` | 答辩 PPT（16 页，含内嵌截图；v25 口径修订） |
| `补充材料/` | 8 类补充材料、证据文档与 5 张界面截图（`.md`/`.png`） |
| `docs/` | 技术方案、评分证据映射、边界说明等文档（`.md`/`.png`） |
| `demo/video/`、`demo/demo_video.mp4` | 演示/实录视频（`.mp4`） |
| `ecosystem/ecosystem_report.md` | 生态使用与贡献说明（v25 新增入包；2026-12-24 当前口径） |

> 本包不含任何代码、配置、数据、测试、压缩包或日志文件；完整源码、可运行原型、测试、依赖清单见源码仓库 GitCode/AtomGit/GitHub。

## 演示视频

- `demo/video/惠策通_DEMO_运行录像_1080p字幕版.mp4`：**v22 重录录像（2026-12-22，已覆盖包内文件）**：1920×1080、30 fps（1860 帧）、62.000 秒，单次连续录制未加速，内嵌中文解说字幕 + mov_text 字幕流；另有硬字幕版 `..._硬字幕.mp4`（与 `demo/demo_video.mp4` 逐字节一致）。

- `demo/video/惠策通_JiuwenSwarm平台运行_1080p字幕版.mp4`：1920×1080，147 秒，平台自主调用 Skill 实录，内嵌中文解说字幕 + mov_text 字幕流。


- **硬字幕保险版**（推荐评委用浏览器/<video> 直接播放）：
  - `demo/video/惠策通_DEMO_运行录像_1080p字幕版_硬字幕.mp4`：字幕已烧进画面，无需播放器加载 mov_text 软字幕流；ffprobe 仅 1 条 h264 视频流。
  - `demo/video/惠策通_JiuwenSwarm平台运行_1080p字幕版_硬字幕.mp4`：同上，平台自主调用实录的硬字幕版。
  - `demo/demo_video.mp4` 是第一段 DEMO 硬字幕版的同字节副本（sha256 一致），**即硬字幕版**，方便按官方 4.2 建议目录直接找到演示视频。

两段均为 MP4、1080P、时长小于 5 分钟、大小小于 500 MB、含解说字幕。

## 页面与判定口径

判定分三值：强匹配 / 需确认 / 不适用（初赛术语，不改名）。「强匹配」指填报信息与原文全部硬性条件初步相符，**不代表资格认定、审批结果、必然能领或资金到账**。所有数值门槛从政策原文运行时抽取，

金额带口径、不可相加：只按单条原文口径展示（应缴税额 / 加计扣除基数 / 无形资产摊销额），标注「单条原文口径参考，非到账承诺，不汇总、不可与其他政策相加，实际以主管部门最新口径为准」，每条判定附政策原文出处链接。

四企业形态自检实测分布：强匹配 7 / 需确认 7 / 不适用 6；样例 A 常州阿尔法（86人）口径为 04/01/00、样例 C 杭州味远餐饮为 00/00/05。**全部为团队自建测试，无真实用户试用，无第三方评测**。每日自动巡检真实政务源、持续提醒、按「到手金额 ÷ 申报成本」排序、制造业 30 条高频政策均为**上线目标 / 路线图**，当前未实现。

产品化链路通过 `/api/batch`（园区批量画像）、`/api/channels`（IM 模板与本地向量记忆）现场核验；`healthcheck_zero.py` 已把这两个接口纳入端到端检查。社区贡献：共 6 个 PR（1 个已合并 + 5 个修复 PR open 待审，GitHub CLA 均已签）。GitCode `openJiuwen/jiuwenswarm!12151` 文档修复已合并（2026-12-11，非本队提的 issue #3523）；`openJiuwen/skillhub !381`（GitHub #364）、`!382`（GitHub #365）、`!387`（GitHub #378）、`!390`（GitHub #383，修 playground 路径规范化绕过 #286 与验活异常释放全量会话 #285，23 项本地测试）为 4 个 skillhub 修复 PR，均 open 待审；#365 原 AI 审查曾未发现问题（head `9f2a0d1` P1 已修（历史记录；#336 当前 label 含 ci-failed，待复审））；#364 已按审查意见修订到 `17176dd`（两项 P2 自愈/标签保留）；#378 已按 P2 修订到 `70a8ae9`（平台占位符豁免收窄到 stdio-mcp 已声明且存在的 entrypoint、args 恰好一次，12 项回归测试通过）。另新增 agent-security 高影响安全修复 GitHub `openJiuwen-ai/agent-security#336` / GitCode `openJiuwen/agent-security!247`（Fixes #168：fetch 类工具 SSRF 仅拦 4 个精确 host，`127.0.0.2/[::1]/[fd00::1]/10.0.0.5/0.0.0.0/::ffff…` 内网/回环 IP 字面量被默认放行；新增本地 IP 字面量分类，保留显式 URL 规则、connection 例外与 runtime 既有契约，57 项回归；静态检查曾 SUCCESS、CLA 已签；**当前 GitHub/GitCode label 含 `ci-failed`（待复审；本地 57 项回归）**；原 AI 审查曾「未发现问题」，P1（未指定 IPv4 例外）已修并推 `9f2a0d1`；open 待审，不写合并）。issue：GitHub jiuwenswarm #14498 open，label `sig/jiuwenswarm`/`priority/major`/`status/ACCEPTED` 均为 collaboration-bot 机器人添加（非维护者人工采纳）；GitCode jiuwenswarm #7828 open，仅 `sig/jiuwenswarm` 标签。

（历史记录，2026-12-22 23:26 CST）Agentic Hub 当时状态（2026-12-22 23:26 CST 实时公开 Hub API 复核；当前 2026-12-24 口径见顶部「当前生态状态」段：23 条全部 APPROVED public）：个人中心 **19 条 Hub 记录（仅清单事实，六类均有资产记录；5 条审核中不计入已上架）**：10 Skill / 4 SwarmSkill / 1 Plugin（`huicetong-policy-toolkit`，plugin_id `2dc52b0f820d4fe0b188b52b98ef0cdd`，审核中·公开）/ 2 MCP 连接器 / 1 专家 / 1 专家团。14 件已公开 APPROVED：10 Skill + 4 SwarmSkill；其中「惠策通政策匹配」Skill v1.1.0 安装量 9，「huicetong-policy-revision-swarm」SwarmSkill v1.0.0 安装量 8，其余已公开 12 件为 3 件安装量 3、9 件安装量 2（合计 44、最高 9）。另有 2 个 MCP 连接器 + 1 专家 + 1 专家团 + 1 个 Plugin 共 5 条记录尚未公开/待审，审核通过前不写成已上架。Hub 政策匹配 Skill（asset_id=1c09526b10d24e899446635762f5350a）公开复核为 `GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / total=1 / `moderation_status=APPROVED` / `visibility=public`；政策修订 SwarmSkill（asset_id=576d6b6989a0445eaf0c1c468b21ad64）公开复核为 `GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=576d6b6989a0445eaf0c1c468b21ad64` HTTP 200 / total=1 / `APPROVED` / `public`，以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准。

14 件新增代码型资产（9 Skill / 3 SwarmSkill / 1 MCP 连接器 / 1 Plugin）均通过 `agentichub validate` 与各自 selftest（Plugin 包 4 个工具、22 项 unittest，zip sha256 `8e8c8833f45aae634234a6a5054f933c9130e98a709754c031e212b00f580d2f`）；另 10 件仅人设说明、无代码与自测的候选已从 Hub 主动删除，不凑数量。合规 MCP 连接器 v0.1.0 于 2026-12-10 提交后被审核驳回（登录个人中心实读 `moderation_status=REJECTED`），驳回原文：「该连接器依赖用户环境的 python3，可能导致不可用。建议使用uv 指令启动（exe 版本打包携带）。使用 python3 或者uv 因指令依赖，建议在描述和README中强调下软件环境需求信息。」已按意见修订为 v0.2.0：启动改为 `uv run`（不依赖用户环境的 python3），README 与描述写明软件环境要求，服务器固定 UTF-8 收发，自带协议自测 18 项全过，官方 `agentichub validate/pack` 通过；v0.2.0 已于 2026-12-20 重新提交到 Hub，登录个人中心实读为「审核中」，当时仍未公开/待审，审核通过前不计入已上架资产（历史口径；截至 2026-12-24 已 APPROVED public）。以上状态由 `verify_ecosystem_evidence.py` 现场只读复核，报告落在 `docs/ecosystem_external_evidence.txt`。

2026-12-23 更新（历史记录；当前 2026-12-24 口径见顶部「当前生态状态」段与下方 2026-12-24 更新段）：AgenticHub 个人中心共 **23 条记录**（此前 20 条 + 本次 3 个插件上传回执）。已公开 APPROVED 仍为 14 件（10 Skill + 4 SwarmSkill）；审核中 9 条：2 MCP / 1 专家 / 1 专家团 / 5 个 Plugin（`huicetong-policy-toolkit` `2dc52b0f820d4fe0b188b52b98ef0cdd`、`huicetong-policy-evidence-rail` `6a66d63e332e420eb27ff0ab79d15c4f`、`yagni-scope-gate` `bd91b348cd0d4fa0a91be875f1fffae0`、`perf-ab-evidence` `280e192775674369a3968a2277ecc34c`、`fresh-eyes-assumption-audit` `766da86500b54109bba79e999a1d5759`；除前两个政策插件外，后三个于 2026-12-23 上传，当时全部审核中、不写成已上架（历史口径；截至 2026-12-24 已 APPROVED public）。三个新插件的完整合同、测试与边界见各插件包及上传回执（`out/REPORT.md`；未上传前/审核通过前不宣称公开）。

2026-12-24 更新：5 个插件 1.0.0 已 APPROVED 并公开；1.0.1 已于 2026-12-23 提交 AgenticHub（version 级状态 PENDING，等待审核，公开最新仍为 1.0.0）。5 个插件 1.0.1 源码已入源码仓库，GitHub 镜像已补建（https://github.com/haoxu-dev/openjiuwen-113-huicetong）。

官方截止：复赛 DEMO 提交截止 2026-12-27 23:59（群公告原文；晋级邮件口径 12 月 27 日 24:00）；DEMO 评审结束 2027-01-01；前 49 支队伍，其中 30 支进决赛，其余入围奖。

自演进经验层走 `openjiuwen.LongTermMemory` 变量记忆（开源框架本地能力，非官方认证）：同一画像第二次判定能读到上次真实缺失的字段提示，

不同画像不串；SDK 不可用时自动回退本地经验层，`python selftest_official_memory.py` 可离线复核。

## 结论与边界

本项目默认不调用模型 API、不联网、不需要 GPU；政策文本来自 gov.cn 公开文件，逐字引用并标注出处。不代申报/不代提交、不碰资金账户、不汇总金额、不承诺到账、不构成法律/税务意见；无真实用户试用、无第三方评测。

企业画像均为虚构测试数据。详细边界见 `docs/technical_solution.md` 与 `补充材料/06_数据来源与合规说明.md`。
