# 零历史假设审计（Fresh-Eyes Assumption Audit）

> 借鉴 google/elephant-goldfish-model 的「Elephant 持上下文、Goldfish 零历史新鲜眼」概念：
> 评审者不携带任何会话历史，只面对需求原文与 diff，把实现里默认依赖但需求没有声明的
> 边界/前提/权衡暴露出来，交人类拍板。

## 这是什么

一个 Agentic Hub 原生插件（`runtime.type: agent-plugin`），提供：

| 组件 | id / class | 职责 |
| --- | --- | --- |
| Tool 1 | `fresh_eyes_pack` / `FreshEyesPackTool` | 只读 requirement+diff+可选 constraints 构造零历史评审包；history/readme/prior_conclusions/memory 等字段一律忽略 |
| Tool 2 | `assumption_signal_scan` / `AssumptionSignalScanTool` | 10 类静态检测器扫描未声明/冲突前提，产出带 0-based diff 锚点的候选与问作者问题 |
| Rail | `FreshEyesAssumptionRail` | 评审语境下的直接批准/合并结论，若没有假设账本或明确声明则拦截（strict 默认开） |
| Skill | `fresh-eyes-assumption-workflow` | 强制「先建包→扫描→列账本→交人工」流程 |

## 与 `yagni-scope-gate` 的边界（重要）

- 本插件**只回答**：「需求内实现默认了哪些未声明前提/边界假设？」
- 本插件**不判断**：「这些改动是否超出需求授权？」——范围授权判断归 `yagni-scope-gate`。
- 即使改动完全在需求范围内，本插件也会审前提；反过来，本插件产出的候选**不构成越界证据**。

## 它不是什么

- 不是代码质量扫描、安全扫描或普通 code review。
- 不建议裁剪代码、不判断合并与否、不自动改代码。
- 输出是**候选信号**，不是语义证明；静态检测非穷尽，最终由人拍板。

## 「零历史」的含义

构造评审包时**只使用 requirement + diff + 可选 constraints**；不读取、不包含会话历史、
README、既有结论或记忆。该概念落在**输入白名单与输出协议**上，不要求真的新建 LLM 会话。
调用方若额外塞入 `history`/`conversation_history`/`readme`/`prior_conclusions`/`memory`
等字段，Tool 1 会忽略它们（输出与不塞时逐字节一致）。

## 目录结构

```
fresh-eyes-assumption-audit/          # 外层（插件根）
├── plugin.yaml
├── icon.png
├── README.md
└── fresh-eyes-assumption-audit/     # 内层（组件目录）
    ├── manifest.json
    ├── README.md
    ├── assets/icon.png
    ├── lib/assumption_audit_core.py  # 共享纯逻辑（不依赖 openjiuwen）
    ├── tools/fresh_eyes_pack.py
    ├── tools/assumption_signal_scan.py
    ├── rails/fresh_eyes_assumption_rail.py
    ├── skills/fresh-eyes-assumption-workflow/SKILL.md
    ├── examples/
    └── tests/test_plugin.py
```

## 使用

1. `fresh_eyes_pack`：传入 `{"requirement": ..., "diff": ..., "constraints"?: ...}`，
   得到 `pack_id`、`pack`、`zero_history_brief`。
2. `assumption_signal_scan`：传入 `{"pack": ...}`（或直接 requirement+diff 自动建包），
   得到 `candidates`（仅 UNSTATED/CONTRADICTED/UNRESOLVED）、`open_questions`、
   `summary`、`ledger_md`。
3. 批准/合并前附上账本，或明确写「未发现未声明假设」；Rail 会拦截缺失账本的直接批准。

## 已知边界

- 静态信号检测只覆盖 10 类常见前提，非穷尽；「0 候选」不代表不存在其它假设。
- 不判断范围授权、不评质量、不替代人工决定。
- 离线、确定性：只用 Python 标准库 + 宿主 openjiuwen SDK，不访问网络。

作者：惠策通团队 · 版本 1.0.1 · 类别 software-development

## 已知限制（补充）

- 10 类检测器是静态启发式，不穷尽语义假设；否定/肯定、时态和“暂时不需要”等措辞可能误判，README/Skill 之外的新表述需人工复核。
- STATED 抑制按概念判定；需求虽出现某词但语义无关时可能漏报；反过来，反向前提仅覆盖常见否定说法。
- “零历史”是输入白名单（只使用 requirement/diff/constraints），不是强制的模型会话隔离；调用方仍需把 fresh_eyes_pack 输出交给不带历史的评审者。
- Rail 只在评审语境 + 直接批准语且缺账本时拦；不写直接批准语即可绕过，为有意保持窄触发、减少误伤。
- strict 模式下内部异常 fail-closed。
