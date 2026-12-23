# 惠策通 · 生态使用与贡献说明

源码仓库（三站同 main，内容一致，链接见下）：GitCode https://gitcode.com/TurboBrz/openjiuwen-113-huicetong ｜ AtomGit https://atomgit.com/TurboBrz/openjiuwen-113-huicetong ｜ GitHub https://github.com/haoxu-dev/openjiuwen-113-huicetong

> 本文件按官方《生态使用与贡献说明》要求撰写，只陈述可复现事实与磁盘证据，不编造发布链接或调用记录。

## 当前口径（2026-12-24 复核；以下「一句话结论」与第七节旧快照为历史记录）

- **Hub**：公开资产 **23 条全部 APPROVED + public**（10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家（agent-template）/ 1 专家团（agent-group）；安装量合计 44、最高 9）；5 个 Plugin 公开最新 **1.0.0 APPROVED**，**1.0.1 为 version 级 PENDING**（2026-12-23 提交，等待审核，不写已过审）。
- **社区 PR（6 个，双站镜像不重复计数）**：**1 合并**（jiuwenswarm #15048（https://github.com/openJiuwen-ai/jiuwenswarm/pull/15048；GitCode !12151）文档 PR，2026-12-11；唯一合并 PR）+ **5 修复 open 未合并**（skillhub #364/!381、#365/!382、#378/!387、#383/!390、agent-security #336/!247）。#336/!247：本地 57 项回归；**当前 GitHub/GitCode label 含 `ci-failed`（待复审）**；不写「CI SUCCESS/CI 绿」。
- **issue**：GitHub jiuwenswarm #14498 open，label `sig/jiuwenswarm`、`priority/major`、`status/ACCEPTED` 均为 collaboration-bot 机器人添加（非维护者人工采纳）；GitCode jiuwenswarm #7828 open，仅 `sig/jiuwenswarm` 标签。
- **源码仓库**：三站同 main（GitCode/AtomGit/GitHub，链接见文件头）。平台：v25 修订版（2026-12-24，已上传华为云 DEMO 阶段，状态「评分中」；上传次数以平台记录为准）；v24（2026-12-23 18:24，4/10，评分中）为历史提交。

## 当前一句话结论（2026-12-24 版）

惠策通：Agentic Hub 公开资产 23 条全部 APPROVED public（10 Skill / 4 SwarmSkill / 5 Plugin / 2 MCP / 1 专家 / 1 专家团）；5 个 Plugin 公开 1.0.0 APPROVED、1.0.1 version 级 PENDING（2026-12-23 提交）；社区 PR 6 个 = 1 合并 + 5 修复 open 未合并（#336 当前 label 含 ci-failed 待复审）；issue 受理标签为 collaboration-bot 机器人添加（非维护者人工采纳）。源码与可复跑测试在源码仓库（GitCode/AtomGit/GitHub）。旧版一句话结论（2026-12-21 时点详情）移至文末「附录：历史快照」。


## 一、生态使用情况（用了哪些 openJiuwen 能力、怎么接的）

### 1. 用了什么

| 官方能力 | 本项目里的用途 | 证据 |
|---|---|---|
| `openjiuwen.core.workflow.WorkflowComponent` | 四个业务智能体的包装基类 | `jiuwen_runtime.py`  `_BizComponent` |
| `openjiuwen.core.workflow.Workflow` | 把四步串成官方工作流图 | `jiuwen_runtime.py`  `build_workflow()` |
| `openjiuwen.core.runner.runner.Runner.run_workflow()` | 执行这张图 | `jiuwen_runtime.py` |
| SDK 版本 | openJiuwen **0.1.21**（源码仓库 `vendor/` wheel 本地安装，不联网；本提交包不含代码） | `requirements.txt:15`、`OFFICIAL_RUNTIME_EVIDENCE.md:3`（见源码仓库） |

### 2. 接入方式与调用链路

```
用户填企业画像 → POST /api/match (server.py)
  → server.py 检测官方 SDK 已装 → 调用 jiuwen_runtime.run(corpus, profile)
  → 官方 Workflow 依次执行 4 个 WorkflowComponent：
       PolicyWatcher（巡库）→ PolicyParser（抽门槛）
       → PolicyMatcher（三值判定）→ MaterialComposer（申报材料）
  → 每个组件 trace_metadata() 报出自己的处理量，供官方可观测链路使用
  → 返回 5 条判定 / 12 门槛 / 44–45 步轨迹（默认官方 Workflow，随画像浮动；离线内核 33 步）
```

业务判定逻辑全部留在 `core.py` 的确定性内核里，官方运行时只负责编排与调度，两者对同一画像的判定**逐项一致**（见 `OFFICIAL_RUNTIME_EVIDENCE.md`）。

### 3. 是不是真的在用（实测）

`/api/runtime` 实测返回：

```json
{"active":"openjiuwen.Workflow","sdk_version":"0.1.21","error":"","concurrency":{"max_inflight":10}}
```

即默认路径跑的就是官方引擎，不是离线兜底。离线内核仅在评委机器 Python 版本与源码仓库 wheel（`vendor/`，随仓库提供）不兼容、无法本地安装 SDK 时自动启用，判定结果不变——这是保底，不是默认。

### 4. 使用前后的效果变化

官方 Workflow 与接入前的离线内核相比：判定结果、原文锚点、金额算式完全一致；差异在**执行可观测性**——每个组件通过 `trace_metadata()` 暴露处理数据量；离线内核 33 步，默认官方 Workflow（含画像驱动的规则规划、规划步骤与四角色交叉复核）实测 44–45 步（随画像浮动），便于评委核对每一步由哪个智能体完成。

## 二、生态贡献情况

### 1. 贡献了什么

原创 Skill：**`huicetong-policy-matcher`**（惠策通政策匹配器）

