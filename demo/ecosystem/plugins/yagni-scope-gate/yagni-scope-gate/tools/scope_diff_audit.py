# coding: utf-8
"""范围契约·YAGNI 门禁 —— 原生 Tool 2：范围 diff 审计。

继承 ``openjiuwen.core.foundation.tool.Tool``，通过 ``ToolCard`` 声明能力。
纯函数式实现：无文件写入、无外部依赖、无网络；共享逻辑在 ``lib/scope_gate_core.py``
（与 Rail 复用同一 ``audit_scope``，不复制两套逻辑）。

输入（dict 或带同名属性对象）：
    {"diff": str, "contract"?: dict, "requirement_text"?: str,
     "non_goals"?: [..], "constraints"?: [..], "allowed_paths"?: [..], "strict"?: bool}

必须提供 ``contract`` 或 ``requirement_text``；两者都有时以 ``contract`` 为准。
输出：
    {"success": True, "verdict": "PASS|NEUTRAL|UNRESOLVED|OUT_OF_SCOPE",
     "findings": [...], "summary": {...}, "coverage": {...},
     "markdown_report": str, "contract_hash": str}
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from scope_gate_core import MAX_REQUIREMENT_CHARS, audit_scope, extract_contract  # noqa: E402


class ScopeDiffAuditTool(Tool):
    """对 unified diff 逐 hunk 审计范围授权（确定性，无网络）。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="scope_diff_audit",
                name="scope_diff_audit",
                description=(
                    "范围 diff 审计工具：给定 unified diff（可带 contract 或 requirement_text），"
                    "逐 hunk 审计是否有需求条款授权；只把未授权的可枚举外部扩张面"
                    "（新增依赖/路由/CLI 参数/环境变量/公开符号/越出 allowed_paths/违反非目标）"
                    "判为 OUT_OF_SCOPE。返回 verdict、findings、summary、coverage 与中文 markdown_report。"
                    "不评代码质量/安全/性能，不建议合并与否，不改代码。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "diff": {
                            "type": "string",
                            "description": "unified diff 文本（可带单个 ```diff 围栏）",
                        },
                        "contract": {
                            "type": "object",
                            "description": "scope_contract_build 返回的契约（优先于 requirement_text）",
                        },
                        "requirement_text": {
                            "type": "string",
                            "description": "需求原文（未提供 contract 时用于现场构建契约）",
                        },
                        "non_goals": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "显式非目标列表（可选，配合 requirement_text 现场建契约）",
                        },
                        "constraints": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "显式约束列表（可选）",
                        },
                        "allowed_paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "允许变更路径（可选；提供后审计检查越界）",
                        },
                        "strict": {
                            "type": "boolean",
                            "description": "严格模式（默认 true；本工具仅影响返回附带字段，不改变判定）",
                        },
                    },
                    "required": ["diff"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            diff = self._extract(inputs, "diff")
            if diff is None:
                return {
                    "success": False,
                    "error": "缺少必填参数 diff：请以 {'diff': '<unified diff 文本>'} 形式传入",
                }
            if not isinstance(diff, str):
                return {"success": False, "error": "diff 必须是字符串"}

            contract = self._resolve_contract(inputs)

            result = audit_scope(diff, contract)
            result.setdefault("strict", self._extract_strict(inputs))
            return result
        except Exception as exc:  # noqa: BLE001 - 工具边界必须兜住任何内部异常
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"[:300]}

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    # -- 内部辅助 ---------------------------------------------------------
    def _resolve_contract(self, inputs: Any) -> dict[str, Any]:
        """确定审计用契约：contract 优先；否则用 requirement_text 现场构建。"""
        contract = self._extract(inputs, "contract")
        if contract is not None:
            if not isinstance(contract, dict) or not contract:
                raise ValueError("contract 必须为非空对象")
            # 明确用 contract（缺字段且给了 requirement_text 也不重建，由 core 校验报错）
            return contract

        requirement_text = self._extract(inputs, "requirement_text")
        if requirement_text is None:
            raise ValueError("必须提供 contract 或 requirement_text 之一")
        if not isinstance(requirement_text, str) or not requirement_text.strip():
            raise ValueError("requirement_text 必须是非空字符串")
        if len(requirement_text) > MAX_REQUIREMENT_CHARS:
            raise ValueError(
                f"requirement_text 超过上限 {MAX_REQUIREMENT_CHARS} 字符"
                f"（当前 {len(requirement_text)}）"
            )

        return extract_contract(
            requirement_text,
            non_goals=self._extract_list(inputs, "non_goals"),
            constraints=self._extract_list(inputs, "constraints"),
            allowed_paths=self._extract_list(inputs, "allowed_paths"),
        )

    @staticmethod
    def _extract(inputs: Any, key: str) -> Any:
        if isinstance(inputs, dict):
            return inputs.get(key)
        return getattr(inputs, key, None)

    @staticmethod
    def _extract_strict(inputs: Any) -> bool:
        val = ScopeDiffAuditTool._extract(inputs, "strict")
        if val is None:
            return True
        if isinstance(val, bool):
            return val
        if isinstance(val, str):
            low = val.strip().lower()
            if low in ("true", "1", "yes"):
                return True
            if low in ("false", "0", "no"):
                return False
            raise ValueError("strict 必须是布尔值（true/false）")
        raise ValueError("strict 必须是布尔值（true/false）")

    @staticmethod
    def _extract_list(inputs: Any, key: str) -> list[str] | None:
        val = ScopeDiffAuditTool._extract(inputs, key)
        if val is None:
            return None
        if not isinstance(val, (list, tuple)):
            raise ValueError(f"{key} 必须是字符串数组（收到 {type(val).__name__}）")
        if any(not isinstance(v, str) for v in val):
            raise ValueError(f"{key} 数组元素必须全部是字符串")
        return list(val)