# 零历史假设审计 · 组件目录（fresh-eyes-assumption-audit）

本目录是插件内层组件目录：共享核心 `lib/`、两个 Tool、一个 Rail、一个 Skill、
示例与测试。所有代码只用 Python 标准库 + 宿主 openjiuwen SDK，离线、确定性。

## 组件

### lib/assumption_audit_core.py（共享纯逻辑）

不依赖 openjiuwen，可独立导入与测试。提供：

- `normalize_text` / `strip_diff_fence`：BOM 去除、CRLF→LF、```diff 围栏剥离。
- `build_pack(requirement, diff, constraints?)`：构造 `fresh-eyes-pack/v1` 评审包。
  `pack_hash` 为 canonical JSON（schema+materials，排序键、`ensure_ascii=False`、
  紧凑分隔符）的 sha256；同输入同 hash。
- `parse_unified_diff`：多文件、多 hunk、`---/+++`、`@@ -a,b +c,d @@`（数量可省）、
  `/dev/null`、`a/`/`b/` 前缀；行号 **0-based**（新增行按新侧、删除行按旧侧）。
- `scan_assumptions(pack)`：10 类检测器 + 需求证据定位 + STATED 抑制。
- `validate_pack` / `render_ledger_md` / `render_zero_history_brief`。

### tools/fresh_eyes_pack.py — `FreshEyesPackTool`（card.id=`fresh_eyes_pack`）

输入 dict 或属性对象 `{"requirement": str, "diff": str, "constraints"?: str}`。
**只读取这三个字段**；额外塞入的 history/conversation_history/readme/
prior_conclusions/memory 等一律忽略（输出逐字节一致）。requirement/diff 必须非空
字符串，否则 `{"success": false, "error": ...}`；长度上限 200,000 / 500,000 / 100,000。
输出 `{"success": true, "pack_id": <sha256>, "pack": {...}, "zero_history_brief": str}`。

### tools/assumption_signal_scan.py — `AssumptionSignalScanTool`（card.id=`assumption_signal_scan`）

输入 `{"pack": {...}}`（校验 `schema=="fresh-eyes-pack/v1"` 且按 materials 重算
hash 比对，不一致报错；pack 中额外字段被忽略，不让 history 进入）或
`{"requirement": str, "diff": str, "constraints"?: str}` 自动建包。
输出 `candidates`（只含 UNSTATED/CONTRADICTED/UNRESOLVED；STATED 被抑制并计数）、
`open_questions`、`summary`、`ledger_md`、`scan_notes`、`pack_id`。
复用 core 的 `scan_assumptions(pack)`，不重复实现规则。

### rails/fresh_eyes_assumption_rail.py — `FreshEyesAssumptionRail`

`priority = 85`；`__init__(*, strict=True, fallback_message=None)`；`self.last_audit`。
`after_model_call` 流程：空内容/仅 tool_calls 不触发 → 无评审语境不触发 →
无直接批准不触发（条件/疑问/否定上下文排除）→ 有账本（ctx.extra / 账本标题 /
明确声明）放行 → 缺账本时 strict 拦截（`request_force_finish`，
reason=`missing_assumption_ledger`），strict=False 仅记录。内部异常 strict 时
fail-closed（reason=`audit_error`）。

### skills/fresh-eyes-assumption-workflow/SKILL.md

强制流程：建包 → 零历史视角扫描 → 只处理候选项 → 输出「假设清单（待作者确认）」
→ 批准前必须附账本或明确声明 → 提醒静态信号非穷尽。

## 与 `yagni-scope-gate` 的边界

本目录所有组件只回答「需求内实现默认了哪些未声明前提/边界假设」；
不判断「这些改动是否超出需求授权」（归 `yagni-scope-gate`）。
即使改动完全在范围内也会审前提；候选信号不是越界证据。

## 测试

```
PYTHONPATH=<sdk> python -m unittest discover -s tests -v
```

≥36 项测试覆盖：Tool 合同、pack 确定性、history 注入不变性、diff 解析、
10 类检测器正例/抑制反例、pack_hash 校验、Rail 全路径、无网络。

## 已知限制（补充）

- 10 类检测器是静态启发式，不穷尽语义假设；否定/肯定、时态和“暂时不需要”等措辞可能误判，README/Skill 之外的新表述需人工复核。
- STATED 抑制按概念判定；需求虽出现某词但语义无关时可能漏报；反过来，反向前提仅覆盖常见否定说法。
- “零历史”是输入白名单（只使用 requirement/diff/constraints），不是强制的模型会话隔离；调用方仍需把 fresh_eyes_pack 输出交给不带历史的评审者。
- Rail 只在评审语境 + 直接批准语且缺账本时拦；不写直接批准语即可绕过，为有意保持窄触发、减少误伤。
- strict 模式下内部异常 fail-closed。
