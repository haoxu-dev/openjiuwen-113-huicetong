"""Minimal stdio MCP server for local policy/compliance document retrieval.

This server implements a small, dependency-free JSON-RPC subset over stdin/stdout.
It is intentionally self-contained: it never calls external services, and every
answer carries the source document id plus a line anchor so another Agent can
verify the claim against the bundled public corpus.

Supported methods:
  initialize                  -> protocol handshake
  tools/list                  -> list three tools
  tools/call                  -> call search_documents / extract_thresholds / resolve_source
  resources/list              -> list bundled documents as resources
  resources/read              -> read one bundled document or an excerpt
  shutdown                    -> graceful exit
"""

from __future__ import annotations

import io
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "policy-compliance-document-gateway"
SERVER_VERSION = "0.2.0"

THRESHOLD_PATTERN = re.compile(
    r"(?P<number>\d+(?:\.\d+)?)\s*"
    r"(?P<unit>万元|亿元|万人|人|%|个|年|月|日|倍|条)"
)


def _corpus_path() -> Path:
    configured = os.environ.get("POLICY_CORPUS_PATH")
    if configured:
        return Path(configured).expanduser()
    # Local to the installed connector: <inner>/policy_compliance_gateway/corpus.json
    return Path(__file__).resolve().parent / "corpus.json"


def load_corpus() -> list[dict[str, Any]]:
    path = _corpus_path()
    if not path.is_file():
        raise FileNotFoundError(f"policy corpus not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    docs = data.get("documents") if isinstance(data, dict) else data
    if not isinstance(docs, list):
        raise ValueError("corpus must be a list of documents or {documents: [...]}")
    return docs


def _doc_text(doc: dict[str, Any]) -> str:
    if isinstance(doc.get("text"), str):
        return doc["text"]
    sections = doc.get("sections")
    if isinstance(sections, list):
        return "\n".join(
            str(s.get("text", "")) for s in sections if isinstance(s, dict)
        )
    return ""


def search_documents(query: str, limit: int = 5) -> dict[str, Any]:
    docs = load_corpus()
    terms = [t for t in re.findall(r"[\u4e00-\u9fffA-Za-z0-9]+", query.lower()) if t]
    results: list[dict[str, Any]] = []
    for doc in docs:
        text = _doc_text(doc)
        lower = text.lower()
        hits = [t for t in terms if t in lower]
        if not hits:
            continue
        lines = [
            (idx, line.strip())
            for idx, line in enumerate(text.splitlines(), start=1)
            if any(t in line.lower() for t in hits)
        ]
        snippet_lines = lines[:3]
        results.append(
            {
                "doc_id": doc.get("id"),
                "title": doc.get("title"),
                "url": doc.get("url"),
                "matched_terms": hits,
                "anchors": [f"{doc.get('id')}#L{idx}" for idx, _ in snippet_lines],
                "snippets": [text for _, text in snippet_lines],
            }
        )
    results.sort(key=lambda item: len(item["matched_terms"]), reverse=True)
    return {"query": query, "count": len(results), "results": results[:limit]}


def extract_thresholds(doc_id: str) -> dict[str, Any]:
    docs = load_corpus()
    for doc in docs:
        if doc.get("id") != doc_id:
            continue
        text = _doc_text(doc)
        thresholds: list[dict[str, Any]] = []
        for lineno, line in enumerate(text.splitlines(), start=1):
            for match in THRESHOLD_PATTERN.finditer(line):
                thresholds.append(
                    {
                        "value": match.group("number"),
                        "unit": match.group("unit"),
                        "anchor": f"{doc_id}#L{lineno}",
                        "excerpt": line.strip()[:200],
                    }
                )
        return {
            "doc_id": doc_id,
            "title": doc.get("title"),
            "url": doc.get("url"),
            "thresholds": thresholds,
        }
    raise ValueError(f"unknown doc_id: {doc_id}")


def resolve_source(doc_id: str, line: int | None = None) -> dict[str, Any]:
    docs = load_corpus()
    for doc in docs:
        if doc.get("id") != doc_id:
            continue
        text = _doc_text(doc)
        excerpt = None
        if line is not None:
            lines = text.splitlines()
            if 1 <= line <= len(lines):
                excerpt = lines[line - 1].strip()
        return {
            "doc_id": doc_id,
            "title": doc.get("title"),
            "url": doc.get("url"),
            "line": line,
            "excerpt": excerpt,
            "authority": doc.get("authority"),
        }
    raise ValueError(f"unknown doc_id: {doc_id}")


TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_documents",
        "description": "Search bundled policy/compliance documents; returns doc ids, URLs and line anchors.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "extract_thresholds",
        "description": "Extract numeric thresholds from one document, each with a line anchor and excerpt.",
        "inputSchema": {
            "type": "object",
            "properties": {"doc_id": {"type": "string"}},
            "required": ["doc_id"],
        },
    },
    {
        "name": "resolve_source",
        "description": "Resolve a document id (and optional line) back to its public source URL and excerpt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_id": {"type": "string"},
                "line": {"type": "integer", "minimum": 1},
            },
            "required": ["doc_id"],
        },
    },
]


