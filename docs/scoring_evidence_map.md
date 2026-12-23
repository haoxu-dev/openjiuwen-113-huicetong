# 评分点 → 证据对照（v25 修订版，2026-12-24）

> 源码仓库（代码/测试/语料/wheel 均在仓库；本提交包不含代码，下文 `cd demo` 等命令与所有文件路径均在源码仓库执行）：GitCode https://gitcode.com/TurboBrz/openjiuwen-113-huicetong ｜ AtomGit https://atomgit.com/TurboBrz/openjiuwen-113-huicetong ｜ GitHub https://github.com/haoxu-dev/openjiuwen-113-huicetong
> 给评委的 3 分钟索引：每一项评分点都能在源码仓库中按路径/接口/测试直接核验。
> 所有数字均来自源码仓库代码与可复跑测试（源码仓库）；标注「待维护者审核」的 PR 不写成已合并。
> **当前口径（2026-12-24）**：v25 修订版（2026-12-24，已上传华为云 DEMO 阶段，状态「评分中」；上传次数以平台记录为准）；v24（2026-12-23 18:24，4/10，状态「评分中」）为历史提交。**证据位置（v25 沿用 v22 定稿画面；v22 为历史基线）**：首屏只放主名/副标题/输入/样例/边界；技术证据（openJiuwen Workflow+Runner、4 业务组件、Session、LongTermMemory）后置到结果页底部 `本次如何得出（技术审计）` 折叠；更早 v21.37（1/10，2026-12-22 18:34）为历史提交。**媒体（v25 沿用 2026-12-22 重拍版；v22 为历史基线）**：5 张界面截图（另含 01_系统架构图 1 张、hub_profile_18_20261221.png 1 张，共 7 张 png）与 62s DEMO 视频（主用字幕版：惠策通_DEMO_运行录像_1080p字幕版.mp4；硬字幕同内容版：惠策通_DEMO_运行录像_1080p字幕版_硬字幕.mp4，即 demo/demo_video.mp4）已按 v22 UI 重拍/重录并覆盖包内文件（录像 62.0s / 1920×1080 / 30 fps / 1860 帧）。

## 一页速查

| 评分项 | 评委关心 | 本作品可核验证据 | 复跑方式 |
|---|---|---|---|
| **5.1 创新与应用价值（30）** | 真实场景、可审计、边界诚实 | 9 份 gov.cn 原文 / 153 条条款 / 12 个数值门槛 / 5 条政策三值判定；原文锚点逐条可点开；申报材料草稿只列强匹配项；scope-line 标明「不代申报、不构成法律意见」；库外问题明确拒答；80 例自建回归（非独立第三方、非真人试用） | （在源码仓库执行）`cd demo && python selftest.py`；`python evaluation/run_eval.py`（80/80） |
| **5.2 技术与系统设计（30）** | 架构清晰、可复现、边界安全 | 本地 `openjiuwen 0.1.21` 开源框架、源码仓库随仓库提供离线 wheel（`vendor/`）；主流程 `Workflow + Runner` 编排 4 个 `WorkflowComponent`；每请求独立 `create_workflow_session()`；47 行 trace；框架 `LongTermMemory + ShelveStore` 持久化；可选润色走第 5 个组件 `AssistantAdvisor`（默认离线、模型失败降级）；SSRF/重定向防护 | （在源码仓库执行）`cd demo && python setup_official_runtime.py && python selftest_workflow_evidence.py`（16/0）；`python accept.py`（229/0） |
| **5.3 openJiuwen 生态使用（20）** | 真的用框架，不是模型按钮 | **当前证据位置（v25 沿用 v22 画面）**：首屏只放主名/副标题/输入/样例/边界；技术证据后置到结果页底部 `本次如何得出（技术审计）` 折叠（`runtime=openjiuwen.Workflow`、4 角色、trace 行数、LongTermMemory、独立 Session、本次耗时，全部来自真实接口，离线回退如实显示）；点击展开真实 Workflow 轨迹时间线；`/api/assistant/guide` 也由框架 Runner 的 `AssistantAdvisor` 组件执行；`verify_skill.py` 用 JiuwenSwarm `SkillManager` 验证 Skill 加载。（v21.36/37 曾把徽标与证据条前置到首屏/判定上方，为历史布局。） | （在源码仓库执行）`cd demo && python selftest_workflow_evidence.py`（16/0）；`OFFICIAL_BASE=http://127.0.0.1:8858 node evaluation/verify_official_ui.mjs`（16/0，断言已随 v22 布局重对齐；v21.36/37 当时为 11/0，历史记录）；`GUIDE_BASE=http://127.0.0.1:8858 node evaluation/verify_guide_ui.mjs`（42/0） |
| **5.4 生态贡献（20）** | 数量与类型、原创与技术质量、通用复用、社区贡献 | Agentic Hub **23 条公开资产全部 APPROVED + public**（10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家 / 1 专家团；安装量合计 44、最高 9）；5 个 Plugin 公开 1.0.0、1.0.1 version 级 PENDING（2026-12-23 提交）；社区 PR 6 个（1 个已合并文档 PR + 5 个修复 PR open 未合并）；issue GitHub #14498 open（机器人受理标签）/ GitCode #7828 open；两句话贡献见 `docs/ecosystem_impact_onepager.md` | 公开 API 复核（Hub `publisher_name=TurboBrz`；GitHub PR 状态见下表）；证据快照 `docs/ecosystem_external_evidence.txt`（见源码仓库） |

