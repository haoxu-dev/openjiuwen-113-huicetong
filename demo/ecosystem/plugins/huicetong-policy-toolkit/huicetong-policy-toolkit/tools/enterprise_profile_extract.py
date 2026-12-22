# -*- coding: utf-8 -*-
"""惠策通·企业画像抽取工具。"""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from typing import Any

NUMERIC_SPECS: list[dict[str, Any]] = [
    {"field": "employees", "unit_wan": False, "integer": True,
     "patterns": [r"(?:从业人数|员工|职工|人员|人数)[约为是达共]?\s*{num}\s*(?:人|名|位)?",
                  r"{num}\s*(?:多|余)?\s*(?:人|名|位)\s*(?:员工|职工|团队)?",
                  r"(?:员工|职工|团队)\s*(?:有|约|大概|共)?\s*{num}\s*(?:多|余)?\s*(?:人|名|位)"]},
    {"field": "assets_wan", "unit_wan": True, "integer": False,
     "patterns": [r"资产总额[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)?",
                  r"(?:资产|总资产)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)",
                  r"{num}\s*(?:多|余)?\s*(?:万元|万|元)\s*(?:的)?(?:资产|总资产)"]},
    {"field": "taxable_income_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:年)?应纳税所得额[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)?",
                  r"(?:年)?利润(?:总额|额)?[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)"]},
    {"field": "annual_sales_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:年)?(?:销售额|营业收入|营收|收入)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)?",
                  r"{num}\s*(?:多|余)?\s*(?:万元|万|元)\s*(?:的)?(?:销售额|营业收入|营收|收入)"]},
    {"field": "rd_expense_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:研发费用|研发投入|研发支出|R&D费用)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)?"]},
    {"field": "six_taxes_actual_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:六税两费|附加税费)[约为是达共]?\s*(?:实际)?(?:应纳|缴纳)?[税额]?\s*{num}\s*(?:多|余)?\s*(?:万元|万|元)?"]},
]
NUM_RE = r"(\d+(?:\.\d+)?)"
NEG_RE = re.compile(r"未|没有|没|不是|不属于|非|不予|不再|还没|尚未")

BOOL_SPECS: list[dict[str, Any]] = [
    {"field": "is_tech_sme", "keywords": ["科技型中小企业", "科技型中小企业库", "入库科技型"]},
    {"field": "is_ic_or_machine_tool",
     "keywords": ["集成电路企业", "工业母机企业", "集成电路和工业母机"]},
    {"field": "is_innovative_sme", "keywords": ["创新型中小企业"]},
    {"field": "is_specialised_sme", "keywords": ["专精特新中小企业", "专精特新"]},
]
INTANGIBLE_KW = "无形资产"
INTANGIBLE_NEG = re.compile(r"(?:未|没有|没|不|尚未)\s*形?成\s*" + INTANGIBLE_KW)
INTANGIBLE_POS = re.compile(r"(?<!未)(?<!没有)(?<!没)(?<!不)(?<!尚未)形?成\s*" + INTANGIBLE_KW
                            + r"|转化(?:为|成)?\s*" + INTANGIBLE_KW)

TAXPAYER_SMALL = re.compile(r"小规模纳税人|增值税小规模|小规模")
TAXPAYER_GENERAL = re.compile(r"一般纳税人|增值税一般纳税?人|一般纳税人")

UNIT_WAN_RE = re.compile(r"(万元|万|元)$")


@dataclass
class ExtractResult:
    profile: dict[str, Any] = field(default_factory=dict)
    approximate_fields: list[str] = field(default_factory=list)
    negations: list[dict[str, Any]] = field(default_factory=list)
    evidence_spans: dict[str, str] = field(default_factory=dict)
    missing_fields: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"profile": self.profile,
                "approximate_fields": self.approximate_fields,
                "negations": self.negations,
                "evidence_spans": self.evidence_spans,
                "missing_fields": self.missing_fields,
                "disclaimer": "规则抽取结果，字段最终以企业账载与主管部门口径为准；"
                             "只作申报前参考。"}


ALL_FIELDS = ([s["field"] for s in NUMERIC_SPECS]
              + [s["field"] for s in BOOL_SPECS]
              + ["rd_intangible", "vat_taxpayer"])

APPROX_PREFIX_RE = re.compile(r"约|大概|大约|近|差不多")
APPROX_SUFFIX_RE = re.compile(r"多|余|左右|出头")


def _approx_hit(text: str, m: re.Match) -> bool:
    """数值前缀或后缀任一约数修饰命中即视为约数。"""
    seg_start = max(0, m.start() - 10)
    prefix = re.sub(r"[，。、；：\s]+", "", text[seg_start:m.start()])
    suffix = text[m.end():m.end() + 2]
    return bool(APPROX_PREFIX_RE.search(prefix) or APPROX_SUFFIX_RE.search(suffix))


def _parse_num(tok: str) -> float:
    v = float(tok)
    return int(v) if v == int(v) else v


def _has_negation(text: str, kw_start: int, window: int = 6) -> bool:
    """关键词前 window 字内是否出现否定词。"""
    seg = text[max(0, kw_start - window):kw_start]
    return bool(NEG_RE.search(seg))