- 功能：给一家企业画像，按 9 份 gov.cn 政策原文逐条核对硬门槛，输出强匹配/需确认/不适用与原文锚点。
- 构成：`SKILL.md`（说明）+ `run.py`（入口）+ `agents.py` / `core.py`（判定）+ `corpus.json`（语料）+ 3 个示例画像。
- 复用价值：与平台解耦，可独立运行；判定逻辑不依赖任何外部大模型，结果可离线复现。
- 源码位置：`demo/jiuwenswarm_skill/huicetong-policy-matcher/`；已打包为 `demo/ecosystem/dist/huicetong-policy-matcher.zip`（附 sha256）。
- 跨场景复用边界与操作配方：见 `docs/skill_reuse_guide.md`。该指南明确什么能直接复用（画像协议、三值判定、原文锚点、离线复现、CLI），什么必须替换（语料、抽取正则、政策定义），并给出最小替换清单与验收命令；不把领域绑定说成"开箱通用"。

### 2. 平台是否真的用起来（实测证据）

`live_proof/live_run_result.json` 记录了一段真实平台会话：

- `skill_invoked: true`
- 工具序列 8 步，第一个就是 `skill_tool({"skill_name":"huicetong-policy-matcher"})`
- 全程 55.0 秒
- 原始逐字记录：`live_proof/session_history.jsonl`（8 次）、`session_history_18calls.jsonl`（18 次）

即：**没人点名 Skill、没人告诉入口，平台第一步就自主选中了它**——这是"生态能力被真正使用"的硬证据，不是自述。

### 3. 发布状态（官方市场真实回执）

已通过 GitCode OAuth 登录 Agentic Hub 完成真实发布，未使用匿名发布，也未在仓库中保存任何凭证：

- 平台：openJiuwen Agentic Hub（`https://agentichub.openjiuwen.com/`）
- Skill 包名：`huicetong-policy-matcher`
- 显示名：惠策通政策匹配
- 版本：`v1.0.0`
- 发布类型：Skill（平台识别结果为 Skill）
- plugin_id：`1c09526b10d24e899446635762f5350a`
- 详情页：`https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a`
- 个人中心：`https://agentichub.openjiuwen.com/profile`
- 页面实测状态（2026-12-10 19:35 CST 只读复核）：`moderation_status=APPROVED`、`publish_result=publish_success`、`visibility=public`、`publisher_name=TurboBrz`、`plugin_type=skill`、`latest_version=1.0.0`；公开检索 `total=1`
- 可见性：公开、已进入公开市场并可被公开检索（`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / total=1）；现场指标：装机 6、点赞 0、收藏 0、浏览 1（接口原值，不夸大；复核时间以 `docs/ecosystem_external_evidence.txt` 首行为准）

发布回执原文：「「huicetong-policy-matcher」v1.0.0 成功上传，已进入审核；私有Skill通过后不会进入公开市场，公开Skill通过后将在市场展示。请前往个人中心查看审核状态。（plugin_id：1c09526b10d24e899446635762f5350a）」

- 状态更新（2026-12-20）：已关联既有条目提交 **v1.1.0**——SKILL.md 验收口径由 168 条更新为 229 条断言（与公开仓 `demo/accept.py` 一致；本 Skill 子目录只含判定内核与 CLI）；新增两个可独立运行的跨领域复用样例 `reuse_example_talent_housing/`（人才租房补贴，下限门槛，自检 11/11）与 `reuse_example_green_manufacturing/`（绿色制造，上下限混合门槛，自检 11/11）；Python 版本要求写明 3.11～3.13；判定内核（`core.py` / `agents.py` / `run.py` / `corpus.json`）未变。登录个人中心实读为「惠策通政策匹配 v1.1.0 · 审核中 · 公开」（历史口径；截至 2026-12-24 已 APPROVED public）；线上公开版本仍为 v1.0.0，审核通过前不把 v1.1.0 写成已上架。

配合上节的源码包、validate/pack 校验和平台自主调用实录，本项贡献既有可运行能力，也有真实市场发布回执。

### 4. 社区 bug fix / feature issue（真实提交）

除 Skill 资产外，已向 openJiuwen 的 `jiuwenswarm` 社区提交一条真实 feature issue：

- 链接：`https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828`
- 标题：`[Feature] 发布类型切换后应保留已填写元数据与上传文件`
- 提交者：`TurboBrz`；模块：`前端`
- GitCode API 实测状态（历史口径；2026-12-24 复核修正）：`state=open`；GitCode 仅 `sig/jiuwenswarm` 标签（无 ACCEPTED 标签）；GitHub 镜像 #14498 的 `status/ACCEPTED`/`priority/major` 均为 collaboration-bot 机器人标签（非维护者人工采纳）；此前「已受理并指派维护者 zhaohengfei」未见 labels/assignees 实证，不再作当前表述。
- 状态更新（2026-12-18 02:32 CST 只读复核）：就上游 `issue #3523` 提交的文档修复 PR #12151（回应既有 issue #3523，非本队提出；1 file +7/-7） 已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。 见第七节。
- 内容来源：真实发布 `huicetong-policy-matcher` v1.0.0 时遇到的表单状态问题（切换发布类型清空全部已填元数据与已选文件），附完整复现步骤与改进建议。
- 状态更新（2026-12-20 17:00 CST）：已就 #7828 提交修复 PR——GitCode `https://gitcode.com/openJiuwen/skillhub/pull/381`（GitHub 镜像 `https://github.com/openJiuwen-ai/skillhub/pull/364`），fork `TurboBrz/skillhub` 分支 `fix/publish-keep-form-on-type-switch`（首版提交 `0541a3e`、按 AI 评审意见修订 `17176dd`，3 文件 +128/−14），修复发布抽屉切换类型时清空元数据/文件的问题；验证：`npx tsc --noEmit`、`node --test frontend/tests` 24 项、`npm run build` 通过，jsdom 行为验证 25/25（修复前同一套检查失败 13 项）；当前 state=open、待审，不写成已合并。同日另提交第二个修复 PR（GitCode skillhub!382 / GitHub #365，服务端重复角色 id 校验）与第 4 类资产「专家」huicetong-policy-advisor v1.0.0（当时审核中；历史提交记录，截至 2026-12-24 已 APPROVED public），详见本节末尾“4.”。

## 三、合规声明

- 本作品不含任何作者本机路径、内部端口或私有通道信息；模型端点一律从环境变量读取，文件里只有占位符。
- 政策原文为 9 份 gov.cn 公开文件，企业画像为虚构示例，无隐私数据。
- 所有调用记录、证据文件均为真实运行留存，未伪造。


## 四、第二类型可复用资产：政策修订协同 SwarmSkill（可运行原型，已公开上架）