## 5.3 框架使用证据（代码级，本地开源框架 `openJiuwen`，非政府官方认证）

| 框架能力 | 代码/接口位置 | 实测输出（本机 2026-12-22） |
|---|---|---|
| 4 个业务角色包装为框架 `WorkflowComponent` | `demo/jiuwen_runtime.py`：`WatchComponent / ParseComponent / MatchComponent / ComposeComponent`（继承 `openjiuwen.core.workflow.WorkflowComponent`） | `/api/match` trace 含 `PolicyWatcher / PolicyParser / PolicyMatcher / MaterialComposer` |
| 框架 `Workflow + Runner` 图执行 | `demo/jiuwen_runtime.py`：`build_workflow()`（`WorkflowCard`、`Workflow`、`Start`、`End`、连接 `start→watch→parse→match→compose→end`）；`run()` 调用 `Runner.run_workflow(...)` | `/api/match` → `runtime="openjiuwen.Workflow"`、47 行 trace、约 9–90 ms |
| 每请求独立 Session | `demo/jiuwen_runtime.py`：`create_workflow_session()` 每次请求新建；`server.py` 每次请求重新 `run` | `/api/runtime`：`concurrency.inflight=0`，并发探测不回串轨迹 |
| 框架跨请求记忆 | `demo/official_memory.py`：`openjiuwen.core.memory.LongTermMemory` + `ShelveStore` + `VariableUnit` | `/api/match` → `memory.official.backend="openjiuwen.LongTermMemory"`, `available=true`, `persistent=true`；同画像第 2 次 records=2 且 hints 出现「上次判定缺失」，异画像隔离 records=1 |
| 可选润色组件（v21.36 新增） | `demo/jiuwen_runtime.py`：`AssistantAdvisorComponent`（框架 `WorkflowComponent`）；`run_guide()` 走 `Runner.run_workflow`；`server.py` `POST /api/assistant/guide` 优先调用；SDK 不可用时兼容回退 | `/api/assistant/guide` 响应：`runtime="openjiuwen.Workflow"`、`workflow_trace` 含 `AssistantAdvisor`；默认 `mode=offline` 不调模型；模型端点不可达时 `degraded=true`、判定不变 |
| Skill 识别验证 | `demo/verify_skill.py` 使用 `jiuwenswarm.server.runtime.skill.skill_manager.SkillManager` | 可复跑校验 Skill 目录被平台扫描 |
| 运行时安装 | `demo/setup_official_runtime.py` + 源码仓库随仓库 wheel（`vendor/`） | `openjiuwen 0.1.21` 离线安装，`/api/runtime` 显示 `openjiuwen.Workflow` |

### 架构层次（对外口径）

