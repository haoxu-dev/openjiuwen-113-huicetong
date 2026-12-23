# coding: utf-8
"""性能 A/B 证据闭环 —— Tool 2：perf_ab_audit。

核验"声称的性能提升"是否有合格同负载 A/B 证据：protocol_hash 完整性、
样本校验、元数据一致性、正确性证据、中位数相对改善、确定性 bootstrap 95% CI、
evidence_id / 自包含 evidence_bundle / 单行 HTML 证据注释 / 中文 Markdown 报告。

核心判定在 ``lib/perf_ab_core.audit_bundle``（确定性，Rail 与 claim_audit 共用）。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from perf_ab_core import EVIDENCE_SCHEMA, audit_bundle  # noqa: E402


class PerfAbAuditTool(Tool):
    """审计修复前后 A/B 实测证据：判定 PROVEN / INCONCLUSIVE / REGRESSION / INVALID / CORRECTNESS_CHANGED。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="perf_ab_audit",
                name="perf_ab_audit",
                description=(
                    "核验同负载 A/B 性能证据：输入 protocol 与 before/after 样本数组，"
                    "校验协议哈希/样本/元数据/正确性证据，计算中位数相对改善与确定性 bootstrap 95% CI，"
                    "输出 verdict（PROVEN/INCONCLUSIVE/REGRESSION/INVALID/CORRECTNESS_CHANGED）、"
                    "可宣称上限 max_claimable_gain_pct、evidence_bundle 与可附在回复末尾的证据注释。"
                    "不执行压测、不修代码、不预测未来。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "protocol": {"type": "object", "description": "perf_protocol_build 产出的协议（全量）"},
                        "before": {"type": "array", "items": {"type": "number"},
                                   "description": "修复前各样本实测值（长度=samples，>=0 有限数值）"},
                        "after": {"type": "array", "items": {"type": "number"},
                                   "description": "修复后各样本实测值（长度=samples）"},
                        "output_hash_before": {"type": "string", "description": "修复前输出正确性哈希（可选）"},
                        "output_hash_after": {"type": "string", "description": "修复后输出正确性哈希（可选）"},
                        "correctness_preserved": {"type": "boolean",
                                                   "description": "无完整哈希时的显式正确性保持声明（可选）"},
                        "environment_id": {"type": "string", "description": "实测环境标识（可选，须与 protocol 一致）"},
                        "input_hash": {"type": "string", "description": "实测输入哈希（可选，须与 protocol 一致）"},
                        "warmup_completed": {"type": "boolean", "description": "是否完成预热（可选，省略视为 true）"},
                    },
                    "required": ["protocol", "before", "after"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        params = self._extract_params(inputs)
        if params is None:
            return {"success": False, "error": "inputs 必须是 dict 或带属性的对象（含 protocol/before/after）"}
        return self._audit(params)

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    _FIELDS = (
        "protocol", "before", "after", "output_hash_before", "output_hash_after",
        "correctness_preserved", "environment_id", "input_hash", "warmup_completed",
    )

    def _audit(self, params: dict[str, Any]) -> dict[str, Any]:
        protocol = params.get("protocol")
        before = params.get("before")
        after = params.get("after")
        # 结构错误 -> success:false（缺 protocol / protocol 不是 dict / before|after 不是 list）
        if not isinstance(protocol, dict):
            return {"success": False, "error": "缺少必填参数 protocol（必须为 perf_protocol_build 产出的 dict）"}
        if not isinstance(before, list) or not isinstance(after, list):
            return {"success": False, "error": "before/after 必须是 list（实测样本数组）"}

        bundle: dict[str, Any] = {
            "schema": EVIDENCE_SCHEMA,
            "protocol": protocol,
            "before": before,
            "after": after,
        }
        for opt in ("output_hash_before", "output_hash_after", "correctness_preserved",
                     "environment_id", "input_hash", "warmup_completed"):
            if opt in params:
                bundle[opt] = params[opt]

        result = audit_bundle(bundle)
        if not result.get("success", True):
            return {"success": False, "error": result.get("error", "证据 bundle 非法")}
        return result

    @classmethod
    def _extract_params(cls, inputs: Any) -> dict[str, Any] | None:
        if isinstance(inputs, dict):
            return dict(inputs)
        if inputs is None:
            return None
        params: dict[str, Any] = {}
        found = False
        for f in cls._FIELDS:
            v = getattr(inputs, f, None)
            if v is not None:
                params[f] = v
                found = True
        return params if found else None