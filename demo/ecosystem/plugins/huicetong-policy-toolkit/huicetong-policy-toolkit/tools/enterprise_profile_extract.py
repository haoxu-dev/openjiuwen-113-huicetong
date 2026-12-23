# -*- coding: utf-8 -*-
"""惠策通·企业画像抽取工具。"""
from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from typing import Any

NUMERIC_SPECS: list[dict[str, Any]] = [
    {"field": "employees", "unit_wan": False, "integer": True,
     "patterns": [r"(?:从业人数|员工|职工|人员|人数)[约为是达共]?\s*{num}\s*(?:人|名|位)",
                  r"{num}\s*(?:多|余)?\s*(?:人|名|位)\s*(?:员工|职工|团队)?",
                  r"(?:员工|职工|团队)\s*(?:有|约|大概|共|不足|超过|至少)?\s*{num}\s*(?:多|余)?\s*(?:人|名|位)"]},
    {"field": "assets_wan", "unit_wan": True, "integer": False,
     "patterns": [r"资产总额[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)?",
                  r"(?:资产|总资产)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)",
                  r"{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)\s*(?:的)?(?:资产|总资产)"]},
    {"field": "taxable_income_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:年)?应纳税所得额[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)?",
                  r"(?<!净)(?<!营业)(?<!毛)(?:年)?利润(?:总额|额)?[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)"]},
    {"field": "annual_sales_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?<!营业外)(?<!其他)(?<!补贴)(?:年)?(?:销售额|营业收入|营收|收入)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)?",
                  r"{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)\s*(?:的)?(?:销售额|营业收入|营收|收入)"]},
    {"field": "rd_expense_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:研发费用|研发投入|研发支出|R&D费用)[约为是达共]?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)"]},
    {"field": "six_taxes_actual_wan", "unit_wan": True, "integer": False,
     "patterns": [r"(?:六税两费|附加税费)[约为是达共]?\s*(?:实际)?(?:应纳|缴纳)?(?:税额)?\s*{num}\s*(?:多|余)?\s*(?:亿元|亿|万元|万|元)?"]},
]
NUM_RE = r"(\d+(?:\.\d+)?)"
_NUM_QUAL = r"(?:约为|大概|大约|约|为|是|达|共|不足|不到|不满|超过|多于|至少|不超过|近|差不多)?"
NEG_RE = re.compile(r"不是|不属于|并非|非|未|没有|没|不是|不予|不再|还没|尚未|不具备|不构成|不为|未转化|未形成")

BOOL_SPECS: list[dict[str, Any]] = [
    {"field": "is_tech_sme", "keywords": ["科技型中小企业", "科技型中小企业库", "入库科技型"]},
    {"field": "is_ic_or_machine_tool",
     "keywords": ["集成电路企业", "工业母机企业", "集成电路和工业母机"]},
    {"field": "is_innovative_sme", "keywords": ["创新型中小企业"]},
    {"field": "is_specialised_sme", "keywords": ["专精特新中小企业", "专精特新"]},
]
INTANGIBLE_KW = "无形资产"
INTANGIBLE_NEG = re.compile(
    r"(?:未|没有|没|不|尚未)\s*(?:形成|转化(?:为|成)?|转成)\s*" + INTANGIBLE_KW
)
INTANGIBLE_POS = re.compile(
    r"(?<!未)(?<!没有)(?<!没)(?<!不)(?<!尚未)形?成(?:了)?\s*" + INTANGIBLE_KW
    + r"|(?<!未)(?<!没有)(?<!没)(?<!不)(?<!尚未)转化(?:为|成)?\s*" + INTANGIBLE_KW
)
_PLAN_BEFORE_RE = re.compile(
    r"(?:拟|计划|打算|准备|希望|争取|预计|预期|明年|未来|将于?|想要|考虑)"
    r"(?:明年|今年|今后|未来|在|\d+年)?(?:申报|申请|办理|开展|形成|成为|取得|进行)?\s*$"
)

