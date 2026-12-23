# coding: utf-8
"""惠策通·政策证据护栏 —— 原生 Tool：政策主张逐条审计。

继承 ``openjiuwen.core.foundation.tool.Tool``，通过 ``ToolCard`` 声明能力。
对一份政策答复/报告草稿逐条审计，找出“无出处/伪造/过期/越界/过度承诺”的表述。
这是本插件核心：显式锚点核验、gov.cn 主机白名单、文号核验、政策数字核验、
过度承诺检测、引文精确匹配。纯函数式实现：无文件写入、无网络、无运行时注入。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from policy_evidence_core import MAX_DOC_CHARS, audit_claim_text  # noqa: E402


class PolicyClaimAuditTool(Tool):
    """政策主张审计：逐句核验锚点/URL/文号/数字/引文/过度承诺，输出 PASS/FAIL/UNRESOLVED。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="policy_claim_audit",
                name="policy_claim_audit",
                description=(
                    "政策答复/报告草稿逐条审计工具：给定 text（草稿全文），可选 documents（自定义可信语料，"
                    "省略时使用内置 9 份 gov.cn 快照）与 strict（默认 true）。返回 claims（每条主张的 "
                    "check/status/reason/evidence/fix_hint）、summary（claims/passed/failed/unresolved/blocked/overall）、"
                    "non_policy_sentences、corpus_source。行号一律 0-based，anchor 格式 {doc_id}#L{line_no}。"
                    "overall：有 FAIL→FAIL；否则有 UNRESOLVED→NEEDS_REVIEW；否则 PASS。"
                    "当需要在发布前核对政策答复是否有出处、是否编造文号/数字/引文、是否过度承诺时调用。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "text": {
                            "type": "string",
                            "description": "待审计的政策答复/报告草稿全文（上限 200000 字符）",
                        },
                        "documents": {
                            "type": "array",
                            "description": (
                                "可选自定义可信语料：每项含 doc_id/lines（必填）与 url/page_title（可选）。"
                                "省略时使用内置 9 份 gov.cn 快照；空数组会报错（不回退）"
                            ),
                            "items": {
                                "type": "object",
                                "properties": {
                                    "doc_id": {"type": "string"},
                                    "lines": {"type": "array", "items": {"type": "string"}},
                                    "url": {"type": "string"},
                                    "page_title": {"type": "string"},
                                },
                                "required": ["doc_id", "lines"],
                            },
                        },
                        "strict": {
                            "type": "boolean",
                            "description": "严格模式，默认 true（当前实现下 strict 与否都不阻断 UNRESOLVED，仅影响提示语气）",
                        },
                    },
                    "required": ["text"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        text = self._extract(inputs, "text")
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "error": "缺少必填参数 text：请以 {'text': '<草稿全文>'} 形式传入非空字符串"}
        if len(text) > MAX_DOC_CHARS:
            return {
                "success": False,
                "error": f"text 超过上限 {MAX_DOC_CHARS} 字符（实际 {len(text)}），拒绝审计；请分段提交",
            }
        documents = self._extract(inputs, "documents")
        strict = self._extract(inputs, "strict", True)
        if strict is None:
            strict = True
        if not isinstance(strict, bool):
            return {"success": False, "error": "strict 必须是布尔值（true/false）"}
        if documents is not None and not isinstance(documents, list):
            return {"success": False, "error": "documents 必须是数组（省略表示使用内置快照）"}
        try:
            result = audit_claim_text(text, documents=documents, strict=strict)
        except ValueError as exc:
            return {"success": False, "error": str(exc)}
        except Exception as exc:  # noqa: BLE001
            return {"success": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        result["success"] = True
        return result

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    @staticmethod
    def _extract(inputs: Any, name: str, default: Any = None) -> Any:
        if isinstance(inputs, dict):
            return inputs.get(name, default)
        return getattr(inputs, name, default)


if __name__ == "__main__":
    # CLI 入口：stdin JSON → stdout JSON（便于本地调试）
    import asyncio

    raw = sys.stdin.read()
    payload = json.loads(raw) if raw.strip() else {}
    tool = PolicyClaimAuditTool()
    out = asyncio.run(tool.invoke(payload))
    print(json.dumps(out, ensure_ascii=False, indent=2))