除已发布的单 Skill 外，本作品新增一件**不同类型**的可复用生态资产：`swarmskill-policy-revision`（政策修订协同专家团 / SwarmSkill）。

- 位置：`demo/ecosystem/swarmskill-policy-revision/`，独立目录，与惠策通主程序解耦，可单独安装复用。
- 结构：按官方 SwarmSkills 规范提供 `SKILL.md`（frontmatter `kind=swarm-skill`，5 个角色）、`roles/`（coordinator / collector / differ / impact-analyst / risk-reviewer 五个角色文件）、`workflow.md`（Mermaid 流程图 + 6 步质量门控）、`bind.md`（资源/行为约束 + 降级）、`dependencies.yaml`（skills + tools 两段）。
- 可运行入口：`python swarm.py --old examples/snapshot_2024.json --new examples/snapshot_2026.json`（JSON 报告），`--format md` 人读摘要，`--no-review` 走 bind.md 降级，`--check` 内置自测；`policy_core.py` 纯标准库零依赖。
- 自测：`tests/test_swarm.py` 49/49 PASS（退出码 0），`swarm.py --check` 10/10 OK；示例输出差异 4 条、high 2 条、待办 2 项，均回指 `doc_id#clause_id` 锚点。
- 复用价值：把"两版政策快照的条款级差异审查"抽成多角色协同 SOP，任何政策/合规类 Agent 都可直接复用；同类资产不多（2026-12-19 遍历公开市场 13336 件实测：「合规与法律」类共 140 件，其中 SwarmSkill 35 件；全站 SwarmSkill 848 件）。注：本资产在 Hub 上目前归入「生活与健康」类目，未归合规类。
- 状态更新（2026-12-10 20:35 CST）：该 SwarmSkill 已通过 EGO 现有 GitCode 登录态真实提交到 Agentic Hub 并**已公开上架**，asset_id=`576d6b6989a0445eaf0c1c468b21ad64`，`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=576d6b6989a0445eaf0c1c468b21ad64` HTTP 200 / total=1 / `APPROVED` / `publish_success` / `public`，现场指标装机 5、点赞 0、收藏 0、浏览 0（以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准），回执 `docs/ecosystem_external_evidence.txt`（由 `demo/verify_ecosystem_evidence.py` 现场复核重写）。详见第七节。

**状态更新（2026-12-10 20:35 CST，只读复核）**：`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=576d6b6989a0445eaf0c1c468b21ad64` HTTP 200 / `total=1` / `items=1`，`moderation_status=APPROVED`、`publish_result=publish_success`、`visibility=public`、`publisher_name=TurboBrz`、`plugin_type=swarmskill`、`latest_version=1.0.0`。即该 SwarmSkill **已在 Agentic Hub 公开上架、出现在公开列表中**。现场指标：装机 5、点赞 0、收藏 0、浏览 0（以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准）。原始回执 `docs/ecosystem_external_evidence.txt`（由 `demo/verify_ecosystem_evidence.py` 现场复核重写）；公开详情页 https://agentichub.openjiuwen.com/profile/plugins/576d6b6989a0445eaf0c1c468b21ad64。合规 MCP 连接器（asset_id=c5ff6fb42a924d2f83b2e35e15f3991a）2026-12-20 登录个人中心实读为「发布失败（审核不通过）」，v0.2.0 已按驳回意见修订并于同日重新提交，登录个人中心实读为「审核中」（历史提交记录；截至 2026-12-24 已 APPROVED public），审核通过前不计入已上架。

## 五、社区 PR 攻坚材料（补丁已备，待用户账号提交）

- `补充材料/证据_生态PR攻坚_skillhub306_补丁.patch`：针对 `openJiuwen-ai/skillhub#306`（GitCode `#305`，数字下划线登录名被 PyYAML 当整数）的标准 git format-patch 补丁，含前端 `forceQuotes` 单行修复 + 回归测试。
- 状态更新（2026-12-10）：CLA 已确认签署（bot 在新 PR 自动评论 `openJiuwen-cla/yes`）；#306 专用补丁仍未单独提 PR，但已用同账号对 `jiuwenswarm#3523` 提交真 PR #12151（见第七节）。#306 补丁仍是"已备材料、未提 PR"，不冒充已合并。
- 状态更新（2026-12-18 02:32 CST 只读复核）：PR #12151 已合并；issue #3523 已 ACCEPTED、截至 2026-12-19 仍开放（见第七节第 3 小节）；该问题已由其他贡献者的修复 PR `https://github.com/openJiuwen-ai/skillhub/pull/320`（配对 GitCode !355，2026-12-10 开启）处理。
- 状态更新（2026-12-19 晚只读复核，GitHub API）：该 PR #320 已合并（`merged=true`，`merged_at=2026-12-19T08:10:40Z`），skillhub#306 这一问题由社区先行修复；我方针对同一问题的补丁未单独提交 PR，保留作参考材料，不计入本队贡献。


## 六、第三类型可复用资产：政策合规 MCP 连接器（v0.1.0 被驳回，v0.2.0 已于 2026-12-20 重新提交、当时审核中；截至 2026-12-24 已 APPROVED public）

新增第三件不同类型资产：`agent-mcp-policy-gateway`（政策合规文档网关，MCP 连接器 / agent-mcp）。（说明：原句「合规类连接器全站仅 1 个，属最稀缺类型」为提交前的观察；2026-12-19 复核全站 agent-mcp 连接器共 97 件，原说法已无法对照，故删去，不作为稀缺性依据。）