1. **编排层**：本地 `openJiuwen Workflow + Runner`（开源框架）调度 4 个业务 `WorkflowComponent` 与 1 个可选 `AssistantAdvisor` 组件；每次请求独立 Session。
2. **确定性业务层**：原文巡库 / 解析 / 匹配 / 材料草稿由 `core.py` 规则内核计算，保证可审计、不编造；**判定、金额、原文锚点不交给 LLM**。
3. **记忆层**：`openjiuwen.LongTermMemory + ShelveStore` 跨请求记忆，只回写本次真实判定产生的缺失字段/需确认项。
4. **可选润色旁路**：默认关闭；开启后也只润色识别/追问/建议文案，不改变三值判定、资格、金额或锚点；灰区明确声明，失败自动降级离线。

- **口径说明**：`4 个角色` 指 4 个业务 `WorkflowComponent`（PolicyWatcher/PolicyParser/PolicyMatcher/MaterialComposer）；trace 中还会出现 Orchestrator / ExperienceMemory，以及可选润色时的 AssistantAdvisor（不属于 4 个判定业务角色，不参与判定）。
- **回退口径**：SDK 不可用或框架 Workflow 执行异常时，`/api/assistant/guide` 回退直接调用并在响应中明确返回 `runtime="direct-fallback"`、`workflow_trace=[]`，不冒充框架执行；主流程 `/api/match` 只有 `runtime=openjiuwen.Workflow` 才展示运行证据。若运行回退，结果页折叠内证据显示离线回退，不显示成功。
- **LongTermMemory 边界**：只回写本次真实判定的政策 key、等级、需确认项与缺失字段（用于同画像经验提示），不存储完整材料原文、模型输入/输出、端点、API key 或凭证。

**UI 叙事（v25 沿用 v22 定稿）**：首屏只放主名 `惠策通 · 政策兑现智能体`、副标 `小微企业政策核对助手（当前版本）`、一句话、输入框 + `填入样例 A：常州阿尔法（86人）` / `填入样例 C：杭州味远餐饮` + `开始核对`、边界常显；**不再展示** runtime/4 角色徽标/证据带。结果页 6 模块：① `本次核对结论`（04/01/00）→ ② `强匹配（4 条）`（组内固定顺序，标注「顺序仅表示核对状态，不是推荐或优先级；4 条为样例 A 口径。」）→ ③ `需确认（补齐后重算）`（显示缺失字段）→ ④ `不适用（展开看原因）`（折叠，切杭州味远餐饮 0/0/5 可查看）→ ⑤ `办理前边界`常显 → ⑥ `本次如何得出（技术审计）`折叠（4 个业务组件对应：建档 / 巡库（本地目录）/ 匹配 / 备料 = 可运行；本地模块：本地提醒文本 / 三层记忆；未实现（路线图）：真实政务源抓取 / IM 与账号推送 / 定时任务 / 真实复盘。 + openJiuwen Workflow+Runner / 独立 Session / LongTermMemory 编排证据 + 9 份/153 映射/229 断言/80 例自建回归等，数据全部来自真实接口）；运行轨迹在折叠内展示 `Start → PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer → End`。「可选润色（模型辅助，默认关闭）」折叠在高级设置里。（v21.36/v21.37 曾把徽标与证据条前置到首屏与判定列表上方，为历史布局；证据本身不删除，位置后移。）

## 5.4 生态贡献证据（当前 2026-12-24 复核；旧快照为历史记录）

### 已合并 / 在审 PR（真实状态，不写 open 为 merged）

| 仓库/PR | 状态 | 内容 | 规模 |
|---|---|---|---|
| jiuwenswarm GitCode `!12151` ↔ GitHub `#15048` | **已合并**（2026-12-11） | docs(contributing) 修正 GitHub 贡献入口链接 | 1 文件 +7/-7（文档 PR） |
| skillhub `#364 / !381` | open 待审（CLA 已签） | 发布类型切换保留已填表单（修 #7828） | 3 文件 +168/-13 |
| skillhub `#365 / !382` | open 待审（CLA 已签；AI 审查未发现问题） | 服务端拒绝重复团队/角色 id | 2 文件 +53/-0 |
| skillhub `#378 / !387` | open 待审（CLA 已签；已按 P2 收窄并补回归） | MCP 平台占位符未被误判为凭据 | 3 文件 +423/-0 |
| skillhub `#383 / !390` | open 待审（CLA 已签；23 passed、已回复复审） | playground catch-all 路径穿越绕过鉴权/配额 + 验活异常清空全量会话 | 3 文件 +333/-4 |
| agent-security `#336 / !247` | open 待审（head `9f2a0d1`：P1 未指定 IPv4 例外已修；**本地 57 项回归；当前 PR label 含 `ci-failed`（待复审）**；CLA 已签） | fetch 类工具 SSRF：只拦 4 个精确 host，内网/回环 IP 字面量被默认放行；新增本地 IP 字面量分类，保留显式规则/连接例外/既有契约；57 项回归 | 4 文件 +138/-3 |

