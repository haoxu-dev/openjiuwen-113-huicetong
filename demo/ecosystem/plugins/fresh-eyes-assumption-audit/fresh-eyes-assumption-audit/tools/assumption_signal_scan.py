# coding: utf-8
"""Tool 2：assumption_signal_scan —— 零历史假设信号扫描器。

输入 ``{"pack": {...}}``（校验 schema 与 pack_hash，忽略 pack 中额外字段）
或 ``{"requirement": str, "diff": str, "constraints"?: str}``（自动建包）。
复用 lib/assumption_audit_core.scan_assumptions，本文件不重复实现规则。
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
    compute_pack_hash,
    normalize_text,
    scan_assumptions,
    strip_diff_fence,
    validate_pack,
)


class AssumptionSignalScanTool(Tool):
    """对零历史评审包执行 10 类静态假设信号扫描，产出候选账本与问作者问题。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="assumption_signal_scan",
                name="assumption_signal_scan",
                description=(
                    "零历史假设信号扫描器：输入 fresh-eyes pack（或 requirement+diff 自动建包），"
                    "扫描实现默认依赖但需求未声明的边界/前提/权衡，返回 candidates（仅含 "
                    "UNSTATED/CONTRADICTED/UNRESOLVED）、open_questions、summary、ledger_md。"
                    "需求已明说的信号（STATED）被抑制，不进入候选。不判断是否越界、不评质量。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "pack": {
                            "type": "object",
                            "description": "fresh_eyes_pack 产出的评审包（schema=fresh-eyes-pack/v1）",
                        },
                        "requirement": {
                            "type": "string",
                            "description": "无 pack 时直接给需求原文（与 diff 配对使用）",
                        },
                        "diff": {
                            "type": "string",
                            "description": "无 pack 时直接给 unified diff 变更文本",
                        },
                        "constraints": {
                            "type": "string",
                            "description": "无 pack 时可选附加约束",
                        },
                    },
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        pack, err = self._resolve_pack(inputs)
        if err:
            return {"success": False, "error": err}

        ok, verr = validate_pack(pack)
        if not ok:
            return {"success": False, "error": verr}

        # 只取 materials 重建扫描输入：pack 中任何额外字段（含可能的历史注入）都不进入扫描
        materials = pack["materials"]
        clean_pack = {
            "schema": pack["schema"],
            "pack_hash": compute_pack_hash(materials),
            "materials": materials,
        }
        result = scan_assumptions(clean_pack)
        if not result.get("success"):
            return {"success": False, "error": result.get("error", "扫描失败")}

        out = dict(result)
        out.pop("success", None)
        return {"success": True, "pack_id": result.get("pack_id"), **out}

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    @staticmethod
    def _resolve_pack(inputs: Any) -> tuple[dict[str, Any] | None, str | None]:
        """解析输入：优先 pack；否则 requirement+diff 自动建包。"""
        if isinstance(inputs, dict):
            get = lambda key: inputs.get(key)  # noqa: E731
        else:
            get = lambda key: getattr(inputs, key, None)  # noqa: E731

        raw_pack = get("pack")
        if raw_pack is not None:
            if not isinstance(raw_pack, dict):
                return None, "pack 必须是 dict（fresh_eyes_pack 的产物）"
            return raw_pack, None

        raw_req = get("requirement")
        raw_diff = get("diff")
        raw_cons = get("constraints")
        if not isinstance(raw_req, str) or not raw_req.strip():
            return None, "缺少有效输入：请提供 pack，或提供非空 requirement+diff"
        if not isinstance(raw_diff, str) or not raw_diff.strip():
            return None, "缺少有效输入：提供 requirement 时必须同时提供非空 diff"
        requirement = normalize_text(raw_req)
        diff = normalize_text(strip_diff_fence(raw_diff))
        constraints = normalize_text(raw_cons) if isinstance(raw_cons, str) and raw_cons.strip() else None
        if len(requirement) > REQUIRED_FIELD_LIMITS["requirement"]:
            return None, f"requirement 超长：{len(requirement)} 字符，上限 {REQUIRED_FIELD_LIMITS['requirement']}"
        if len(diff) > REQUIRED_FIELD_LIMITS["diff"]:
            return None, f"diff 超长：{len(diff)} 字符，上限 {REQUIRED_FIELD_LIMITS['diff']}"
        if constraints is not None and len(constraints) > REQUIRED_FIELD_LIMITS["constraints"]:
            return None, f"constraints 超长：{len(constraints)} 字符，上限 {REQUIRED_FIELD_LIMITS['constraints']}"
        built = build_pack(requirement, diff, constraints)
        return built["pack"], None