- 位置：`demo/ecosystem/agent-mcp-policy-gateway/`，独立 MCP server，不依赖惠策通主程序、不联网、不要模型端点；任何 Agent/workflow 可直接接入。
- 结构：`plugin.yaml` + `manifest.json` + `mcp.json` + `policy_compliance_gateway/`（server.py 实现 stdio JSON-RPC）+ `test_server.py` + `examples/` 三个调用样例 + `corpus.json`。
- 三个能力（进程内实测可用）：`search_documents` 关键词搜政策条款并返回 `doc_id#行号` 锚点；`extract_thresholds` 抽取金额/比例门槛（实测 300万元/25%/20% 全带锚点）；`resolve_source` 溯源到来源 URL + 原文摘录。
- 校验状态（2026-12-20，v0.2.0）：官方 `agentichub validate` 输出 `Plugin validation passed.`、`agentichub pack` 通过；自带协议自测 18 项全过（普通 Python 与 `uv run` 两种启动方式各跑一遍，含一组去掉 `PYTHONUTF8` / `PYTHONIOENCODING` 的用例），解包后按 `mcp.json` 的 `uv run` 命令启动、逐条收发与退出均正常。（旧稿曾写「stdio 冒烟测试受 `OSError Errno 22` 管道兼容影响」——实为当时自测脚本在服务器存活时去读它的 stderr 而阻塞，根因在测试脚本、已修正，不是管道兼容问题。）
- 数据诚实说明：内置 `corpus.json` 是**示例口径**（作者自述 `Sample records authored for this connector`，URL 指向 gov.cn 公开栏目页），不是逐字政策原文，不构成法律意见；正式使用前需核对最新官方文件——连接器与 README 均已如实标注。
- 状态更新（2026-12-10）：该 MCP 连接器已通过 EGO 现有 GitCode 登录态真实提交到 Agentic Hub，状态 `pending_moderation`（提交回执；2026-12-19 公开接口查不到、状态未确认），asset_id=`c5ff6fb42a924d2f83b2e35e15f3991a`，**不是"已上架"**。详见第七节与 `https://agentichub.openjiuwen.com/profile`。
- 状态更新（2026-12-19 复核）：提交回执为 `pending_moderation`；截至 2026-12-19 公开接口按 asset_id 查询 `total=0`，匿名无法读取审核态/私有状态，当时未能确认其审核状态。
- 状态更新（2026-12-20，登录个人中心实读）：v0.1.0 为「发布失败（审核不通过）」，`moderation_status=REJECTED`。驳回原文：「该连接器依赖用户环境的 python3，可能导致不可用。建议使用uv 指令启动（exe 版本打包携带）。使用 python3 或者uv 因指令依赖，建议在描述和README中强调下软件环境需求信息。」
- 已按驳回意见修订为 v0.2.0（`mcp.json` 启动改为 `uv run --no-project -- python -m policy_compliance_gateway.server`；README、`plugin.yaml` 与 `manifest.json` 的描述写明「需 PATH 上有 uv、无第三方 Python 包」；服务器固定 UTF-8 收发；版本号与自测同步升级）。安装包由官方 `agentichub pack` 生成、校验通过；v0.2.0 已于同日重新提交，见下一条。
- 状态更新（2026-12-20，重新提交）：v0.2.0 已在 Hub 发布页关联既有条目重新提交（上传官方 `agentichub pack` 生成的安装包），登录个人中心实读为「Policy & Compliance Document Gateway v0.2.0 · 审核中 · 公开」；公开接口按 asset_id 查询仍为 `total=0`（审核中的版本不进公开列表）。**审核通过前不计入已上架资产。**（历史提交记录；截至 2026-12-24 已 APPROVED public）


## 七、2026-12-10 真实发布与社区 PR 进展更新（可复核；历史记录，当前 2026-12-24 口径见文首「当前口径」）

> 以下第七、八节为 2026-12-20~21 历史快照，仅供追溯；当前 2026-12-24 状态见文首“当前口径”（23 条全部 APPROVED public；5 个 Plugin 公开 1.0.0、1.0.1 PENDING；社区 PR 1 合并+5 open；#336 当前 label 含 ci-failed 待复审）。

本节记录生态资产与社区贡献的最新真实状态，全部来自 EGO 浏览器实时登录态实际操作，不编造链接或回执。

### 1. 六类生态资产已真实提交到 Agentic Hub（历史记录：截至 2026-12-21 晚共 19 条记录，14 件已公开 APPROVED，另 5 条审核中不计入已上架；当前 2026-12-24：23 条全部 APPROVED public，见文首「当前口径」）

通过 EGO 内的 GitCode 会话完成 Agentic Hub OAuth 登录（未使用匿名发布、未在仓库保存任何凭证）。个人中心 `https://agentichub.openjiuwen.com/profile` 实测 **19 条记录（六类均有资产记录）**（2026-12-21 清理并第二批上传后再补 Plugin：原 5 条 + 第一批保留 8 件 + 第二批 5 件 + 第 6 类 Plugin 1 件）；**2026-12-21 公开 API 复核：14 件已公开 APPROVED（10 Skill + 4 SwarmSkill）**，另 2 个 MCP 连接器、1 专家、1 专家团、1 个 Plugin 共 5 条审核中（尚未公开/待审，不计入已上架；历史口径，截至 2026-12-24 已 APPROVED public）。**质量优先**：优先突出可复用通用资产（policy-doc-parser / policy-rule-dsl / openjiuwen-asset-lint / Plugin toolkit 工具），不把 19 当成绩堆标题：

| 资产 | 类型 | 版本 | asset_id / plugin_id | 状态 |
|---|---|---|---|---|
| 惠策通政策匹配 | Skill | v1.1.0（当代公开版） | `1c09526b10d24e899446635762f5350a` | **已公开上架**（2026-12-22 公开 API 复核 `latest_version=1.1.0` / `APPROVED` / `public`，装机 9） |
| huicetong-policy-revision-swarm | SwarmSkill | v1.0.0 | `576d6b6989a0445eaf0c1c468b21ad64` | **已公开上架**（2026-12-22 公开 API 复核 `APPROVED` / `public`，装机 8） |
| policy-compliance-document-gateway | MCP 连接器（agent-mcp） | v0.1.0 被驳回 / v0.2.0 已重新提交、当时审核中 | `c5ff6fb42a924d2f83b2e35e15f3991a` | v0.1.0 审核不通过（REJECTED，依赖用户环境的 python3）；v0.2.0 已按意见改为 uv run 启动并于 2026-12-20 重新提交，审核通过前不计入已上架（历史口径；截至 2026-12-24 已 APPROVED public） |
| 惠策通·政策申报核对专家 | 专家（agent-template） | v1.0.0 | `763e6f4a63de4679b2ac9899457ee7c9` | **审核中 · 公开**（2026-12-20 18:5x 提交；个人中心实读；公开接口 total=0，审核通过前不计入已上架）（历史提交记录；截至 2026-12-24 已 APPROVED public） |
| 惠策通·政策申报核对专家团 | 专家团（agent-group） | v1.0.0 | `f6a7dc14b0bf4598919996120b66c29c` | **审核中 · 公开**（2026-12-20 20:59 提交；个人中心实读；公开接口 total=0，审核通过前不计入已上架）（历史提交记录；截至 2026-12-24 已 APPROVED public） |
| 惠策通·政策条款工具包（huicetong-policy-toolkit） | Plugin（agent-plugin） | v1.0.0 | `2dc52b0f820d4fe0b188b52b98ef0cdd` | **审核中 · 公开**（2026-12-21 19:5x 提交；个人中心实读；公开接口 total=0，审核通过前不计入已上架）（历史提交记录；截至 2026-12-24 已 APPROVED public） |