- **issue**：GitHub `#14498`（发布类型切换清空表单）open，label `sig/jiuwenswarm`、`priority/major`、`status/ACCEPTED` 均为 collaboration-bot 机器人添加（非维护者人工采纳）；GitCode `#7828` open，仅 `sig/jiuwenswarm` 标签（无 ACCEPTED 标签）。
- **Hub 公开资产（2026-12-24 复核）**：`publisher_name=TurboBrz` 返回 **23 条全部 APPROVED + public**（10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家 / 1 专家团；安装量合计 44、最高 9）；5 个 Plugin 公开最新 1.0.0、1.0.1 version 级 PENDING（2026-12-23 提交，不写已过审）。
- **两句话贡献**（`docs/ecosystem_impact_onepager.md`）：
  1. skillhub #383 修 playground 路径规范化绕过鉴权配额 + 探活异常清空活跃会话（23 项本地测试通过）。
  2. agent-security #336 修 fetch 工具内网 IP 字面量绕过 SSRF（本地 57 项回归；当前 PR label 含 `ci-failed` 待复审；CLA 已签；head `9f2a0d1` P1 已修）。

### 严格边界（材料统一口径）

- 5 个修复 PR 目前 **open 待审**，不写成「已合并/已贡献进主线」；已合并的只有 1 个文档 PR。
- （历史记录口径；当前 2026-12-24：23 条全部 APPROVED public，审核中资产为 0）当时 Hub 5 条审核中资产不计入已上架；安装量如实写「合计约 44、最高 9」。
- 80 例评测是团队自建回归集（非独立第三方评测）；未做真实用户试用（官方无硬性要求，材料已如实声明）。
- 模型端点与凭证不随提交包提供（也不在源码仓库中）；任何模式下判定/金额/锚点只来自 `core.py`。

## 评委 3 分钟复跑清单（在源码仓库执行）

```bash
cd demo
python setup_official_runtime.py          # openjiuwen 0.1.21 本地离线安装
python server.py                           # 默认 8848，或 HUICE_PORT=8858
# 另开终端：
python selftest_guide.py                   # 68/0
python selftest_ui.py                      # 60/0
python selftest_workflow_evidence.py       # 16/0（本地 Workflow / 记忆 A/B / AssistantAdvisor / 回退 direct-fallback）
python accept.py                           # 229/0
python selftest.py                         # exit 0（7/7/6）
python evaluation/run_eval.py              # 80/80
python model_resilience_check.py           # RESILIENCE_OK
node evaluation/check_ui_parser.mjs        # 92/92（PARSE_UI_PARITY_OK）
OFFICIAL_BASE=http://127.0.0.1:8858 node evaluation/verify_official_ui.mjs  # 16/0（需 Playwright+Edge；断言已随 v22 布局重对齐；v21.36/37 当时为 11/0，历史记录）
GUIDE_BASE=http://127.0.0.1:8858 node evaluation/verify_guide_ui.mjs        # 42/0（需 Playwright+Edge）
REPORT_BASE=http://127.0.0.1:8858 node evaluation/verify_report_ui.mjs       # 20/0（下载核对报告，需 Playwright+Edge）
```

> 如环境没有 Playwright + Edge，`verify_official_ui.mjs` / `verify_guide_ui.mjs` 可跳过；其余 Python 回归均可离线复跑。

> 2026-12-23 更新（历史记录；当前 2026-12-24 口径见本节开头）：Hub 记录为 23 条（当时 14 件已公开 APPROVED + 9 条审核中，审核中含 5 个 Plugin：2 政策 + 3 通用新插件）；新增 3 个通用插件 `yagni-scope-gate` / `perf-ab-evidence` / `fresh-eyes-assumption-audit`（其后 1.0.0 已 APPROVED 公开；1.0.1 PENDING）；详见 `docs/ecosystem_impact_onepager.md`。
