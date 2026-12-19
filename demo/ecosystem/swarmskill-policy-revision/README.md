# 惠策通 · 政策修订影响评估专家团（SwarmSkill）

> 资产类型：SwarmSkill（多智能体协作形态）　|　领域：政策/合规　|　日期：2026-12-10
> 由单 Skill `huicetong-contrast-auditor` 升级而来：从"一个 Agent 做 diff"升级为"一个团队做完整影响评估"。
> 2026-12-19 实测：全站 SwarmSkill 848 个，「合规与法律」类共 140 件、其中 SwarmSkill 35 件；本资产带真实政策快照契约与可运行内核，非换皮（在 Hub 上目前归「生活与健康」类目）。

## 一句话

把"政策修订后影响面评估"沉淀为五角色协作 SOP：采集者对齐条款 → 差异计算者精确到数字日期 → 影响评估者打标签出待办 → 风险复核者独立把关 → 协调者整合报告。每个环节可独立运行，也可整团编排。

## 解决什么场景

政策一年一发、一年一修。企业真正的痛点不是"现在文件写了什么"，而是"跟上一次比改了什么、改到我头上没有、材料要不要改"。单 Agent 做这件事容易：漏条款、把日期里的数字当数值变化、给出无法回查的结论。本 SwarmSkill 用角色分工 + 质量门控解决这三类错误。

## 角色与分工（5 角色）

| 角色 | 职责 | 质量门控 |
|---|---|---|
| coordinator | 调度、门控、报告整合 | 每步校验输出；不直接解析条款 |
| collector | 解析快照、补全 clause_id、对齐 | 缺编号按行号生成并标注 |
| differ | 数值/日期差异计算 | 未变条款零输出；日期去噪 |
| impact-analyst | 标签、严重度、待办 | 待办只来源于 high 条款 |
| risk-reviewer | 独立复核高影响条款 | 只提意见，不修改他人结果 |

## 文件结构（官方五件套 + 可运行内核）

```
huicetong-policy-revision-swarm/
├── SKILL.md              # 团队入口（官方 frontmatter 规范）
├── workflow.md           # Mermaid 流程图 + 步骤协议 + 验收标准
├── bind.md               # 资源约束 / 行为约束 / 失败降级
├── dependencies.yaml     # 外部依赖声明（skills + tools 两段齐全）
├── roles/               # 5 个角色定义（各含 Inline Persona）
│   ├── coordinator.md
│   ├── collector.md
│   ├── differ.md
│   ├── impact-analyst.md
│   └── risk-reviewer.md
├── policy_core.py        # 协作内核：4 个角色函数 + run_swarm 编排器（纯标准库）
├── swarm.py             # 可独立运行入口 + 内置 --check 自测
├── examples/            # 2024/2026 两版税政快照（示例数据）
├── templates/            # 人读报告模板
└── tests/test_swarm.py  # 49 条离线断言
```

## 可独立运行（不依赖任何平台）

```bash
# JSON 报告（stdout）+ 执行摘要（stderr）
python swarm.py --old examples/snapshot_2024.json --new examples/snapshot_2026.json

# 人读 Markdown 摘要
python swarm.py --old examples/snapshot_2024.json --new examples/snapshot_2026.json --format md

# 降级模式：跳过复核环节（bind.md 规则）
python swarm.py --old 旧.json --new 新.json --no-review

# 内置离线自测
python swarm.py --check

# 完整断言套件（49 条）
python tests/test_swarm.py
```

实测输出（示例对）：差异 4 条（修改 2 / 新增 1 / 删除 1），high 2 条，待办 2 项，复核确认 2 条——全部可回指 `doc_id#clause_id` 锚点。

## 平台内接入（jiuwenSwarm）

`policy_core.py` 的四个角色函数即四个 Agent 的工具实现映射；`run_swarm()` 是平台外编排器等价物。平台内运行时按 `workflow.md` 分派，每个角色的 `roles/*.md` 里 `## Inline Persona for Teammate` 可直接粘贴进分派提示词。`dependencies.yaml` 声明可选依赖 `huicetong-contrast-auditor`（单 Skill 内核加速 differ 环节），缺失不影响运行。

## 复用卡片

- **场景**：任何"两个版本的结构化文档比对 + 影响评估"——不限税政：补贴目录修订、环保标准升级、行业准入调整、内部制度换版。
- **输入契约**：版本化条款快照 JSON（`version` + `docs[].clauses[].clause_id/text`）。任何能切成带编号条款的文本都能进。
- **输出契约**：差异清单 + 严重度 + 锚点待办 + 复核意见，JSON 可被程序消费，Markdown 可被人读。
- **依赖**：Python 3.10+，零第三方包。
- **被谁复用**：① 申报类 Agent 的"政策监测"中间环节；② 园区服务商的新规影响简报流水线；③ 企业合规自查工作流第二环（第一环发现新文件）。

## 与单 Skill 的关系（不重复建设）

`huicetong-contrast-auditor`（独立样例，未发布到 Agentic Hub）回答"政策改了什么"；本 SwarmSkill 回答"改到我头上没有、谁该做什么"。两者共享条款对齐契约，可独立安装、可串联：单 Skill 快速 diff → SwarmSkill 完整影响评估。升级而非并列，避免同质化。

## 自检结果（2026-12-10 实测）

- `python tests/test_swarm.py` → PASS=49 FAIL=0，退出码 0
- `python swarm.py --check` → 10 项全部 OK
- `--format md` / `--no-review` 降级链路均实测通过

## 发布指引

1. `agentichub init --type swarmskill huicetong-policy-revision-swarm` 起脚手架（或直接按本目录结构上传）；
2. 入口 `https://swarmskills.openjiuwen.com/`，GitCode/GitHub 登录发布；
3. 发布描述建议引用本 README 的"一句话 + 复用卡片"两节；
4. 过审后把详情页 URL 回填到 `ecosystem_report.md` 的贡献栏。