# coding: utf-8
"""范围契约·YAGNI 门禁 —— 原生 Tool 1：范围契约构建。

继承 ``openjiuwen.core.foundation.tool.Tool``，通过 ``ToolCard`` 声明能力。
纯函数式实现：无文件写入、无外部依赖、无网络；共享逻辑在 ``lib/scope_gate_core.py``。

输入（dict 或带同名属性对象）：
    {"requirement_text": str, "non_goals"?: [str], "constraints"?: [str], "allowed_paths"?: [str]}

输出：
    {"success": True, "contract": {...}, "summary": {"clauses": n, "non_goals": n,
     "constraints": n, "allowed_paths": n}}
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

from scope_gate_core import MAX_REQUIREMENT_CHARS, extract_contract  # noqa: E402


class ScopeContractBuildTool(Tool):
    """从需求文本构建 R1..Rn 范围契约（确定性，无网络）。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="scope_contract_build",
                name="scope_contract_build",
                description=(
                    "范围契约构建工具：给定需求文本 requirement_text（可选 non_goals/constraints/allowed_paths），"
                    "返回结构化范围契约 contract（schema=yagni-scope-contract/v1，含 R1..Rn 条款、"
                    "非目标、约束、allowed_paths、keywords、concepts 与稳定 contract_hash）。"
                    "开工前调用本工具建立范围基线，写完 diff 后配合 scope_diff_audit 使用。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "requirement_text": {
                            "type": "string",
                            "description": "需求/验收标准原文（不超过 200000 字符）",
                        },
                        "non_goals": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "显式非目标列表（可选）",
                        },
                        "constraints": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "显式约束列表（可选）",
                        },
                        "allowed_paths": {
                            "type": "array",
                            "items": {"type": "string"},
                            "description": "允许变更的路径前缀/通配（可选；提供后审计将检查越界）",
                        },
                    },
                    "required": ["requirement_text"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        try:
            requirement_text = self._extract(inputs, "requirement_text")
            if requirement_text is None:
                return {
                    "success": False,
                    "error": "缺少必填参数 requirement_text：请以 {'requirement_text': '<需求原文>'} 形式传入",
                }
            if not isinstance(requirement_text, str):
                return {"success": False, "error": "requirement_text 必须是字符串"}
            if not requirement_text.strip():
                return {"success": False, "error": "requirement_text 不能为空"}
            if len(requirement_text) > MAX_REQUIREMENT_CHARS:
                return {
                    "success": False,
                    "error": f"requirement_text 超过上限 {MAX_REQUIREMENT_CHARS} 字符"
                             f"（当前 {len(requirement_text)}）",
                }

            non_goals = self._extract_list(inputs, "non_goals")
            constraints = self._extract_list(inputs, "constraints")
            allowed_paths = self._extract_list(inputs, "allowed_paths")

            contract = extract_contract(
                requirement_text,
                non_goals=non_goals,
                constraints=constraints,
                allowed_paths=allowed_paths,
            )
            return {
                "success": True,
                "contract": contract,
                "summary": {
                    "clauses": len(contract.get("clauses", [])),
                    "non_goals": len(contract.get("non_goals", [])),
                    "constraints": len(contract.get("constraints", [])),
                    "allowed_paths": len(contract.get("allowed_paths", [])),
                },
            }
        except Exception as exc:  # noqa: BLE001 - 工具边界必须兜住任何内部异常
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"[:300]}

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    @staticmethod
    def _extract(inputs: Any, key: str) -> Any:
        if isinstance(inputs, dict):
            return inputs.get(key)
        return getattr(inputs, key, None)

    @staticmethod
    def _extract_list(inputs: Any, key: str) -> list[str] | None:
        val = ScopeContractBuildTool._extract(inputs, key)
        if val is None:
            return None
        if not isinstance(val, (list, tuple)):
            raise ValueError(f"{key} 必须是字符串数组（收到 {type(val).__name__}）")
        if any(not isinstance(v, str) for v in val):
            raise ValueError(f"{key} 数组元素必须全部是字符串")
        return list(val)