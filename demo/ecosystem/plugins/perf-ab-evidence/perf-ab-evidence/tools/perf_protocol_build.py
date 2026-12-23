# coding: utf-8
"""性能 A/B 证据闭环 —— Tool 1：perf_protocol_build。

构建同负载 A/B 对照测试协议：配对顺序随机化（固定 seed 确定性）、
pass_criteria、protocol_hash 与中文摘要。不执行压测、不虚构数据。

共享逻辑在 ``lib/perf_ab_core.build_protocol``（不依赖 openjiuwen）。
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

from perf_ab_core import build_protocol  # noqa: E402


class PerfProtocolBuildTool(Tool):
    """构建可复现的 A/B 性能对照协议（配对、阈值、哈希、摘要）。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="perf_protocol_build",
                name="perf_protocol_build",
                description=(
                    "构建 A/B 性能对照测试协议：给定 workload_id/metric/unit/direction/samples/"
                    "input_hash 等，返回确定性配对执行顺序（run_plan.sequence）、pass_criteria、"
                    "protocol_hash 与中文协议摘要。仅定义协议，不执行压测、不虚构数据。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "workload_id": {"type": "string", "description": "负载标识（非空）"},
                        "metric": {"type": "string", "description": "性能指标名（如 p95_latency）"},
                        "unit": {"type": "string", "description": "单位（如 ms）"},
                        "direction": {"type": "string", "enum": ["lower_better", "higher_better"],
                                      "description": "指标方向：越小越好或越大越好"},
                        "samples": {"type": "integer", "minimum": 5, "maximum": 500,
                                    "description": "配对样本数（5..500）"},
                        "input_hash": {"type": "string", "description": "输入/负载内容哈希（非空）"},
                        "warmup": {"type": "integer", "minimum": 0, "maximum": 100,
                                    "description": "预热轮次，默认 1"},
                        "seed": {"type": "integer", "minimum": 0, "maximum": 2147483647,
                                  "description": "随机化顺序的种子，默认 0"},
                        "command_before": {"type": "string", "description": "修复前执行命令（可选）"},
                        "command_after": {"type": "string", "description": "修复后执行命令（可选）"},
                        "environment_id": {"type": "string", "description": "环境标识，默认 unspecified"},
                        "min_relative_gain": {"type": "number", "minimum": 0, "maximum": 10,
                                             "description": "最小相对改善阈值（比例，5%=0.05），默认 0.05"},
                    },
                    "required": ["workload_id", "metric", "unit", "direction", "samples", "input_hash"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        params = self._extract_params(inputs)
        if params is None:
            return {"success": False, "error": "inputs 必须是 dict 或带属性的对象（含 perf_protocol_build 所需字段）"}
        return build_protocol(params)

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    _FIELDS = (
        "workload_id", "metric", "unit", "direction", "samples", "input_hash",
        "warmup", "seed", "command_before", "command_after", "environment_id",
        "min_relative_gain",
    )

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