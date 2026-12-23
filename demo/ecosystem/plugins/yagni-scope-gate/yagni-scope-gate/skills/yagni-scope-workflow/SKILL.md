---
name: yagni-scope-workflow
description: 范围契约·YAGNI 门禁工作流：开工前用 scope_contract_build 从需求/验收标准建 R1..Rn 条款契约与非目标；实现后用 scope_diff_audit 审计 git diff 是否范围膨胀；PR/回复前检查 findings。当用户提到"范围契约""YAGNI""范围膨胀""越界检查""需求授权""scope gate""这个改动有没有需求依据""帮我看看有没有多做"时使用本技能。
---

# 范围契约·YAGNI 门禁工作流

## 目标

防止编码智能体过度工程/范围膨胀：把"这个改动有没有需求条款授权？"变成可复核的确定性流程。

- 核心目标：每个可枚举的外部扩张面（新增依赖/路由/CLI 参数/环境变量/公开符号/越出 allowed_paths/违反非目标）都必须有需求条款授权。
- 关键成功条件：审计结论为 PASS，或 OUT 项已删除/拆分/经人工确认扩范围。

## 强制流程

1. **开工前建契约**：调用 `scope_contract_build`，把需求/验收标准原文传入 `requirement_text`，显式非目标传入 `non_goals`，允许变更的路径传入 `allowed_paths`。得到 `contract`（含 R1..Rn 条款、非目标、`contract_hash`）。
2. **实现后审计 diff**：把 `git diff`（或等价 unified diff）交给 `scope_diff_audit`，传入上一步的 `contract`（或 `requirement_text` 现场建契约）。
3. **处理结论**：
   - 有 **OUT_OF_SCOPE**：必须删除越界改动、拆成单独变更，或让人工确认扩范围后才继续。不得绕过。
   - **UNRESOLVED**：只能标注"范围未确认"并请人看，不得当通过。
   - **PASS** 才表示在已识别扩张面上有依据。
   - **NEUTRAL**：仅格式/注释变化，无需处理。
4. **提交/回复前检查 findings**：逐条核对 OUT 项的 `anchor`/`reason`/`fix_hint`，确认已处理或在回复中明示。

## 明确边界

- 不评代码质量/安全/性能/测试覆盖——那是 `coding-guard`/`pr-quality-check`/`dev-reviewer` 的职责。
- 不自动改文件，不建议合并与否，不改代码。
- 不保证覆盖所有越界：只支持 unified diff 与已列启发式（依赖清单/路由装饰器/CLI flag/大写环境变量/Python 顶层 def·class 与 JS·Go 导出符号/非目标关键词）。
- 内部 helper/常量/普通测试/格式化不因未逐字列出而被误判越界。
- 不列"需求内实现默认了哪些未声明前提/边界假设"——那是 `fresh-eyes-assumption-audit` 的职责；本插件只判"变更是否超出本次需求授权"。
- 不要把它当作 `dev-reviewer`/`coding-guard` 的替代。

## 示例问法

- "开工前帮我从这份需求建范围契约：\<需求原文\>"
- "写完代码了，审计这份 git diff 有没有超出需求授权：\<diff\>"
- "这个 PR 的改动有没有需求条款依据？帮我跑一下范围门禁。"
- "检查一下这次改动是否范围膨胀，有没有多做需求外的东西。"

## 结论示例

- **正常**：需求"添加 /health 健康检查端点" + 路由 diff -> `PASS`（路由片段 health 命中 R1）。
- **越界**：需求"添加 /health 健康检查端点" + requirements.txt 新增 `requests` -> `OUT_OF_SCOPE / NEW_DEPENDENCY`（包名未出现在任何条款）。
- **中性/边界**：仅缩进/注释格式化 -> `NEUTRAL`；无匹配的普通内部改动 -> `UNRESOLVED`（只记录不拦截，请人工确认）。