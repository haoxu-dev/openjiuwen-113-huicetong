# coding: utf-8
"""Tool 1：fresh_eyes_pack —— 零历史评审包构造器。

只读取 requirement / diff / constraints 三个字段；调用方额外塞入的
history / conversation_history / readme / prior_conclusions / memory 等字段
一律忽略（输出与不塞时逐字节一致）。继承 ``openjiuwen.core.foundation.tool.Tool``。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

# 相对本文件注入共享核心路径（不依赖 cwd / 不依赖安装方式）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from assumption_audit_core import (  # noqa: E402
    REQUIRED_FIELD_LIMITS,
    build_pack,
    normalize_text,
    render_zero_history_brief,
)

# 必须被忽略的"历史类"字段名（仅用于文档与测试断言；实现上是白名单读取）
_IGNORED_FIELD_NAMES = (
    "history", "conversation_history", "readme", "prior_conclusions",
    "memory", "session_memory", "session", "context_history", "messages",
)


class FreshEyesPackTool(Tool):
    """构造零历史评审包：只打包 requirement+diff+constraints，屏蔽一切历史来源。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="fresh_eyes_pack",
                name="fresh_eyes_pack",
                description=(
                    "零历史评审包构造器：只读取 requirement、diff、constraints 三个字段，"
                    "构造 fresh-eyes-pack/v1 评审包并返回 pack_id、pack、zero_history_brief。"
                    "额外传入的 history/readme/prior_conclusions/memory 等字段会被忽略。"
                    "requirement 与 diff 必须为非空字符串；长度上限分别为 200000 / 500000 / 100000 字符。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "requirement": {
                            "type": "string",
                            "description": "本次需求原文（非空，≤200000 字符）",
                        },
                        "diff": {
                            "type": "string",
                            "description": "unified diff 变更文本（非空，≤500000 字符，可带 ```diff 围栏）",
                        },
                        "constraints": {
                            "type": "string",
                            "description": "可选附加约束（≤100000 字符）",
                        },
                    },
                    "required": ["requirement", "diff"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        requirement, diff, constraints, err = self._extract(inputs)
        if err:
            return {"success": False, "error": err}
        try:
            result = build_pack(requirement, diff, constraints)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        pack = result["pack"]
        brief = render_zero_history_brief(pack)
        return {
            "success": True,
            "pack_id": result["pack_id"],
            "pack": pack,
            "zero_history_brief": brief,
        }

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    @staticmethod
    def _extract(inputs: Any) -> tuple[str, str, str | None, str | None]:
        """白名单读取三个字段；返回 (requirement, diff, constraints, error)。"""
        if isinstance(inputs, dict):
            get = lambda key: inputs.get(key)  # noqa: E731
        else:
            get = lambda key: getattr(inputs, key, None)  # noqa: E731

        raw_req = get("requirement")
        raw_diff = get("diff")
        raw_cons = get("constraints")

        if not isinstance(raw_req, str):
            return "", "", None, "requirement 必须为非空字符串"
        if not isinstance(raw_diff, str):
            return "", "", None, "diff 必须为非空字符串"

        requirement = normalize_text(raw_req)
        diff = normalize_text(raw_diff)
        if not requirement.strip():
            return "", "", None, "requirement 必须为非空字符串"
        if not diff.strip():
            return "", "", None, "diff 必须为非空字符串"
        constraints = normalize_text(raw_cons) if isinstance(raw_cons, str) and raw_cons.strip() else None
        for label, value in (("requirement", requirement), ("diff", diff), ("constraints", constraints or "")):
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                return "", "", None, f"{label} 包含非法 Unicode 代理字符，无法按 UTF-8 编码"

        if len(requirement) > REQUIRED_FIELD_LIMITS["requirement"]:
            return "", "", None, (
                f"requirement 超长：{len(requirement)} 字符，上限 {REQUIRED_FIELD_LIMITS['requirement']}")
        if len(diff) > REQUIRED_FIELD_LIMITS["diff"]:
            return "", "", None, (
                f"diff 超长：{len(diff)} 字符，上限 {REQUIRED_FIELD_LIMITS['diff']}")
        if constraints is not None and len(constraints) > REQUIRED_FIELD_LIMITS["constraints"]:
            return "", "", None, (
                f"constraints 超长：{len(constraints)} 字符，上限 {REQUIRED_FIELD_LIMITS['constraints']}")
        return requirement, diff, constraints, None