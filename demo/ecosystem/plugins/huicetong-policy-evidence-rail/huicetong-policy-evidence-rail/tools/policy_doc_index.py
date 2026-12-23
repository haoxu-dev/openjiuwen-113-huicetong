# coding: utf-8
"""惠策通·政策证据护栏 —— 原生 Tool：政策原文结构化索引。

继承 ``openjiuwen.core.foundation.tool.Tool``，通过 ``ToolCard`` 声明能力。
把任意一份中文政策全文结构化为可核验的 0-based 锚点（条款/规范/文号/日期），
可被任何政策问答/RAG 智能体复用。纯函数式实现：无文件写入、无网络、无运行时注入。
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from policy_evidence_core import MAX_DOC_CHARS, build_doc_index  # noqa: E402


class PolicyDocIndexTool(Tool):
    """把政策全文结构化：条款切分、0-based 锚点、规范 token、文号/日期元数据。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="policy_doc_index",
                name="policy_doc_index",
                description=(
                    "政策原文结构化索引工具：给定 text（中文政策全文），返回 doc_id、line_count、"
                    "doc_meta（title/doc_number/dates/source_url）、clauses（按条款切分的 0-based 锚点）、"
                    "norms（percentage/amount/threshold/date/period 规范 token，含 line_no/anchor）、warnings。"
                    "行号一律 0-based，anchor 格式 {doc_id}#L{line_no}。"
                    "当需要把政策原文变成可核验锚点、或为后续证据审计准备结构化数据时调用。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "text": {
                            "type": "string",
                            "description": "政策全文（支持 BOM/CRLF/空行；上限 200000 字符）",
                        },
                        "doc_id": {
                            "type": "string",
                            "description": "文档标识，默认 'DOC'（如 'F2023-06'）",
                        },
                        "source_url": {
                            "type": "string",
                            "description": "gov.cn 原文链接（可选）",
                        },
                    },
                    "required": ["text"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        text = self._extract(inputs, "text")
        if not isinstance(text, str) or not text.strip():
            return {"success": False, "error": "缺少必填参数 text：请以 {'text': '<政策全文>'} 形式传入非空字符串"}
        if len(text) > MAX_DOC_CHARS:
            return {
                "success": False,
                "error": f"text 超过上限 {MAX_DOC_CHARS} 字符（实际 {len(text)}），拒绝解析；请分段提交",
            }
        doc_id = self._extract(inputs, "doc_id", "DOC")
        if doc_id is None:
            doc_id = "DOC"
        if not isinstance(doc_id, str) or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", doc_id.strip()):
            return {"success": False, "error": "doc_id 必须匹配 ^[A-Za-z0-9_.-]+$ 且长度不超过 128"}
        source_url = self._extract(inputs, "source_url")
        if source_url is not None:
            if not isinstance(source_url, str) or not source_url.strip():
                return {"success": False, "error": "source_url 必须是非空字符串或省略"}
            source_url = source_url.strip()
        try:
            result = build_doc_index(text, doc_id=doc_id.strip(), source_url=source_url)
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
    tool = PolicyDocIndexTool()
    out = asyncio.run(tool.invoke(payload))
    print(json.dumps(out, ensure_ascii=False, indent=2))