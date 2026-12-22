# 评分点 → 证据对照（v21.36）

> 给评委的 3 分钟索引：每一项评分点都能在交付包中按路径/接口/测试直接核验。
> 所有数字均来自随包代码与本机可复跑测试；标注「待维护者审核」的 PR 不写成已合并。

## 一页速查

| 评分项 | 评委关心 | 本作品可核验证据 | 复跑方式 |
|---|---|---|---|
| **5.1 创新与应用价值（30）** | 真实场景、可审计、边界诚实 | 9 份 gov.cn 原文 / 153 条条款 / 12 门槛 / 5 条三值判定；原文锚点逐条可点开；申报材料草稿只列强匹配项；scope-line 标明「不代申报、不构成法律意见」；库外问题明确拒答；80 例自建回归（非独立第三方、非真人试用） | `cd demo && python selftest.py`；`python evaluation/run_eval.py`（80/80） |
| **5.2 技术与系统设计（30）** | 架构清晰、可复现、边界安全 | 官方 `openjiuwen 0.1.21` 随包离线 wheel；主流程 `Workflow + Runner` 编排 4 个 `WorkflowComponent`；每请求独立 `create_workflow_session()`；47 行 trace；官方 `LongTermMemory + ShelveStore` 持久化；可选润色走第 5 个官方组件 `AssistantAdvisor`（默认离线、模型失败降级）；SSRF/重定向防护 | `cd demo && python setup_official_runtime.py && python selftest_workflow_evidence.py`（16/0）；`python accept.py`（229/0） |
| **5.3 openJiuwen 生态使用（20）** | 真的用框架，不是模型按钮 | 首屏常驻官方徽标；结果区判定列表**上方**展示动态官方运行证据条（`runtime=openjiuwen.Workflow`、4 角色、trace 行数、LongTermMemory、独立 Session、本次耗时）；点击展开真实 Workflow 轨迹时间线；`/api/assistant/guide` 也由官方 Runner 的 `AssistantAdvisor` 组件执行；`verify_skill.py` 用 JiuwenSwarm `SkillManager` 验证 Skill 加载 | `cd demo && python selftest_workflow_evidence.py`（16/0）；`OFFICIAL_BASE=http://127.0.0.1:8858 node evaluation/verify_official_ui.mjs`（11/0）；`GUIDE_BASE=http://127.0.0.1:8858 node evaluation/verify_guide_ui.mjs`（35/0） |
| **5.4 生态贡献（20）** | 数量与类型、原创与技术质量、通用复用、社区贡献 | Agentic Hub 14 件公开 APPROVED（10 Skill + 4 SwarmSkill；安装量合计约 44、最高 9）；5 条审核中不计入；社区 PR 6 个（1 个已合并文档 PR + 5 个修复 PR open 待审）；1 组 feature issue 已 ACCEPTED；两句话贡献见 `docs/ecosystem_impact_onepager.md` | 公开 API 复核（Hub `publisher_name=TurboBrz`；GitHub PR 状态见下表）；证据快照 `docs/ecosystem_external_evidence.txt` |

## 5.3 官方框架使用证据（代码级）