TAXPAYER_SMALL = re.compile(r"小规模纳税人|增值税小规模|小规模")
TAXPAYER_GENERAL = re.compile(r"一般纳税人|增值税一般纳税?人|一般纳税人")
TAXPAYER_NEG_BEFORE_RE = re.compile(
    r"(?:不是|并非|不属于|不为|非|未|没有|没|尚未|不具备|不构成|不予|不再)\s*(?:增值税)?\s*$"
)
BOOL_NEG_BEFORE_RE = re.compile(
    r"(?:不是|并非|不属于|非|未|没有|没|尚未|还没|不具备|不构成|不予|不再|无)\s*"
    r"(?:被)?(?:入库|认定|通过|获得|取得|成为|列入|纳入|评上)?\s*$"
)

UNIT_WAN_RE = re.compile(r"(亿元|亿|万元|万|元)$")


def _parse_num(tok: str) -> float | int | None:
    try:
        v = float(tok)
    except (ValueError, OverflowError):
        return None
    if not math.isfinite(v):
        return None
    return int(v) if v == int(v) else v


def _approx_hit(text: str, m: re.Match) -> bool:
    """仅检查紧邻数值前后的约数/上下界修饰，避免把“近3年”误算到后面的 500 万元。"""
    if m.lastindex and m.lastindex >= 1:
        ns, ne = m.start(1), m.end(1)
    else:
        ns, ne = m.start(), m.end()
    before_in = text[m.start():ns]
    after_in = text[ne:min(len(text), ne + 4)]
    return bool(
        APPROX_PREFIX_RE.search(before_in)
        or APPROX_SUFFIX_RE.search(after_in)
        or re.match(r"^\s*(?:以上|以内|以下|左右|出头|多|余)", after_in)
        or re.search(r"(?:不足|不到|不满|超过|多于|至少|不超过|大概|大约|近|差不多)\s*$", before_in)
    )


def _bool_kw_uncertain(text: str, idx: int) -> bool:
    return bool(_PLAN_BEFORE_RE.search(text[max(0, idx - 16):idx]))


def _unit_from_match(matched: str) -> str:
    m = re.search(r"(亿元|亿|万元|万|元|人|名|位)\s*$", matched)
    return m.group(1) if m else ""


def _convert_number(value: float | int, unit: str, unit_wan: bool) -> float | int:
    if not unit_wan or not unit:
        return value
    if unit in ("亿元", "亿"):
        return round(value * 10000.0, 6)
    if unit == "元":
        return round(value / 10000.0, 6)
    return value  # 万元/万 原值；人/名/位不换算


def _bool_kw_negated(text: str, idx: int) -> bool:
    before = text[max(0, idx - 12):idx]
    return bool(BOOL_NEG_BEFORE_RE.search(before))


def _taxpayer_occurrences(text: str, pattern: re.Pattern) -> tuple[bool, bool]:
    pos = neg = False
    for m in pattern.finditer(text):
        before = text[max(0, m.start() - 10):m.start()]
        if TAXPAYER_NEG_BEFORE_RE.search(before):
            neg = True
        else:
            pos = True
    return pos, neg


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


