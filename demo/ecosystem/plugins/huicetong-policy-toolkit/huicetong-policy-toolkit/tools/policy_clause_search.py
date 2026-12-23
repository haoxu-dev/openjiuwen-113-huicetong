# -*- coding: utf-8 -*-
"""惠策通·政策条款检索工具。"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORPUS_PATH = Path(__file__).with_name("corpus.json")

RE_DOC_NO = re.compile(r"公告\s*20\d{2}年第\s*\d+号")


@dataclass
class Article:
    """原文里的一行条款，带定位。"""
    doc_id: str
    line_no: int
    text: str
    url: str
    page_title: str
    doc_no: str

    @property
    def anchor(self) -> str:
        return f"{self.doc_id}#L{self.line_no}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "line_no": self.line_no,
            "anchor": self.anchor,
            "doc_no": self.doc_no,
            "page_title": self.page_title,
            "text": self.text,
            "url": self.url,
        }


@dataclass
class Hit:
    """一条命中：条款 + 命中的词 + 位置。"""
    article: Article
    matched_terms: list[str] = field(default_factory=list)
    score: int = 0

    def to_dict(self) -> dict[str, Any]:
        d = self.article.to_dict()
        d["matched_terms"] = self.matched_terms
        d["score"] = self.score
        return d


class Corpus:
    """政策原文语料库。"""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or CORPUS_PATH
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self.articles: list[Article] = []
        for doc_id, doc in raw.items():
            lines = doc["lines"]
            doc_no = ""
            for ln in lines[:4]:
                m = RE_DOC_NO.search(ln)
                if m:
                    doc_no = ln.strip()
                    break
            for i, text in enumerate(lines, 1):
                self.articles.append(Article(
                    doc_id=doc_id,
                    line_no=i,
                    text=text.strip(),
                    url=doc["url"],
                    page_title=doc.get("page_title", ""),
                    doc_no=doc_no or doc_id,
                ))
        self.doc_ids = list(raw.keys())

    def docs_of(self, doc_id: str | None = None) -> list[Article]:
        if doc_id is None:
            return self.articles
        return [a for a in self.articles if a.doc_id == doc_id]

    def stats(self) -> dict[str, int]:
        per_doc: dict[str, int] = {}
        for a in self.articles:
            per_doc[a.doc_id] = per_doc.get(a.doc_id, 0) + 1
        return {"docs": len(self.doc_ids), "lines": len(self.articles),
                "per_doc": per_doc}


def tokenize(query: str) -> list[str]:
    """把查询串拆成词（忽略纯标点片段）。"""
    raw_parts = [p for p in re.split(r"[\s,，、;；/]+", query.strip()) if p]
    terms: list[str] = []
    for p in raw_parts:
        if not any(ch.isalnum() for ch in p):
            continue
        terms.append(p)
        for m in re.finditer(r"\d+(?:\.\d+)?(?:万|亿)?元?", p):
            tok = m.group(0)
            if tok not in terms and len(tok) >= 2:
                terms.append(tok)
    return terms


def search(corpus: Corpus, terms: list[str], doc_id: str | None = None,
           top: int = 5) -> list[Hit]:
    """逐词且匹配，按得分/文档/行号排序后全局截断 top 条。"""
    if not terms:
        return []
    hits: list[Hit] = []
    for art in corpus.docs_of(doc_id):
        matched: list[str] = []
        total = 0
        for t in terms:
            n = art.text.count(t)
            if n:
                matched.append(t)
                total += n
        if matched and len(matched) == len(terms):
            hits.append(Hit(article=art, matched_terms=matched,
                            score=len(matched) * 2 + total))
    hits.sort(key=lambda h: (-h.score, h.article.doc_id, h.article.line_no))
    return hits[:top]


def run_lookup(query: str = "", doc_id: str | None = None,
               top: int = 5) -> dict[str, Any]:
    """入口：返回检索报告（top 为全局返回条数上限）。"""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query 参数不能为空")
    if isinstance(top, bool) or not isinstance(top, int) or not (1 <= top <= 1000):
        raise ValueError("top 必须是 1..1000 的整数")
    if doc_id is not None:
        if not isinstance(doc_id, str) or not doc_id.strip():
            raise ValueError("doc_id 不能为空字符串（可选参数，省略表示全库）")
    corpus = Corpus()
    if doc_id is not None and doc_id not in corpus.doc_ids:
        raise ValueError(f"未知 doc_id：{doc_id}，可选：{', '.join(corpus.doc_ids)}")
    terms = tokenize(query)
    if not terms:
        raise ValueError("query 未包含有效关键词")
    hits = search(corpus, terms, doc_id=doc_id, top=top)
    return {
        "query": query,
        "terms": terms,
        "doc_filter": doc_id,
        "hits": [h.to_dict() for h in hits],
        "summary": corpus.stats() | {"hit_count": len(hits)},
    }


TOOL_NAME = "policy_clause_search"
DESCRIPTION = "从政策语料库中检索条款，支持关键词匹配和文档过滤"
PARAMETERS = {
    "type": "object",
    "properties": {
        "query": {"type": "string", "description": "查询关键词"},
        "doc_id": {"type": "string", "description": "可选，限定文档ID"},
        "top": {"type": "integer", "description": "返回结果数量，默认5", "default": 5}
    },
    "required": ["query"]
}


class PolicyClauseSearchTool:
    """政策条款检索工具类。"""

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        """执行检索。"""
        query = payload.get("query", "")
        doc_id = payload.get("doc_id")
        top = payload.get("top", 5)
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query 参数不能为空")
        return run_lookup(query=query, doc_id=doc_id, top=top)


if __name__ == "__main__":
    """CLI 入口：从 stdin 读 JSON，输出到 stdout；错误走 stderr 且非零退出码。"""
    try:
        input_data = json.load(sys.stdin)
        tool = PolicyClauseSearchTool()
        result = tool.run(input_data)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    except Exception as e:
        json.dump({"error": str(e)}, sys.stderr, ensure_ascii=False)
        sys.exit(1)