| 官方能力 | 代码/接口位置 | 实测输出（本机 2026-12-22） |
|---|---|---|
| 4 个业务角色包装为官方 `WorkflowComponent` | `demo/jiuwen_runtime.py`：`WatchComponent / ParseComponent / MatchComponent / ComposeComponent`（继承 `openjiuwen.core.workflow.WorkflowComponent`） | `/api/match` trace 含 `PolicyWatcher / PolicyParser / PolicyMatcher / MaterialComposer` |
| 官方 `Workflow + Runner` 图执行 | `demo/jiuwen_runtime.py`：`build_workflow()`（`WorkflowCard`、`Workflow`、`Start`、`End`、连接 `start→watch→parse→match→compose→end`）；`run()` 调用 `Runner.run_workflow(...)` | `/api/match` → `runtime="openjiuwen.Workflow"`、47 行 trace、约 9–90 ms |
| 每请求独立 Session | `demo/jiuwen_runtime.py`：`create_workflow_session()` 每次请求新建；`server.py` 每次请求重新 `run` | `/api/runtime`：`concurrency.inflight=0`，并发探测不回串轨迹 |
| 官方跨请求记忆 | `demo/official_memory.py`：`openjiuwen.core.memory.LongTermMemory` + `ShelveStore` + `VariableUnit` | `/api/match` → `memory.official.backend="openjiuwen.LongTermMemory"`, `available=true`, `persistent=true`；同画像第 2 次 records=2 且 hints 出现「上次判定缺失」，异画像隔离 records=1 |
| 可选润色组件（v21.36 新增） | `demo/jiuwen_runtime.py`：`AssistantAdvisorComponent`（官方 `WorkflowComponent`）；`run_guide()` 走 `Runner.run_workflow`；`server.py` `POST /api/assistant/guide` 优先调用；SDK 不可用时兼容回退 | `/api/assistant/guide` 响应：`runtime="openjiuwen.Workflow"`、`workflow_trace` 含 `AssistantAdvisor`；默认 `mode=offline` 不调模型；模型端点不可达时 `degraded=true`、判定不变 |
| Skill 识别验证 | `demo/verify_skill.py` 使用 `jiuwenswarm.server.runtime.skill.skill_manager.SkillManager` | 可复跑校验 Skill 目录被平台扫描 |
| 官方运行时安装 | `demo/setup_official_runtime.py` + 随包 wheel | `openjiuwen 0.1.21` 离线安装，`/api/runtime` 显示 `openjiuwen.Workflow` |

### 架构层次（对外口径）

1. **官方编排层**：`openJiuwen Workflow + Runner` 调度 4 个业务 `WorkflowComponent` 与 1 个可选 `AssistantAdvisor` 组件；每次请求独立 Session。
2. **确定性业务层**：原文巡库 / 解析 / 匹配 / 材料草稿由 `core.py` 规则内核计算，保证可审计、不编造；**判定、金额、原文锚点不交给 LLM**。
3. **官方记忆层**：`openjiuwen.LongTermMemory + ShelveStore` 跨请求记忆，只回写本次真实判定产生的缺失字段/需确认项。
4. **可选润色旁路**：默认关闭；开启后也只润色识别/追问/建议文案，不改变三值判定、资格、金额或锚点；灰区明确声明，失败自动降级离线。

- **口径说明**：`4 个角色` 指 4 个业务 `WorkflowComponent`（PolicyWatcher/PolicyParser/PolicyMatcher/MaterialComposer）；trace 中还会出现 Orchestrator / ExperienceMemory，以及可选润色时的 AssistantAdvisor（不属于 4 个判定业务角色，不参与判定）。
- **回退口径**：SDK 不可用或官方 Workflow 执行异常时，`/api/assistant/guide` 回退直接调用并在响应中明确返回 `runtime="direct-fallback"`、`workflow_trace=[]`，不冒充官方执行；主流程 `/api/match` 只有 `runtime=openjiuwen.Workflow` 才展示官方证据。若运行回退，前端证据条显示离线回退，不显示官方成功。
- **LongTermMemory 边界**：只回写本次真实判定的政策 key、等级、需确认项与缺失字段（用于同画像经验提示），不存储完整材料原文、模型输入/输出、端点、API key 或凭证。

**UI 叙事（v21.37 模块化结果页）**：首屏常驻「openJiuwen 官方 Workflow+Runner · 4 角色 · 独立 Session」徽标与实时 runtime；结果区顶部为总览条，随后是全宽「官方智能体已运行」证据带（绿点 + 4 个业务角色链路 + 动态 runtime/trace/LongTermMemory/独立 Session/耗时，全部来自真实接口）；下方左侧「五条判定」、右侧「助手工作台」收拢卡（默认只显示已识别/待补/建议摘要 +「展开助手」，点开才显示 chips/追问/三槽位建议）；运行轨迹在独立抽屉（`#trace-drawer`）展示 `Start → PolicyWatcher → PolicyParser → PolicyMatcher → MaterialComposer → End`。首屏「可选润色（模型辅助，默认关闭）」折叠在高级设置里。

## 5.4 生态贡献证据（截至 2026-12-22）

### 已合并 / 在审 PR（真实状态，不写 open 为 merged）