合规 MCP 连接器 v0.1.0 通过 `POST /api/v1/plugins` 提交，HTTP 200，`publish_result=pending_moderation`；2026-12-20 登录个人中心实读为**审核不通过（REJECTED）**，驳回意见见第六节。已按意见修订为 v0.2.0 并于 2026-12-20 重新提交，**当时审核中，不写成已上架/已通过**（历史口径；截至 2026-12-24 已 APPROVED public）。政策匹配 Skill 公开上架回执：`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` → HTTP 200 / total=1 / `APPROVED` / `public`（`docs/ecosystem_external_evidence.txt`（由 `demo/verify_ecosystem_evidence.py` 现场复核重写））；政策修订 SwarmSkill 公开上架回执：`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=576d6b6989a0445eaf0c1c468b21ad64` → HTTP 200 / total=1 / `APPROVED` / `public`（`docs/ecosystem_external_evidence.txt`（由 `demo/verify_ecosystem_evidence.py` 现场复核重写））。

**状态更新（2026-12-10 19:35 CST，只读复核）**：`GET https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=1c09526b10d24e899446635762f5350a` HTTP 200 / `total=1` / `items=1`，`moderation_status=APPROVED`、`publish_result=publish_success`、`visibility=public`、`publisher_name=TurboBrz`、`latest_version=1.0.0`。即该 Skill **已在 Agentic Hub 公开上架、出现在公开列表中**。现场指标：装机 6、点赞 0、收藏 0、浏览 1（以 `docs/ecosystem_external_evidence.txt` 首行“复核时间”为准）。原始回执 `docs/ecosystem_external_evidence.txt`（由 `demo/verify_ecosystem_evidence.py` 现场复核重写）；公开详情页 https://agentichub.openjiuwen.com/profile/plugins/1c09526b10d24e899446635762f5350a。SwarmSkill 已于 20:35 CST 复核为已公开上架（见上）；合规 MCP 连接器 v0.1.0 已被驳回，v0.2.0 已于 2026-12-20 重新提交、当时审核中，不冒充已上架（历史口径；截至 2026-12-24 已 APPROVED public）。

### 2. CLA：GitCode 已签；GitHub skillhub PR 的 CLAassistant 已签（2026-12-21）

GitCode 贡献者许可协议已签（CLA 签署页实测「您已签署过这份贡献者许可协议」；PR #12151 中 openJiuwen-bot 自动评论「CLA 签署成功 / openJiuwen-cla/yes」，提交邮箱与签署邮箱一致）。GitHub `openJiuwen-ai/skillhub` 上 3 个 skillhub PR 的 CLAassistant 状态已于 2026-12-21 经 EGO 浏览器 GitHub 登录态完成签署（PR #364 / #365 / #378 的 CLAassistant 评论均更新为 signed；签署页实读已同意），不写成「未签」。

### 3. 已合并的社区 PR：#12151（修复社区既有 issue #3523，文档类改动）

- 链接：`https://gitcode.com/openJiuwen/jiuwenswarm/pull/12151`
- 标题：`docs(contributing): point GitHub contributors to GitHub entrypoints`
- 源分支：`TurboBrz/jiuwenswarm:docs/fix-github-contribution-links` → 目标：`openJiuwen/jiuwenswarm:develop`
- 内容：把英文贡献指南 `docs/en/Contributing.md` 的 6 处入口（Issue/Fork/PR/克隆/Releases/联系方式）从 GitCode 改指 GitHub 对应仓库，同时保留 GitCode 镜像入口；新 GitHub URL 实测 HTTP 200。
- PR body 含 `Fixes #3523`，关联 Issue #3523 已自动挂上；提交时 openJiuwen-bot 已添加 `AI-Reviewing`、`openJiuwen-cla/yes` 标签并触发 AI 检视（检视结论 PASS，流水线全绿）。
- 状态：**已合并（merged）**。已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。合并由维护者执行（自开 PR 不能自己合，"不允许合并自己创建的PR"为平台正常提示）。
- 操作证据：PR 修复 commit `38e5cd1`（提交脚本为本机临时文件，不入包；合并记录可在 GitCode PR #12151 核对）。
- 评审过程（如实记录）：2026-12-10 维护者 alan_cheng 留言指出 `docs/en/Contributing.md` 第 187 行把 Release Notes 的创建入口写反（中文贡献指南与 v0.2.9 / v0.2.10 实际流程均为先在 GitCode 创建、再同步 GitHub），建议保留 GitCode 创建步骤并补 GitHub 查阅链接；2026-12-11 维护者仍批准合并，该行按合并时内容进入 develop，后续可再提修正 PR。
### 4. 2026-12-20 下午：2 个 skillhub 修复 PR 与第 4 类资产（专家）

