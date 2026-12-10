# -*- coding: utf-8 -*-
"""本地政策源巡检 / 正文抽取 / SimHash 去重的 DEMO 实现。

设计边界：只读指定目录里的 .txt / .pdf，处理文本先落本地，不联网、
不触碰政务系统、不代提交。重复政策用 SimHash 指纹识别，避免同一份
文件反复进入解析流水线。
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any


def simhash64(text: str) -> str:
    """64 位 SimHash：分词版，中文按 2-gram，英文/数字按连续串。"""
    tokens = re.findall(r"[A-Za-z0-9]+|[一-鿿]{2}", text)
    if not tokens:
        return format(hashlib.sha256(text.encode("utf-8")).digest()[0], "016x")
    counts: dict[str, int] = {}
    for token in tokens:
        counts[token] = counts.get(token, 0) + 1
    bits = [0] * 64
    for token, weight in counts.items():
        h = int.from_bytes(hashlib.sha256(token.encode("utf-8")).digest()[:8], "big")
        for i in range(64):
            bits[i] += weight if h & (1 << i) else -weight
    value = 0
    for i, b in enumerate(bits):
        if b >= 0:
            value |= 1 << i
    return format(value, "016x")


def source_id(path: Path, text: str) -> str:
    """稳定标识：文件名 + 正文 SimHash，正文变了会产生新版本。"""
    return hashlib.sha256(f"{path.name}|{simhash64(text)}".encode("utf-8")).hexdigest()[:16]


def watch_sources(directory: Path) -> list[Path]:
    """只扫描一层目录，只收 .txt / .pdf；不递归、不碰系统目录。"""
    directory = Path(directory)
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir()
                  if p.is_file() and p.suffix.lower() in (".txt", ".pdf"))


def extract_text(path: Path) -> tuple[str, dict[str, Any]]:
    """返回（正文, 抽取器信息）。PDF 优先 pypdf，失败则如实报错。"""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".txt":
        text = path.read_text(encoding="utf-8", errors="replace")
        return text, {"extractor": "text", "file": path.name}
    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(str(path))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
            if not text.strip():
                raise ValueError("PDF 无文本层（可能是扫描件，需人工 OCR）")
            return text, {"extractor": "pypdf", "file": path.name,
                          "pages": len(reader.pages)}
        except Exception as exc:
            return "", {"extractor": "pdf-failed", "file": path.name,
                        "error": str(exc)[:200]}
    raise ValueError(f"不支持的文件类型：{suffix}")


def incremental_ingest(paths: list[Path], db_path: Path) -> dict[str, Any]:
    """增量入库：已经存在的 SimHash 记为 duplicate，新正文才进入解析流水线。"""
    seen: dict[str, dict[str, Any]] = {}
    if Path(db_path).exists():
        try:
            seen = json.loads(Path(db_path).read_text(encoding="utf-8"))
        except Exception:
            seen = {}
    added: list[dict[str, Any]] = []
    duplicates: list[str] = []
    for path in paths:
        text, meta = extract_text(path)
        if not text.strip():
            continue
        sid = source_id(path, text)
        if sid in seen:
            duplicates.append(sid)
            continue
        seen[sid] = {
            "id": sid, "file": path.name, "simhash": simhash64(text),
            "extractor": meta["extractor"], "chars": len(text),
        }
        added.append(seen[sid])
    Path(db_path).write_text(json.dumps(seen, ensure_ascii=False, indent=2),
                             encoding="utf-8")
    return {"new": len(added), "duplicate": len(duplicates),
            "added": added, "duplicates": duplicates, "total": len(seen)}
