# -*- coding: utf-8 -*-
"""惠策通·引用审计工具。"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORPUS_PATH = Path(__file__).with_name("corpus.json")

SUPPORTED, PARTIAL, UNSUPPORTED = "有依据", "部分有依据", "无依据"

RE_NUM_TOKEN = re.compile(
    r"\d+(?:\.\d+)?(?:\s*(?:%|％|万元|万人|亿元|元|人|年|月|日|号|户|项|条|款))?")
_CORPUS_UNIT_AFTER_RE = re.compile(
    r"\s*(%|％|万元|万人|亿元|元|人|年|月|日|号|户|项|条|款|个|名|位)?"
)
RE_SENT_SPLIT = re.compile(r"[。！？；\n]+")

POLICY_ALIASES: dict[str, list[str]] = {
    "小型微利企业": ["小型微利企业"],
    "小微企业": ["小型微利企业", "小微企业", "小微"],
    "小规模纳税人": ["小规模纳税人"],
    "个体工商户": ["个体工商户"],
    "六税两费": ["资源税", "城市维护建设税", "印花税"],
    "加计扣除": ["加计扣除"],
    "研发费用": ["研发费用"],
    "免征增值税": ["免征增值税"],
    "减半征收": ["减半征收"],
    "资源税": ["资源税"],
    "城市维护建设税": ["城市维护建设税"],
    "房产税": ["房产税"],
    "城镇土地使用税": ["城镇土地使用税"],
    "印花税": ["印花税"],
    "耕地占用税": ["耕地占用税"],
    "教育费附加": ["教育费附加"],
    "个人所得税": ["个人所得税"],
    "企业所得税": ["企业所得税"],
    "增值税": ["增值税"],
    "科技型中小企业": ["科技型中小企业"],
    "集成电路": ["集成电路"],
    "工业母机": ["工业母机"],
    "专精特新": ["专精特新"],
    "创新型中小企业": ["创新型中小企业"],
    "优质中小企业": ["优质中小企业"],
    "研发费用加计扣除": ["加计扣除"],
}
RE_DOC_NO_TOKEN = re.compile(
    r"(20\d{2}年第\s*\d+\s*号|[\u4e00-\u9fa5]{1,12}〔\s*\d{4}\s*〕\s*\d+\s*号)")
RE_DOCNO_PARTS = re.compile(r"(20\d{2})年(?:第)?\s*(\d+)\s*号|〔\s*(\d{4})\s*〕\s*(\d+)\s*号")


@dataclass
class CorpusLine:
    doc_id: str
    line_no: int
    text: str
    url: str


class Corpus:
    def __init__(self, path: Path | None = None) -> None:
        raw = json.loads((path or CORPUS_PATH).read_text(encoding="utf-8"))
        self.lines: list[CorpusLine] = []
        for doc_id, doc in raw.items():
            for i, ln in enumerate(doc["lines"], 1):
                self.lines.append(CorpusLine(doc_id, i, ln.strip(), doc["url"]))

    def find_number(self, token: str) -> list[dict[str, Any]]:
        """数字回查：同一数值且单位一致才命中（100亿元 != 100万元，10人 != 10号/10月）。"""
        nm = re.match(r"\s*(\d+(?:\.\d+)?)\s*(.*?)\s*$", token)
        if not nm:
            return []
        num = nm.group(1)
        token_unit = nm.group(2).strip().replace("％", "%")
        hits = []
        for cl in self.lines:
            for m in re.finditer(r"(?<![\d.])" + re.escape(num) + r"(?![\d.])", cl.text):
                um = _CORPUS_UNIT_AFTER_RE.match(cl.text, m.end())
                corpus_unit = (um.group(1) or "").strip().replace("％", "%") if um else ""
                if token_unit:
                    if corpus_unit != token_unit:
                        continue
                hits.append({"anchor": f"{cl.doc_id}#L{cl.line_no}",
                             "text": cl.text, "url": cl.url,
                             "matched_token": token,
                             "unit_in_corpus": corpus_unit})
                break
        return hits

    def find_keyword(self, keyword: str) -> list[dict[str, Any]]:
        hits = []
        for cl in self.lines:
            if keyword in cl.text:
                hits.append({"anchor": f"{cl.doc_id}#L{cl.line_no}",
                             "text": cl.text, "url": cl.url,
                             "matched_token": keyword})
        return hits


@dataclass
class SentenceAudit:
    index: int
    text: str
    numbers: list[dict[str, Any]] = field(default_factory=list)
    policy_refs: list[dict[str, Any]] = field(default_factory=list)
    verdict: str = UNSUPPORTED
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"index": self.index, "text": self.text,
                "verdict": self.verdict, "numbers": self.numbers,
                "policy_refs": self.policy_refs, "reasons": self.reasons}


def split_sentences(text: str) -> list[str]:
    parts = [s.strip() for s in RE_SENT_SPLIT.split(text)]
    return [s for s in parts if s]


def _normalize_num_token(tok: str) -> str:
    """统一百分号写法。"""
    return tok.replace("％", "%")


def audit_sentence(corpus: Corpus, idx: int, sent: str) -> SentenceAudit:
    sa = SentenceAudit(index=idx, text=sent)
    doc_no_spans = [(m.start(), m.end()) for m in RE_DOC_NO_TOKEN.finditer(sent)]

    def in_docno(pos: int) -> bool:
        return any(a <= pos < b for a, b in doc_no_spans)

    for m in RE_NUM_TOKEN.finditer(sent):
        if in_docno(m.start()):
            continue
        tok = _normalize_num_token(m.group(0).strip())
        if not re.match(r"\d", tok):
            continue
        hits = corpus.find_number(tok)
        sa.numbers.append({"token": tok, "found": bool(hits),
                           "evidence": hits[:2]})
    remaining = sent
    for alias in sorted(POLICY_ALIASES, key=len, reverse=True):
        if alias in remaining:
            hits = []
            for kw in POLICY_ALIASES[alias]:
                hits = corpus.find_keyword(kw)
                if hits:
                    break
            sa.policy_refs.append({"alias": alias, "found": bool(hits),
                                    "evidence": hits[:2]})
            remaining = remaining.replace(alias, "·" * len(alias))
    for m in RE_DOC_NO_TOKEN.finditer(sent):
        token = m.group(0).strip()
        pm = RE_DOCNO_PARTS.search(token)
        year, no = (pm.group(1), pm.group(2)) if pm.group(1) else (pm.group(3), pm.group(4))
        hits = corpus.find_keyword(f"{year}年第{no}号") or \
            corpus.find_keyword(f"{year}年第 {no}号") or \
            corpus.find_keyword(f"{year}年{no}号") or \
            corpus.find_keyword(token)
        sa.policy_refs.append({"alias": token, "found": bool(hits),
                              "evidence": hits[:2]})

    n_total = len(sa.numbers) + len(sa.policy_refs)
    n_found = sum(1 for x in sa.numbers if x["found"]) + \
        sum(1 for x in sa.policy_refs if x["found"])
    if n_total == 0:
        sa.verdict = SUPPORTED if not re.search(r"\d", sent) else PARTIAL
        if re.search(r"\d", sent) and n_total == 0:
            sa.reasons.append("句中出现数字但未按数字形态识别（可能是文号/序号），人工确认")
        return sa
    if n_found == n_total:
        sa.verdict = SUPPORTED
    elif n_found == 0:
        sa.verdict = UNSUPPORTED
        sa.reasons = [f"数字「{x['token']}」在语料中无同值条款" for x in sa.numbers if not x["found"]] + \
                     [f"政策名「{x['alias']}」在语料中无命中" for x in sa.policy_refs if not x["found"]]
    else:
        sa.verdict = PARTIAL
        sa.reasons = [f"数字「{x['token']}」在语料中无同值条款" for x in sa.numbers if not x["found"]] + \
                     [f"政策名「{x['alias']}」在语料中无命中" for x in sa.policy_refs if not x["found"]]
    return sa


def audit_text(text: str) -> dict[str, Any]:
    corpus = Corpus()
    sents = split_sentences(text)
    audits = [audit_sentence(corpus, i, s) for i, s in enumerate(sents, 1)]
    unsupported = [a.to_dict() for a in audits if a.verdict == UNSUPPORTED]
    partial = [a.to_dict() for a in audits if a.verdict == PARTIAL]
    by_verdict: dict[str, int] = {}
    for a in audits:
        by_verdict[a.verdict] = by_verdict.get(a.verdict, 0) + 1
    return {
        "sentences": [a.to_dict() for a in audits],
        "unsupported_sentences": unsupported,
        "partial_sentences": partial,
        "summary": {"sentence_count": len(audits), "by_verdict": by_verdict,
                   "unsupported_count": len(unsupported)},
        "scope_note": "语料仅含 9 份 gov.cn 文件；语料之外的真实政策会被标无依据，"
                      "这是范围限制而非造假判定。数字回查要求数值与单位同时一致。",
        "disclaimer": "只作申报前参考，不替代主管部门意见。",
    }


TOOL_NAME = "citation_audit"
DESCRIPTION = "审计回答中的数字和政策名称，检查是否有语料库依据"
PARAMETERS = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "待审计的回答文本"}
    },
    "required": ["text"]
}


class CitationAuditTool:
    """引用审计工具类。"""

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        """执行审计。"""
        text = payload.get("text", "")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text 参数不能为空")
        return audit_text(text)


if __name__ == "__main__":
    """CLI 入口：从 stdin 读 JSON，输出到 stdout；错误走 stderr 且非零退出码。"""
    try:
        input_data = json.load(sys.stdin)
        tool = CitationAuditTool()
        result = tool.run(input_data)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    except Exception as e:
        json.dump({"error": str(e)}, sys.stderr, ensure_ascii=False)
        sys.exit(1)