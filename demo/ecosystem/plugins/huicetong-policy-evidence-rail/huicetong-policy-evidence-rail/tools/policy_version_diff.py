# coding: utf-8
"""惠策通·政策证据护栏 —— 原生 Tool：政策新旧版本差异比对。

继承 ``openjiuwen.core.foundation.tool.Tool``，通过 ``ToolCard`` 声明能力。
比较同一政策新旧两版文本，定位新增/删除/修改条款与数字/期限变化，
帮助判断旧回答是否过期。只做文本差异，不判断法律效力。
纯函数式实现：无文件写入、无网络、无运行时注入。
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

from policy_evidence_core import MAX_DOC_CHARS, diff_policy_versions  # noqa: E402


class PolicyVersionDiffTool(Tool):
    """政策版本差异：条款级 added/removed/changed/unchanged + 数字/期限变化标注。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="policy_version_diff",
                name="policy_version_diff",
                description=(
                    "政策新旧版本差异比对工具：给定 old_text 与 new_text（同一政策的两版全文），"
                    "可选 old_doc_id/new_doc_id（默认 'OLD'/'NEW'）。返回 summary"
                    "（old_clauses/new_clauses/added/removed/changed/unchanged/material_changes）与 "
                    "changes（每项 change_type/old_article/new_article/old_anchor/new_anchor（0-based）/"
                    "old_text/new_text/numeric_changes/material/reason）。按文章号匹配，无文章号按相似度保守匹配。"
                    "只做文本差异，不判断法律效力。当需要判断旧回答是否因政策更新而过期时调用。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "old_text": {
                            "type": "string",
                            "description": "旧版政策全文（上限 200000 字符）",
                        },
                        "new_text": {
                            "type": "string",
                            "description": "新版政策全文（上限 200000 字符）",
                        },
                        "old_doc_id": {
                            "type": "string",
                            "description": "旧版文档标识，默认 'OLD'",
                        },
                        "new_doc_id": {
                            "type": "string",
                            "description": "新版文档标识，默认 'NEW'",
                        },
                    },
                    "required": ["old_text", "new_text"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        old_text = self._extract(inputs, "old_text")
        new_text = self._extract(inputs, "new_text")
        if not isinstance(old_text, str) or not old_text.strip():
            return {"success": False, "error": "缺少必填参数 old_text：请传入非空字符串（旧版政策全文）"}
        if not isinstance(new_text, str) or not new_text.strip():
            return {"success": False, "error": "缺少必填参数 new_text：请传入非空字符串（新版政策全文）"}
        if len(old_text) > MAX_DOC_CHARS or len(new_text) > MAX_DOC_CHARS:
            return {
                "success": False,
                "error": f"old_text/new_text 超过上限 {MAX_DOC_CHARS} 字符，拒绝比对；请分段提交",
            }
        old_doc_id = self._extract(inputs, "old_doc_id", "OLD")
        new_doc_id = self._extract(inputs, "new_doc_id", "NEW")
        if old_doc_id is None:
            old_doc_id = "OLD"
        if new_doc_id is None:
            new_doc_id = "NEW"
        if not isinstance(old_doc_id, str) or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", old_doc_id.strip()):
            return {"success": False, "error": "old_doc_id 必须匹配 ^[A-Za-z0-9_.-]+$ 且长度不超过 128"}
        if not isinstance(new_doc_id, str) or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", new_doc_id.strip()):
            return {"success": False, "error": "new_doc_id 必须匹配 ^[A-Za-z0-9_.-]+$ 且长度不超过 128"}
        try:
            result = diff_policy_versions(
                old_text, new_text,
                old_doc_id=old_doc_id.strip(), new_doc_id=new_doc_id.strip(),
            )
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
    tool = PolicyVersionDiffTool()
    out = asyncio.run(tool.invoke(payload))
    print(json.dumps(out, ensure_ascii=False, indent=2))