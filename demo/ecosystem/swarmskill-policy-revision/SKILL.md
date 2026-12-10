---
name: huicetong-policy-revision-swarm
version: 1.0.0
author: huicetong-team
description: |
  惠策通政策修订影响评估专家团，由采集者、比对者、影响评估者与风险复核者协作完成新旧政策快照的差异审计。
  Use when 需要评估政策修订影响、输出高影响条款与申报待办。
  Do NOT use for 单一企业资格匹配或单版本政策查询。
kind: swarm-skill
roles:
  - id: coordinator
    kind: ai_agent
    purpose: 接收任务、调度角色、整合意见并输出最终报告
    skills: []
    tools: []
  - id: collector
    kind: ai_agent
    purpose: 解析新旧政策快照并对齐条款
    skills: []
    tools: []
  - id: differ
    kind: ai_agent
    purpose: 计算条款级数值与日期差异
    skills: []
    tools: []
  - id: impact-analyst
    kind: ai_agent
    purpose: 评估差异影响面并生成待办动作
    skills: []
    tools: []
  - id: risk-reviewer
    kind: ai_agent
    purpose: 独立复核高影响条款与待办清单
    skills: []
    tools: []
---

# 惠策通 · 政策修订影响评估专家团

本 SwarmSkill 把“政策修订后影响面评估”从单 Agent 任务升级为多角色协作流水线。
每个角色负责一个明确的认知环节：采集、比对、影响评估、风险复核。
coordinator 负责调度、质量门控和最终报告整合。

## Workflow

0. **预检：检查依赖** — 读取 `dependencies.yaml` 并验证。报告缺失项。
1. **coordinator 接收任务** — 确认输入快照完整、版本可读。
2. **collector 采集与对齐** — 解析两份快照，按 `clause_id` 建立条款映射。
3. **differ 并行比对** — 对映射后的条款计算新增/删除/修改及数值日期变化。
4. **impact-analyst 评估影响** — 打标签、分级严重度、推导申报待办。
5. **risk-reviewer 复核** — 独立检查高影响条款和待办是否遗漏或误判。
6. **coordinator 输出报告** — 合并角色意见，输出结构化 JSON 与 Markdown 摘要。

## Roles

| id | Purpose | When dispatched | Input | Key dependencies | Role file |
|---|---|---|---|---|---|
| coordinator | 调度、门控、整合 | 每次运行 | 用户任务与两份快照 | — | `roles/coordinator.md` |
| collector | 解析、对齐条款 | 每次运行 | 新旧快照 JSON | — | `roles/collector.md` |
| differ | 计算条款差异 | 每次运行（可并行） | 对齐后的条款对 | — | `roles/differ.md` |
| impact-analyst | 影响面与待办 | 每次运行 | 差异清单 | — | `roles/impact-analyst.md` |
| risk-reviewer | 独立复核 | 每次运行 | 差异清单 + 影响报告 | — | `roles/risk-reviewer.md` |

> 在分派每个队友之前，读取对应角色文件并提取 `## Inline Persona for Teammate` 部分，直接粘贴到分派提示词中。

## Files

| File | What it contains | When to read |
|------|------------------|-------------|
| `workflow.md` | Mermaid 流程图、步骤协议、质量门控、最终报告格式 | 首次分派前 |
| `bind.md` | 资源限制、行为约束、失败处理和降级规则 | 遇到限制或异常时 |
| `roles/*.md` | 每个角色的身份、成功标准、输出格式、Inline Persona | 分派每个队友前 |
| `dependencies.yaml` | 外部技能和工具依赖 | 启动时 |
| `policy_core.py` | 可复用的政策差异计算内核（纯标准库） | 需要程序化验证时 |
| `swarm.py` | 离线独立运行入口，模拟完整协作流程 | 本地自测或无平台环境时 |
| `examples/` | 输入快照与期望输出 | 演示和回归测试 |
| `templates/` | Markdown 报告模板 | 生成人读摘要时 |

## 适用场景

- 政策发布/修订后，政府/园区/财税服务机构快速出影响面简报；
- 企业自查：判断申报材料、适用门槛、申报窗口是否需调整；
- 智能体工作流：政策监测链路中“发现新文件 → 差异审计 → 企业匹配”的中间环节。

## 与单 Skill 的关系

`huicetong-contrast-auditor`（单 Skill）解决“两个快照差异是什么”；
本 SwarmSkill 解决“这个差异对企业意味着什么、谁该做什么”。
二者可独立安装，也可组合：单 Skill 做快速 diff，SwarmSkill 做完整影响评估。