- **PR-1：发布类型切换保留表单**：GitCode `https://gitcode.com/openJiuwen/skillhub/pull/381`（GitHub 镜像 `https://github.com/openJiuwen-ai/skillhub/pull/364`），源分支 `TurboBrz/skillhub:fix/publish-keep-form-on-type-switch`，修复 issue #7828。首版 `0541a3e`（3 文件 +128/−14）；按 AI 评审的 2 个 P2（类型切换后 SKILL.md 标签同步覆盖、zip 识别竞态门禁无自愈）与 2 个 P3（类型切换残留 mismatch、状态机缺测试）提交修订 `17176dd`：zip 识别收敛为依赖 `[file, selectedType]` 的 effect 并加请求序号丢弃过期选择；类型切换清空关联 pluginId 时跳过下一次 SKILL.md 标签同步；切换同步清理 detectedType/typeMismatchError；新增 `shouldInspectAgentZip` 与回归用例。验证：`npx tsc --noEmit`、`node --test frontend/tests`（24 项）、`npm run build`、jsdom 真实 `PublishForm` 25 项行为检查全过；CI 静态检查/禁用词/防投毒/开源合规/ruff 均 SUCCESS；状态 open、待审，不写成已合并。
- **PR-2：服务端重复角色 id 校验**：GitCode `https://gitcode.com/openJiuwen/skillhub/pull/382`（GitHub 镜像 `https://github.com/openJiuwen-ai/skillhub/pull/365`），源分支 `TurboBrz/skillhub:fix/skill-frontmatter-duplicate-role-ids`，修复 skillhub #328 / #357（SwarmSkill `team-skill`/`swarm-skill` 重复角色 id 服务端放行、CLI 拒绝）。提交 `724d7cc`（2 文件）：`validate_skill_frontmatter` 对每个有效 `id` 去首尾空格后查重，重复时抛 `invalid_skill_md` 并给出两处索引（与 CLI `_collect_teamskill_role_errors` 对齐：大小写敏感）；新增 `test_skill_frontmatter_roles.py` 9 项参数化测试。验证：`pytest plugins_market/tests/test_skill_frontmatter_roles.py` 9 passed；`ruff check` 通过；复现矩阵两端一致；bot 代码审查「未发现问题」+ CI 全 SUCCESS；状态 open、待审，不写成已合并。
- **PR-3：平台注入占位符不被误判为凭据**：GitCode `https://gitcode.com/openJiuwen/skillhub/pull/387`，源分支 `TurboBrz/skillhub:fix/mcp-builtin-entrypoint-placeholder`，修复 skillhub #329 / GitHub 镜像 #358（`${MCP_PACKAGE_ENTRYPOINT}` 为运行时注入的入口占位符，却被 `validate_agent_mcp_layout` 要求提供 token-schema）。首版按名字白名单豁免；AI 审查指出 P2 后修订为 `70a8ae9`：仅当 stdio-mcp 且 `manifest.integration.entrypoint` 已声明为安全相对路径并存在于包内成员，且 `${MCP_PACKAGE_ENTRYPOINT}` 仅出现在首个 stdio server 的 args 且恰好 1 次时才豁免；env/headers/url/command、cli 类型、重复出现均保持要求 token-schema。回归测试重写为 12 项（另去重 mvp 测试），相关两测试文件 53 passed；状态 open、待审。
- **第 4 类资产（专家）**：Agentic Hub 提交 `huicetong-policy-advisor`（「惠策通·政策申报核对专家」）v1.0.0，`package_type=agent_template`，plugin_id `763e6f4a63de4679b2ac9899457ee7c9`；内容为政策申报前核对 persona（收集画像 → 调 `huicetong-policy-matcher` Skill 三值判定 → 逐条原文锚点 → 金额口径分开 → 列待补 → 边界声明，禁止编造与承诺）；官方 `agentichub validate` 输出 `Plugin validation passed.`、`agentichub pack` 产物 `huicetong-policy-advisor-1.0.0.zip`；网页提交回执「成功上传，已进入审核」，个人中心实读「审核中 · 公开」，公开接口 total=0（审核通过前不计入已上架）（历史提交记录；截至 2026-12-24 已 APPROVED public）。


**PR 状态复核（2026-12-21 晚）**：3 个 skillhub PR 均 open、待审、尚未合并；GitHub 侧 CLAassistant **均已签**；`!381`/#364 已按 AI 审查修订到 `17176dd`（两项 P2：zip 识别收敛为 `[file, selectedType]` effect + 请求序号、清 pluginId 时跳过 SKILL.md 标签同步；静态检查 SUCCESS）；`!382`/#365 AI 审查未发现问题；`!387`/#378 已按 P2 修订到 `70a8ae9`（豁免收窄 + 12 项回归，53 passed）。

### 5. 2026-12-20 晚：第 5 类资产（专家团）

- **第 5 类资产（专家团）**：Agentic Hub 提交 `huicetong-policy-team`（「惠策通·政策申报核对专家团」）v1.0.0，`package_type=agent_group`，plugin_id `f6a7dc14b0bf4598919996120b66c29c`；4 个角色 `policy-scout / eligibility-analyst / material-drafter / compliance-reviewer`，配套 `huicetong-policy-matcher` Skill，`instruction` 明确四角色顺序协作、缺字段追问、不编造/不承诺/不代提交；官方 `agentichub validate` 输出 `Plugin validation passed.`、`agentichub pack` 产物 `huicetong-policy-team-1.0.0.zip`（sha256 `7f9df36b917880a3cd83a908bf6e2b3d1d2b1bd77fb48b44fdd49b780096c145`）；网页提交回执「成功上传，已进入审核」，个人中心实读「审核中 · 公开」，公开接口 total=0（审核通过前不计入已上架）（历史提交记录；截至 2026-12-24 已 APPROVED public）。

### 6. 2026-12-21：第一批新增 8 件代码型资产并清理 10 件人设型候选（第一批后 13 条，第二批后 18 条，补 Plugin 后 19 条；历史口径，截至 2026-12-24 已 APPROVED public）

按用户要求由 AtomCode 批量生成候选、我方逐个验收后提交 18 件；随后按“质量优先、不凑数量”清理掉 10 件只有人设说明、无代码与自测的候选（8 专家 + 2 专家团），保留 8 件代码型资产（6 Skill + 2 SwarmSkill）。保留的 8 件均通过 `agentichub validate`（`Plugin validation passed.`）且自带 selftest 通过；个人中心当时实读共 13 条记录（当批后；五类：7 Skill / 3 SwarmSkill / 1 MCP 连接器 / 1 专家 / 1 专家团；第二批后现为 18 条，见第 7 节）。

