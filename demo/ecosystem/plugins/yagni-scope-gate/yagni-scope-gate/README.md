# yagni-scope-gate（范围契约·YAGNI 门禁）

> 防止编码智能体过度工程/范围膨胀：只回答一个问题——**这个改动有没有需求条款授权？**

- 插件 id：`yagni-scope-gate`
- 版本：`1.0.1`
- 作者：惠策通团队
- 运行时：`agent-plugin`（openjiuwen SDK）
- 依赖：仅 Python 标准库 + 宿主 openjiuwen SDK；离线、确定性、无网络、无第三方包

## 它做什么

输入「需求文本 + unified diff」，输出「需求条款 ↔ 变更」映射。只把**没有需求授权的可枚举外部扩张面**判为 `OUT_OF_SCOPE`：

| 扩张面 | 规则 |
| --- | --- |
| 文件越出 `allowed_paths` | `ALLOWED_PATH_VIOLATION` |
| 依赖清单新增包（requirements*.txt / package.json） | `NEW_DEPENDENCY` |
| 新增路由/端点（Flask/FastAPI 装饰器、Express） | `ROUTE_ADDED` |
| 新增 CLI 参数（add_argument/click/typer） | `CLI_FLAG_ADDED` |
| 新增大写环境变量/配置键（os.environ/getenv/process.env） | `CONFIG_KEY_ADDED` |
| 新增公开符号（Python 顶层 def/class、JS/TS export、Go 大写导出） | `PUBLIC_SYMBOL_ADDED` |
| 命中显式非目标 | `NON_GOAL_VIOLATION` |

结论优先级：`OUT_OF_SCOPE` > `UNRESOLVED` > `PASS` > `NEUTRAL`。

## 它不做什么（与相邻插件的边界）

- **不评**代码质量/安全/性能/测试覆盖——那是 `coding-guard` / `pr-quality-check` 的职责。
- **不先写规格**、不管需求变更契约——那是 `spec-driven-dev` / `intent-contract` 的职责。
- **不在完整上下文里评审**——那是 `dev-reviewer` 的职责。
- **不列"需求内实现默认了哪些未声明前提/边界假设"**——那是 `fresh-eyes-assumption-audit` 的职责。本插件只判"变更是否超出本次需求授权"：合理实现细节（内部 helper/常量/普通测试/格式化）不因未逐字列出而判越界。
- 不建议合并与否，不改代码，不自动修改任何文件。

## 组件

| 组件 | 文件 | 说明 |
| --- | --- | --- |
| Tool 1 | `tools/scope_contract_build.py` | 需求文本 -> R1..Rn 条款契约（`contract_hash` 确定性） |
| Tool 2 | `tools/scope_diff_audit.py` | unified diff 逐 hunk 审计，输出 verdict/findings/coverage/markdown_report |
| Rail | `rails/scope_yagni_rail.py` | AFTER_MODEL_CALL 钩子：审计模型输出中的 ```diff/```patch 块，仅 strict 且 OUT 时 `request_force_finish` 拦截整段回复 |
| Skill | `skills/yagni-scope-workflow/SKILL.md` | 开工建契约 -> 审 diff -> 处理结论 -> 提交前检查 的强制流程 |
| Core | `lib/scope_gate_core.py` | 共享纯逻辑（Tool 与 Rail 复用同一 `extract_contract`/`audit_scope`） |

## 推荐工作流

1. 开工前：`scope_contract_build(requirement_text, non_goals?, allowed_paths?)` 建立范围基线。
2. 实现后：`scope_diff_audit(diff, contract)` 审计。
3. 有 OUT：删除越界改动 / 拆分单独变更 / 人工确认扩范围；UNRESOLVED：标注"范围未确认"请人看，不得当通过。
4. Rail 在 strict 模式下会在模型回复含未授权扩张 diff 时直接拦截整段回复并给出违规清单。

## 已知限制

- 启发式而非语义证明：只覆盖已列出的可枚举扩张面，不保证捕获所有越界。
- Python 优先；JS/TS/Go 仅基础支持（export function/class、app.get 路由、大写 func/type）。
- 依赖检测只认依赖清单文件，不在普通代码文件里猜依赖。
- 测试路径（tests/、test_*.py、*.spec.*、*.test.*）不触发规则 3-8 的 OUT。
- 不评质量/安全，不替代人工评审。

## 运行

```bash
# 验证与测试（宿主 SDK 环境）
agentichub validate <root> --json
python -m unittest discover -s yagni-scope-gate/tests -v
```

包内运行只依赖相对定位，不引用任何本机绝对路径。

## 已知限制（补充）

- 只解析 unified diff；重命名/二进制 diff、非标准依赖声明位置（如 setup.py 列表）不在白名单覆盖内，可能漏判或落到 UNRESOLVED。
- Rail 取需求时优先用 `ctx.extra["scope_contract"]`，否则取最近一条有实质内容的 user 消息；多轮分散需求或只回复“继续”时可能只覆盖最近一条，必要时请显式传入契约或把完整需求放在同一消息。
- Rail 只识别 ```diff / ```patch 围栏；其他语言标记或工具调用参数里的 patch 不会触发。
- `allowed_paths` 与 diff 路径会规范化（`./`、反斜杠、重复斜杠）；但不会解析 `..` 语义。
- strict 模式下内部审计异常采用 fail-closed（宁可误拦不可漏放）。