def _is_negated(text: str, kw_start: int, window: int = 10) -> bool:
    """关键词是否被否定。"""
    before = text[max(0, kw_start - window):kw_start]
    if NEG_RE.search(before):
        return True
    m = re.search(r"(是|为|已|获得|入库|认定|通过|属于)\s*$", before)
    if m:
        pre_hint = before[:m.start()]
        if NEG_RE.search(pre_hint) or re.search(r"不\s*$|没\s*$|未\s*$|非\s*$", pre_hint):
            return True
    after = text[kw_start:kw_start + 10]
    if re.search(r"(还没|尚未|未|没有|没)\s*(认定|通过|入库|获得|取得|评上|申报)", after):
        return True
    return False


def _has_pos_hint(text: str, kw_start: int) -> bool:
    """关键词前是否紧跟肯定提示词，且整体未被否定。"""
    before = text[max(0, kw_start - 8):kw_start]
    m = re.search(r"(是|为|已|获得|入库|认定|通过|属于)\s*$", before)
    if not m:
        return False
    pre_hint = before[:m.start()]
    if NEG_RE.search(pre_hint) or re.search(r"不\s*$|没\s*$|未\s*$|非\s*$", pre_hint):
        return False
    return True


def extract(text: str) -> ExtractResult:
    res = ExtractResult()
    profile: dict[str, Any] = {f: None for f in ALL_FIELDS}

    for spec in NUMERIC_SPECS:
        fname = spec["field"]
        for pat in spec["patterns"]:
            rx = re.compile(pat.replace("{num}", NUM_RE))
            m = rx.search(text)
            if not m:
                continue
            val = _parse_num(m.group(1))
            approx = _approx_hit(text, m)
            profile[fname] = val
            res.evidence_spans[fname] = m.group(0).strip()
            if approx:
                res.approximate_fields.append(fname)
            break

    for spec in BOOL_SPECS:
        fname = spec["field"]
        for kw in spec["keywords"]:
            idx = text.find(kw)
            if idx < 0:
                continue
            if _has_pos_hint(text, idx):
                profile[fname] = True
                res.evidence_spans[fname] = text[max(0, idx - 4):idx + len(kw)].strip()
                continue
            if _is_negated(text, idx):
                profile[fname] = False
                res.negations.append({"field": fname, "span": text[max(0, idx - 8):idx + len(kw) + 4],
                                      "effect": "否定词命中，判 false"})
                res.evidence_spans[fname] = text[max(0, idx - 8):idx + len(kw)].strip()
            else:
                profile[fname] = True
                res.evidence_spans[fname] = text[max(0, idx - 4):idx + len(kw)].strip()
            break

    m_neg = INTANGIBLE_NEG.search(text)
    if m_neg:
        profile["rd_intangible"] = False
        res.evidence_spans["rd_intangible"] = m_neg.group(0).strip()
        res.negations.append({"field": "rd_intangible", "span": m_neg.group(0).strip(),
                              "effect": "「未形成无形资产」判 false"})
    else:
        m_pos = INTANGIBLE_POS.search(text)
        if m_pos:
            profile["rd_intangible"] = True
            res.evidence_spans["rd_intangible"] = m_pos.group(0).strip()

    m_small = TAXPAYER_SMALL.search(text)
    m_general = TAXPAYER_GENERAL.search(text)
    if m_small and not m_general:
        profile["vat_taxpayer"] = "小规模"
        res.evidence_spans["vat_taxpayer"] = m_small.group(0).strip()
    elif m_general and not m_small:
        profile["vat_taxpayer"] = "一般纳税人"
        res.evidence_spans["vat_taxpayer"] = m_general.group(0).strip()
    elif m_small and m_general:
        seg = text
        if re.search(r"不是\s*一般纳税人|非\s*一般纳税人", seg):
            profile["vat_taxpayer"] = "小规模"
            res.evidence_spans["vat_taxpayer"] = "不是一般纳税人 → 小规模"
        else:
            res.negations.append({"field": "vat_taxpayer", "span": "同时出现小规模与一般纳税人",
                                  "effect": "身份冲突，留 null 待人工确认"})

    res.profile = profile
    res.missing_fields = sorted(k for k, v in profile.items() if v is None)
    return res


def extract_dict(text: str) -> dict[str, Any]:
    return extract(text).to_dict()


TOOL_NAME = "enterprise_profile_extract"
DESCRIPTION = "从自由中文文本抽取企业画像，支持数值、布尔字段和否定词判定"
PARAMETERS = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "企业描述文本"}
    },
    "required": ["text"]
}


class EnterpriseProfileExtractTool:
    """企业画像抽取工具类。"""

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        """执行抽取。"""
        text = payload.get("text", "")
        if not text:
            raise ValueError("text 参数不能为空")
        return extract_dict(text)


if __name__ == "__main__":
    """CLI 入口：从 stdin 读 JSON，输出到 stdout。"""
    try:
        input_data = json.load(sys.stdin)
        tool = EnterpriseProfileExtractTool()
        result = tool.run(input_data)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    except Exception as e:
        json.dump({"error": str(e)}, sys.stdout, ensure_ascii=False)