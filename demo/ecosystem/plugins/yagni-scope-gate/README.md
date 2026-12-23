# yagni-scope-gate — 范围契约·YAGNI 门禁

> AgenticHub 原生插件：防止编码智能体过度工程/范围膨胀。
> 输入「需求文本 + unified diff」，输出「需求条款 ↔ 变更」映射；只把**没有需求授权的可枚举外部扩张面**判为 `OUT_OF_SCOPE`。

- 插件 id：`yagni-scope-gate`
- 版本：`1.0.1`
- 中文展示名：范围契约·YAGNI 门禁
- 英文展示名：YAGNI Scope Gate
- 作者：惠策通团队
- 类别：software-development
- 运行时：`agent-plugin`（openjiuwen SDK，离线、确定性、无网络、仅 Python 标准库）

## 它只回答一个问题

**这个改动有没有需求条款授权？**

不评代码质量/安全/性能，不建议合并与否，不改代码。

## 包结构

```
yagni-scope-gate/
├── plugin.yaml              # 插件声明（runtime.type: agent-plugin）
├── icon.png
├── README.md                 # 本文件
└── yagni-scope-gate/         # 内层同名目录
    ├── manifest.json         # 组件清单（2 Tool + 1 Rail + 1 Skill）
    ├── README.md             # 内层详细文档
    ├── assets/icon.png
    ├── lib/scope_gate_core.py          # 共享纯逻辑（Tool/Rail 复用）
    ├── tools/scope_contract_build.py   # Tool 1：范围契约构建
    ├── tools/scope_diff_audit.py       # Tool 2：范围 diff 审计
    ├── rails/scope_yagni_rail.py       # AgentRail：运行时扩张拦截
    ├── skills/yagni-scope-workflow/SKILL.md
    ├── examples/            # 3 个真实运行示例 JSON
    └── tests/test_plugin.py  # unittest（≥35 项）
```

## 组件一览

| 组件 | 类 | 作用 |
| --- | --- | --- |
| Tool `scope_contract_build` | `ScopeContractBuildTool` | 需求文本 -> R1..Rn 条款 + 非目标 + 约束 + allowed_paths + 稳定 `contract_hash` |
| Tool `scope_diff_audit` | `ScopeDiffAuditTool` | unified diff 逐 hunk 审计 -> verdict/findings/coverage/中文 markdown 报告 |
| Rail `ScopeYagniRail` | `ScopeYagniRail` | 审计模型输出中的 ```diff/```patch 块；strict 且 OUT 时拦截整段回复 |
| Skill `yagni-scope-workflow` | — | 开工建契约 -> 审 diff -> 处理结论 -> 提交前检查 的强制流程 |

## 判定的扩张面（仅这些判 OUT）

`ALLOWED_PATH_VIOLATION` / `NEW_DEPENDENCY` / `ROUTE_ADDED` / `CLI_FLAG_ADDED` / `CONFIG_KEY_ADDED` / `PUBLIC_SYMBOL_ADDED` / `NON_GOAL_VIOLATION`

结论优先级：`OUT_OF_SCOPE` > `UNRESOLVED` > `PASS` > `NEUTRAL`。UNRESOLVED 只记录不拦截（标注"范围未确认"请人工看）。

## 与相邻插件的边界（必须知晓）

- `coding-guard` / `pr-quality-check`：看**质量与安全**——本插件不看。
- `spec-driven-dev` / `intent-contract`：**先写规格/管需求变更契约**——本插件不写规格。
- `dev-reviewer`：在**完整上下文**里评审——本插件只做确定性映射。
- `fresh-eyes-assumption-audit`：列"需求内实现默认了哪些**未声明前提/边界假设**"——本插件**不做**这件事。本插件只判"变更是否超出本次需求授权"：合理实现细节（内部 helper/常量/普通测试/格式化）不因未逐字列出而判越界。

## 验证与打包

```bash
agentichub validate yagni-scope-gate --json
agentichub pack yagni-scope-gate -o out/dist
```

详细构建报告见仓库 `out/REPORT.md`。包内运行只依赖相对定位，不引用本机绝对路径。

## 已知限制（补充）

- 只解析 unified diff；重命名/二进制 diff、非标准依赖声明位置（如 setup.py 列表）不在白名单覆盖内，可能漏判或落到 UNRESOLVED。
- Rail 取需求时优先用 `ctx.extra["scope_contract"]`，否则取最近一条有实质内容的 user 消息；多轮分散需求或只回复“继续”时可能只覆盖最近一条，必要时请显式传入契约或把完整需求放在同一消息。
- Rail 只识别 ```diff / ```patch 围栏；其他语言标记或工具调用参数里的 patch 不会触发。
- `allowed_paths` 与 diff 路径会规范化（`./`、反斜杠、重复斜杠）；但不会解析 `..` 语义。
- strict 模式下内部审计异常采用 fail-closed（宁可误拦不可漏放）。