- **6 个 Skill**：`huicetong-policy-article-lookup`（`efcc5c0f70cf40bf8ad316a19fc2a24d`）、`huicetong-enterprise-profile-extractor`（`b4902a95f85d40be932e8fa5f6d6fdf2`）、`huicetong-material-checklist`（`05c7d69081fa4fa1b2e3ba22a3ad00a0`）、`huicetong-policy-change-diff`（`046af871c5424712a6c79f3a99075886`）、`huicetong-policy-citation-auditor`（`f42da7b72ab6416d81b4d91ec017385e`）、`huicetong-tax-incentive-calculator`（`d393b2bd21ff415ca53c3de5fa42a6bd`）。
- **2 个 SwarmSkill**：`huicetong-policy-application-swarm`（`1f47229640064ef2a822a210d611903f`）、`huicetong-tax-risk-review-swarm`（`335eeb7623714f0ab2188e670a9478a6`）。
- 已删除的 10 件人设型候选（仅 README / plugin.yaml，无代码、无自测，不作为有效生态贡献凑数）：8 专家 `huicetong-application-material-coach`、`huicetong-park-policy-desk`、`huicetong-policy-answer-auditor`、`huicetong-rd-super-deduction-advisor`、`huicetong-six-taxes-two-fees-advisor`、`huicetong-small-profit-tax-advisor`、`huicetong-specialized-sme-advisor`、`huicetong-vat-small-scale-advisor`，以及 2 专家团 `huicetong-application-material-team`、`huicetong-tax-incentive-review-team`。
### 7. 2026-12-21 第二批：5 件通用代码型资产（历史记录：Hub 当时共 18 条记录）

第二批由 AtomCode 生成候选、我方逐个 `agentichub validate` + selftest 验收后经 ego 浏览器上传；5 件全部为纯 Python 标准库、离线可跑、自带可失败测试（合计 231 项断言），通过 `Plugin validation passed.`：
- **3 个 Skill**：`gov-policy-doc-parser`（`2ba86285b6dd47af8b4eb27dbae2978b`，政策 TXT/MD/HTML → 0 基行锚点语料，39 项自测）、`policy-rule-dsl`（`26379412217b4f96b3b2bdc781bbba73`，可移植资格规则 DSL + 三值求值 + 安全金额公式，81 项）、`openjiuwen-asset-lint`（`47882bd0405442fcaad2222bb228ce39`，Agentic Hub/JiuwenSwarm 资产发布前离线检查器，29 项）。
- **1 个 SwarmSkill**：`policy-evidence-review-swarm`（`7b971536663c44b88f83c4eb2615bd49`，四角色政策引用与结论复核，LCS 断章取义检测等 42 项测试）。
- **1 个 MCP 连接器**：`gov-policy-rulebook-mcp`（`ce117b410c74429f8dfce64204663a7f`，stdio JSON-RPC 四工具：规则求值 / 条款列表 / 引用校验 / 文本差异，40 项协议+单元测试；与既有 `policy-compliance-document-gateway` 互补）。
- 摘要：第二批后 Hub 个人中心实读共 18 条记录、五类 = 10 Skill / 4 SwarmSkill / 2 MCP 连接器 / 1 专家 / 1 专家团；**2026-12-21 公开 API 复核 14 件已公开 APPROVED（10 Skill + 4 SwarmSkill）**，另 4 条（2 MCP + 1 专家 + 1 专家团）尚未公开/待审；存证更新为 `docs/ecosystem_new_assets_20261221.json`（`new_assets` 第一批 8、`batch2_assets` 第二批 5、`removed_assets` 10）、`docs/hub_profile_18_20261221.png`（个人中心「共 18 条记录」截图）。第 8 节 Plugin 上传后更新为 19 条记录 / 六类 / 5 条待审（历史口径，截至 2026-12-24 已 APPROVED public）。

### 8. 2026-12-21 晚：第 6 类 Plugin 资产 `huicetong-policy-toolkit`（历史记录：Hub 当时共 19 条记录，六类均有资产记录）

- **补第 6 类（Plugin / agent-plugin）**：`huicetong-policy-toolkit`（「惠策通·政策条款工具包」）v1.0.0，`package_type=plugin`，`runtime.type=agent-plugin`，plugin_id `2dc52b0f820d4fe0b188b52b98ef0cdd`。
- **4 个真实工具（纯 Python 标准库、离线）**：`PolicyClauseSearchTool`（153 条条款检索）、`EnterpriseProfileExtractTool`（企业画像抽取，否定词不误判）、`TaxIncentiveCalcTool`（税费优惠口径测算，缺字段不编造金额）、`CitationAuditTool`（引用审计，无依据句标出）；每个工具类提供 `run(payload)` 与 stdin/stdout JSON CLI，含 22 项 unittest 全过（`agentichub validate` → `{"ok": true, "runtime_type": "agent-plugin", "errors": [], "warnings": []}`；`agentichub pack` 成功）。
- **包与校验**：zip `demo/ecosystem/dist/huicetong-policy-toolkit-1.0.0.zip`，38,367 B，sha256 `8e8c8833f45aae634234a6a5054f933c9130e98a709754c031e212b00f580d2f`；源码 `demo/ecosystem/plugins/huicetong-policy-toolkit/`。
- **上传回执（EGO 浏览器，2026-12-21）**：个人中心实读「惠策通·政策条款工具包 v1.0.0 · 审核中 · 公开」，共 **19 条记录**（历史口径，截至 2026-12-24 已 APPROVED public）；六类 = 10 Skill / 4 SwarmSkill / 1 Plugin / 2 MCP 连接器 / 1 专家 / 1 专家团；回执原文「「huicetong-policy-toolkit」v1.0.0 成功上传，已进入审核……（plugin_id：2dc52b0f820d4fe0b188b52b98ef0cdd）」。存证 `docs/ecosystem_plugin_upload_20261221.txt`。
- **边界**：当时 Plugin 仍为审核中·公开，公开 API total=0，审核通过前不计入已上架；14 件已公开 APPROVED（10 Skill + 4 SwarmSkill）口径不变（历史口径；截至 2026-12-24 已 APPROVED public）。

## v21.36 复核快照（2026-12-22；历史记录）