def extract(text: str) -> ExtractResult:
    res = ExtractResult()
    profile: dict[str, Any] = {f: None for f in ALL_FIELDS}

    for spec in NUMERIC_SPECS:
        fname = spec["field"]
        for pat in spec["patterns"]:
            rx = re.compile(pat.replace("[约为是达共]?", _NUM_QUAL).replace("{num}", NUM_RE))
            m = rx.search(text)
            if not m:
                continue
            val = _parse_num(m.group(1))
            if val is None:
                continue
            unit = _unit_from_match(m.group(0))
            val = _convert_number(val, unit, bool(spec.get("unit_wan")))
            if spec.get("integer") and isinstance(val, float) and val.is_integer():
                val = int(val)
            approx = _approx_hit(text, m)
            profile[fname] = val
            res.evidence_spans[fname] = m.group(0).strip()
            if approx:
                res.approximate_fields.append(fname)
            break

    for spec in BOOL_SPECS:
        fname = spec["field"]
        for kw in spec["keywords"]:
            occ = [m.start() for m in re.finditer(re.escape(kw), text)]
            if not occ:
                continue
            negated = [i for i in occ if _bool_kw_negated(text, i)]
            uncertain = [i for i in occ if _bool_kw_uncertain(text, i)]
            positive = [i for i in occ if i not in negated and i not in uncertain]
            if positive:
                idx = positive[0]
                profile[fname] = True
                res.evidence_spans[fname] = text[max(0, idx - 4):idx + len(kw)].strip()
            elif negated:
                idx = negated[0]
                profile[fname] = False
                res.negations.append({"field": fname,
                                      "span": text[max(0, idx - 8):idx + len(kw) + 4],
                                      "effect": "否定词命中，判 false"})
                res.evidence_spans[fname] = text[max(0, idx - 8):idx + len(kw)].strip()
            else:
                # 计划/拟/预计类表述不当作既定资质，留 None 待确认
                continue
            break

    m_neg = INTANGIBLE_NEG.search(text)
    if m_neg:
        profile["rd_intangible"] = False
        res.evidence_spans["rd_intangible"] = m_neg.group(0).strip()
        res.negations.append({"field": "rd_intangible", "span": m_neg.group(0).strip(),
                              "effect": "「未形成/未转化为无形资产」判 false"})
    else:
        for m_pos in INTANGIBLE_POS.finditer(text):
            if _bool_kw_uncertain(text, m_pos.start()):
                continue
            profile["rd_intangible"] = True
            res.evidence_spans["rd_intangible"] = m_pos.group(0).strip()
            break

    small_pos, small_neg = _taxpayer_occurrences(text, TAXPAYER_SMALL)
    general_pos, general_neg = _taxpayer_occurrences(text, TAXPAYER_GENERAL)
    if small_pos and general_pos:
        m_small = TAXPAYER_SMALL.search(text)
        res.negations.append({"field": "vat_taxpayer", "span": "同时出现小规模与一般纳税人",
                              "effect": "身份冲突，留 null 待人工确认"})
        if m_small:
            res.evidence_spans["vat_taxpayer"] = m_small.group(0).strip()
    elif small_pos:
        profile["vat_taxpayer"] = "小规模"
        res.evidence_spans["vat_taxpayer"] = TAXPAYER_SMALL.search(text).group(0).strip()
    elif general_pos:
        profile["vat_taxpayer"] = "一般纳税人"
        res.evidence_spans["vat_taxpayer"] = TAXPAYER_GENERAL.search(text).group(0).strip()
    elif small_neg and not general_neg:
        # “不是小规模纳税人”在二选一口径下按一般纳税人处理，并记录否定
        profile["vat_taxpayer"] = "一般纳税人"
        res.evidence_spans["vat_taxpayer"] = "不是小规模纳税人 → 一般纳税人"
        res.negations.append({"field": "vat_taxpayer", "span": "非小规模纳税人",
                              "effect": "否定小规模，按一般纳税人处理"})
    elif general_neg and not small_neg:
        profile["vat_taxpayer"] = "小规模"
        res.evidence_spans["vat_taxpayer"] = "不是一般纳税人 → 小规模"
        res.negations.append({"field": "vat_taxpayer", "span": "非一般纳税人",
                              "effect": "否定一般纳税人，按小规模处理"})
    elif small_neg and general_neg:
        res.negations.append({"field": "vat_taxpayer", "span": "两类身份均被否定",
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
        if not isinstance(text, str) or not text.strip():
            raise ValueError("text 参数不能为空")
        return extract_dict(text)


if __name__ == "__main__":
    """CLI 入口：从 stdin 读 JSON，输出到 stdout；错误走 stderr 且非零退出码。"""
    try:
        input_data = json.load(sys.stdin)
        tool = EnterpriseProfileExtractTool()
        result = tool.run(input_data)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    except Exception as e:
        json.dump({"error": str(e)}, sys.stderr, ensure_ascii=False)
        sys.exit(1)