| 仓库/PR | 状态 | 内容 | 规模 |
|---|---|---|---|
| jiuwenswarm GitCode `!12151` ↔ GitHub `#15048` | **已合并**（2026-12-11） | docs(contributing) 修正 GitHub 贡献入口链接 | 1 文件 +7/-7（文档 PR） |
| skillhub `#364 / !381` | open 待审（CI 绿、CLA 已签） | 发布类型切换保留已填表单（修 #7828） | 3 文件 +168/-13 |
| skillhub `#365 / !382` | open 待审（CI 绿、CLA 已签；AI 审查未发现问题） | 服务端拒绝重复团队/角色 id | 2 文件 +53/-0 |
| skillhub `#378 / !387` | open 待审（CI 绿、CLA 已签；已按 P2 收窄并补回归） | MCP 平台占位符未被误判为凭据 | 3 文件 +423/-0 |
| skillhub `#383 / !390` | open 待审（CI 绿、CLA 已签；23 passed、已回复复审） | playground catch-all 路径穿越绕过鉴权/配额 + 验活异常清空全量会话 | 3 文件 +333/-4 |
| agent-security `#336 / !247` | open 待审（head `ad1df44`：P1 未指定 IPv4 例外已修；静态检查/UT SUCCESS、CLA 已签、审查人已指派、AI 复审待跑） | fetch 类工具 SSRF：只拦 4 个精确 host，内网/回环 IP 字面量被默认放行；新增本地 IP 字面量分类，保留显式规则/连接例外/既有契约；43 项回归 | 4 文件 +138/-3 |

- **issue**：GitCode `#7828` / GitHub `#14498`（发布类型切换清空表单）— `ACCEPTED`、仍开放。
- **Hub 公开资产**：`publisher_name=TurboBrz` 返回 14 件 APPROVED（10 Skill + 4 SwarmSkill；安装量 9/8/3/3/3/2×9，合计约 44）；另有 5 条审核中不计入（2 MCP / 1 专家 / 1 专家团 / 1 Plugin）。
- **两句话贡献**（`docs/ecosystem_impact_onepager.md`）：
  1. skillhub #383 修 playground 路径规范化绕过鉴权配额 + 探活异常清空活跃会话（23 项本地测试通过）。
  2. agent-security #336 修 fetch 工具内网 IP 字面量绕过 SSRF（43 项回归，CI 绿/CLA/原 AI 审查曾未发现问题（head `ad1df44` P1 已修，CI 绿，复审待跑））。

### 严格边界（材料统一口径）

- 5 个修复 PR 目前 **open 待审**，不写成「已合并/已贡献进主线」；已合并的只有 1 个文档 PR。
- Hub 5 条审核中资产不计入已上架；安装量如实写「合计约 44、最高 9」。
- 80 例评测是团队自建回归集（非独立第三方评测）；未做真实用户试用（官方无硬性要求，材料已如实声明）。
- 模型端点与凭证不随包；任何模式下判定/金额/锚点只来自 `core.py`。

## 评委 3 分钟复跑清单

```bash
cd demo
python setup_official_runtime.py          # openjiuwen 0.1.21 离线安装
python server.py                           # 默认 8848，或 HUICE_PORT=8858
# 另开终端：
python selftest_guide.py                   # 68/0
python selftest_ui.py                      # 31/0
python selftest_workflow_evidence.py       # 16/0（官方 Workflow / 记忆 A/B / AssistantAdvisor / 回退 direct-fallback）
python accept.py                           # 229/0
python selftest.py                         # exit 0（7/7/6）
python evaluation/run_eval.py              # 80/80
python model_resilience_check.py           # RESILIENCE_OK
node evaluation/check_ui_parser.mjs        # PARSE_UI_PARITY_OK
OFFICIAL_BASE=http://127.0.0.1:8858 node evaluation/verify_official_ui.mjs  # 11/0（需 Playwright+Edge）
GUIDE_BASE=http://127.0.0.1:8858 node evaluation/verify_guide_ui.mjs        # 35/0（需 Playwright+Edge）
```

> 如环境没有 Playwright + Edge，`verify_official_ui.mjs` / `verify_guide_ui.mjs` 可跳过；其余 Python 回归均可离线复跑。