- 公开 API `publisher_name=TurboBrz`：14 件 APPROVED（10 Skill + 4 SwarmSkill）；安装量 `huicetong-policy-matcher`=9、`huicetong-policy-revision-swarm`=8，其余 12 件为 2–3，合计约 44；5 条审核中不计入（以实时 API 为准；历史口径，截至 2026-12-24 已 APPROVED public）。
- 社区 PR 状态不变：1 个文档 PR 已合并（jiuwenswarm GitCode !12151 ↔ GitHub #15048，2026-12-11，1 file +7/-7）+ 5 个修复 PR open 待审（skillhub #364/#365/#378/#383 + agent-security #336；当时 CLA 已签；当前 #336 label 含 ci-failed 待复审（不写 CI 绿/CI SUCCESS）；#336 静态检查/UT SUCCESS、原 AI 审查曾未发现问题（head `9f2a0d1` P1 已修，复审待跑）、审查人已指派）。
- 1 组 issue（GitCode #7828 / GitHub #14498）ACCEPTED、仍开放。
- 严格边界（历史记录口径）：open PR 不写成已合并；当时 5 条审核中 Hub 资产不计入已上架（当前 2026-12-24：23 条全部 APPROVED public，见文首「当前口径」）。

## v21.37 快照（2026-12-22；历史记录）

- `#336 / !247`：按 P1 审查意见修复“未指定 IPv4 例外”不一致（`0.0.0.0/8` 保持 `address_not_allowed`，不再受 `allow_private_network` 豁免）；head `9f2a0d1`，测试 57 passed / netguard 673 passed（10 项既有环境失败与基线一致），当时 CI `ci-successful`，CLA 已签；原 AI 审查曾未发现问题，待复审；open 不写合并（历史快照；当前 #336 label 含 ci-failed 待复审，不写 CI 绿/CI SUCCESS）。
- `#383 / !390`、`#364`、`#365`、`#378` 当时仍 open 待审；GitHub/GitCode 暂无人工回复（仅有 bot/CLA/机器人同步）；`#383` P2 审查意见（旧 head `37dc4a7`）已在 `53bc056` 修复（无归属/缺失记录按失活），无需再改。
- （历史记录口径）Hub 公开 API 当时仍为 14 件 APPROVED（安装量合计约 44、头部 9/8）；5 条审核中资产当时未公开、不计入已上架（当前 2026-12-24：23 条全部 APPROVED public，见文首「当前口径」）。

## 附录：历史快照（2026-12-20~21，不反映当前状态）

> 以下为 2026-12-21 时点的旧版「一句话结论」详情，仅作追溯；当前 2026-12-24 口径见文首「当前口径」与「当前一句话结论」。其中「19 条/14 件/5 审核中/CI 绿」等数字均为当时记录，不反映当前状态（当前：23 条全部 APPROVED public、5 插件 1.0.0/1.0.1、#336 label 含 ci-failed 待复审）。

惠策通把四个业务智能体包装成 **openJiuwen 官方 WorkflowComponent**，用官方 `Workflow + Runner` 编排执行（生态**使用**）；同时原创发布 Skill `huicetong-policy-matcher` 与 SwarmSkill `huicetong-policy-revision-swarm` 到 openJiuwen Agentic Hub（均已公开上架），并向 `openJiuwen/jiuwenswarm` 社区就既有 issue #3523 提交文档修复 PR #12151（回应既有 issue #3523，非本队提出；1 file +7/-7），已于 2026-12-11 20:39 CST 由维护者 openJiuwen-bot 合并进 develop（GitCode API 实测 `state=merged`、`merged_at=2026-12-11T20:39:05+08:00`；GitHub 镜像 PR #15048 同日合并）。该 issue 已受理，截至 2026-12-19 仍开放。（生态**贡献**）；2026-12-20 提交 2 个社区修复 PR：GitCode `openJiuwen/skillhub!381` / GitHub `openJiuwen-ai/skillhub#364`（修复 #7828，首版 0541a3e、评审修订 17176dd，open、待审）与 GitCode `openJiuwen/skillhub!382` / GitHub `openJiuwen-ai/skillhub#365`（服务端重复角色 id 校验，bot 审查未发现问题，open、待审）；同日提交第 4 类资产「专家」`huicetong-policy-advisor` v1.0.0 与第 5 类资产「专家团」`huicetong-policy-team` v1.0.0（均审核中；历史提交记录；截至 2026-12-24 已 APPROVED public）；2026-12-21 新增 14 件代码型资产（第一批 6 Skill / 2 SwarmSkill + 第二批 3 Skill / 1 SwarmSkill / 1 MCP 连接器 + 第 6 类 Plugin `huicetong-policy-toolkit`，均通过 validate 与自测；历史提交记录，截至 2026-12-24 已 APPROVED public）；同批 10 件仅人设无代码候选已从 Hub 删除，不凑数量；另提交第 3 个 skillhub 修复 PR !387（待审）与 agent-security 高影响安全修复 !247/#336（Fixes #168 fetch 类工具 SSRF 内网/回环 IP 字面量放行，57 项回归，open 待审）；Hub 个人中心共 **19 条记录（仅清单事实，六类：10 Skill / 4 SwarmSkill / 1 Plugin / 2 MCP 连接器 / 1 专家 / 1 专家团；2026-12-21 历史记录）**，其中 **14 件已公开 APPROVED（10 Skill + 4 SwarmSkill）**、**5 条审核中不计入已上架**（2 MCP、1 专家、1 专家团、1 Plugin；历史口径；截至 2026-12-24 已 APPROVED public）；平台在无人点名时自主调用过该 Skill。**质量优先口径**：主打 1 个已合并文档 PR（jiuwenswarm#12151）+ 5 个修复 PR 在审（!381/#364 `17176dd`、!382/#365 `724d7cc`、!387/#378 `70a8ae9`、!390/#383 修 playground 路径规范化绕过 #286 与验活异常释放全量会话 #285，23 项本地测试；另 agent-security !247/#336 修 fetch 类工具 SSRF 内网/回环 IP 字面量放行 #168，57 项回归，静态检查/UT SUCCESS、CLA 已签；原 AI 审查曾「未发现问题」，P1（未指定 IPv4 例外）已修并推 `9f2a0d1`（CI 绿、AI 复审待跑；历史记录口径；当前 #336 label 含 ci-failed 待复审）、审查人已指派、open 待审），优先突出可复用通用资产（policy-doc-parser / policy-rule-dsl / openjiuwen-asset-lint / Plugin toolkit 工具），不把 19 当成绩堆标题；issue：GitHub #14498 open（`status/ACCEPTED`/`priority/major` 为 collaboration-bot 机器人标签）、GitCode #7828 open（仅 `sig/jiuwenswarm`）。