def _tool_result(payload: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}]}


def dispatch(method: str, params: dict[str, Any] | None) -> dict[str, Any]:
    params = params or {}
    if method == "initialize":
        return {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}, "resources": {}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        }
    if method == "tools/list":
        return {"tools": TOOLS}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        try:
            if name == "search_documents":
                return _tool_result(
                    search_documents(str(arguments.get("query", "")), int(arguments.get("limit", 5)))
                )
            if name == "extract_thresholds":
                return _tool_result(extract_thresholds(str(arguments["doc_id"])))
            if name == "resolve_source":
                line = arguments.get("line")
                return _tool_result(
                    resolve_source(str(arguments["doc_id"]), int(line) if line is not None else None)
                )
        except (KeyError, ValueError, FileNotFoundError) as exc:
            return {"content": [{"type": "text", "text": f"ERROR: {exc}"}], "isError": True}
        return {"content": [{"type": "text", "text": f"ERROR: unknown tool {name}"}], "isError": True}
    if method == "resources/list":
        return {
            "resources": [
                {
                    "uri": f"policy://document/{doc.get('id')}",
                    "name": doc.get("title") or doc.get("id"),
                    "description": doc.get("url"),
                }
                for doc in load_corpus()
            ]
        }
    if method == "resources/read":
        uri = str(params.get("uri", ""))
        prefix = "policy://document/"
        if not uri.startswith(prefix):
            raise ValueError("unsupported resource uri")
        doc_id = uri[len(prefix) :]
        for doc in load_corpus():
            if doc.get("id") == doc_id:
                return {
                    "contents": [
                        {
                            "uri": uri,
                            "mimeType": "text/plain; charset=utf-8",
                            "text": _doc_text(doc),
                        }
                    ]
                }
        raise ValueError(f"unknown doc_id: {doc_id}")
    if method == "shutdown":
        return {}
    raise ValueError(f"unknown method: {method}")


_OUT: io.TextIOBase | None = None


def _write(message: dict[str, Any]) -> None:
    # Always emit UTF-8 regardless of the host locale; see _utf8_streams().
    out = _OUT if _OUT is not None else sys.stdout
    out.write(json.dumps(message, ensure_ascii=False) + "\n")
    out.flush()


def _utf8_streams() -> tuple[io.TextIOBase, io.TextIOBase]:
    """Wrap the binary stdin/stdout as UTF-8 text.

    Without this the streams follow the host locale (for example GBK on a
    Chinese Windows machine that has no PYTHONUTF8 / PYTHONIOENCODING set),
    and any Chinese policy text breaks the JSON round trip.
    """
    stdin = io.TextIOWrapper(sys.stdin.buffer, encoding="utf-8", errors="strict", newline="")
    stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="strict", newline="")
    return stdin, stdout


def main() -> int:
    global _OUT
    stdin, stdout = _utf8_streams()
    _OUT = stdout
    for raw in stdin:
        line = raw.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError as exc:
            _write({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}})
            continue
        request_id = request.get("id")
        method = str(request.get("method", ""))
        params = request.get("params") or {}
        try:
            result = dispatch(method, params)
            response = {"jsonrpc": "2.0", "id": request_id, "result": result}
        except Exception as exc:  # noqa: BLE001 - MCP boundary must not crash the host
            response = {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32603, "message": str(exc)},
            }
        _write(response)
        if method == "shutdown":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
