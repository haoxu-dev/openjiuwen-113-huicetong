# -*- coding: utf-8 -*-
"""惠策通·税收优惠测算工具。"""
from __future__ import annotations

import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORPUS_PATH = Path(__file__).with_name("corpus.json")

RE_PEOPLE = re.compile(r"从业人数不超过(\d+)人")
RE_ASSET = re.compile(r"资产总额不超过(\d+)万元")
RE_INCOME_CAP = re.compile(r"年度应纳税所得额不超过(\d+)万元")
RE_REDUCE_RATE = re.compile(r"减按(\d+(?:\.\d+)?)%(?:计入|计算)应纳税所得额")
RE_TAX_RATE = re.compile(r"按(\d+(?:\.\d+)?)%的税率缴纳企业所得税")
RE_CAP_TAX = re.compile(r"不超过(\d+)万元的部分")
RE_MONTH_SALES = re.compile(r"月销售额(\d+(?:\.\d+)?)万元以下")
RE_QUARTER_SALES = re.compile(r"季度销售额未超过(\d+(?:\.\d+)?)万元")
RE_REDUCED_RATE = re.compile(r"减按(\d+(?:\.\d+)?%)征收率征收增值税")
RE_ADD_PCT = re.compile(r"按照实际发生额的(\d+(?:\.\d+)?)%在税前(?:加计)?扣除")
RE_AMORT_PCT = re.compile(r"按照无形资产成本的(\d+(?:\.\d+)?)%在税前摊销")
RE_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")
RE_VALID_UNTIL = re.compile(r"(?:执行至|延续执行至|延长至)(\d{4})年(\d{1,2})月(\d{1,2})日"
                             r"|执行期限为\d{4}年\d{1,2}月\d{1,2}日至(\d{4})年(\d{1,2})月(\d{1,2})日")

STRONG, NEED, NA = "强匹配", "需确认", "不适用"
AMOUNT_TAX = "优惠后应纳税额（万元）"
AMOUNT_BASE = "加计扣除基数（万元）"
AMOUNT_EXEMPT = "免征销售额（万元）"


def _num(s: str) -> float:
    return float(s)


class Gate:
    """一个从原文抽出来的数值门槛，带锚点。"""

    def __init__(self, doc_id: str, line_no: int, pattern: re.Pattern,
                 label: str) -> None:
        self.pattern = pattern
        self.label = label
        self.doc_id = doc_id
        self.line_no = line_no

    @property
    def anchor(self) -> str:
        return f"{self.doc_id}#L{self.line_no}"

    def grab(self, corpus_lines: dict[str, list[str]]) -> float | None:
        for ln in corpus_lines.get(self.doc_id, []):
            m = self.pattern.search(ln)
            if m:
                g = m.group(1)
                return float(g.rstrip("%")) if g else None
        return None


class Corpus:
    def __init__(self, path: Path | None = None) -> None:
        raw = json.loads((path or CORPUS_PATH).read_text(encoding="utf-8"))
        self.lines: dict[str, list[str]] = {
            k: [l.strip() for l in v["lines"]] for k, v in raw.items()
        }
        self.url: dict[str, str] = {k: v["url"] for k, v in raw.items()}

    def line_text(self, doc_id: str, line_no: int) -> str:
        return self.lines[doc_id][line_no - 1]

    def evidence(self, doc_id: str, line_no: int, note: str) -> dict[str, Any]:
        return {"anchor": f"{doc_id}#L{line_no}", "text": self.line_text(doc_id, line_no),
                "url": self.url[doc_id], "note": note}


def find_line(lines: list[str], pattern: re.Pattern) -> int:
    """返回 pattern 首次命中的行号（1-based），没有则 -1。"""
    for i, ln in enumerate(lines, 1):
        if pattern.search(ln):
            return i
    return -1


@dataclass
class Profile:
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Profile":
        return cls(raw=d)

    def get(self, key: str) -> float | None:
        v = self.raw.get(key)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            return None
        try:
            fv = float(v)
        except (OverflowError, ValueError, TypeError):
            return None
        return fv if math.isfinite(fv) else None

    def flag(self, key: str) -> bool | None:
        v = self.raw.get(key)
        return bool(v) if isinstance(v, bool) else None


@dataclass
class Result:
    policy_key: str
    policy_name: str
    level: str
    amount_wan: float | None = None
    amount_label: str | None = None
    reason: str = ""
    missing: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"policy_key": self.policy_key, "policy_name": self.policy_name,
                "level": self.level, "amount_wan": self.amount_wan,
                "amount_label": self.amount_label, "reason": self.reason,
                "missing_fields": self.missing, "evidence": self.evidence}


def _corpus_num(lines: list[str], pattern: re.Pattern, doc: str, ln: int) -> float | None:
    if ln <= 0:
        return None
    m = re.search(pattern, lines[ln - 1]) if ln <= len(lines) else None
    if not m:
        return None
    return float(m.group(1).rstrip("%"))


def calc_small_micro_income_tax(corpus: Corpus, p: Profile) -> Result:
    """小型微利企业所得税（沿用 F2023-12 延续口径：≤300 万全额减按25%计入、20%税率）。"""
    key = "small_micro_income_tax"
    name = "小型微利企业所得税优惠"
    lines12 = corpus.lines["F2023-12"]
    l_rate = find_line(lines12, RE_REDUCE_RATE)
    l_trate = find_line(lines12, RE_TAX_RATE)
    l_income = find_line(lines12, RE_INCOME_CAP)
    l_people = find_line(lines12, RE_PEOPLE)
    l_asset = find_line(lines12, RE_ASSET)
    reduce_rate = _corpus_num(lines12, RE_REDUCE_RATE, "F2023-12", l_rate)
    tax_rate = _corpus_num(lines12, RE_TAX_RATE, "F2023-12", l_trate)
    income_cap = _corpus_num(lines12, RE_INCOME_CAP, "F2023-12", l_income)
    people_cap = _corpus_num(lines12, RE_PEOPLE, "F2023-12", l_people)
    asset_cap = _corpus_num(lines12, RE_ASSET, "F2023-12", l_asset)
    ev = [corpus.evidence("F2023-12", x, "小型微利企业门槛/计算方法原文")
          for x in (l_rate, l_trate, l_income, l_people, l_asset) if x > 0]

    income = p.get("taxable_income_wan")
    emp = p.get("employees")
    asset = p.get("assets_wan")
    missing = [k for k, v in (("taxable_income_wan", income), ("employees", emp),
                             ("assets_wan", asset)) if v is None]
    if missing or None in (reduce_rate, tax_rate, income_cap, people_cap, asset_cap):
        return Result(key, name, NEED, reason="画像字段或原文门槛不全，需确认",
                     missing=missing, evidence=ev)

    small = income <= income_cap and emp <= people_cap and asset <= asset_cap
    if not small:
        return Result(key, name, NA,
                     reason=f"应纳税所得额 {income:g} 万 / 从业 {emp:g} 人 / 资产 {asset:g} 万，"
                            f"超出小型微利企业口径（≤{income_cap:g} 万、≤{people_cap:g} 人、≤{asset_cap:g} 万）",
                     evidence=ev)
    amount = income * (reduce_rate / 100.0) * (tax_rate / 100.0)
    return Result(key, name, STRONG, amount_wan=round(amount, 4),
                  amount_label=AMOUNT_TAX,
                  reason=f"应纳税所得额 {income:g} 万满足三条件资格线（≤{income_cap:g} 万），"
                         f"减按 {reduce_rate:g}% 计入应纳税所得额、按 {tax_rate:g}% 税率，"
                         f"优惠后应纳税额 {amount:.2f} 万元",
                  evidence=ev)


def calc_vat(corpus: Corpus, p: Profile) -> list[Result]:
    """小规模纳税人增值税。"""
    key_e, key_r = "vat_exempt", "vat_reduced"
    name_e = "小规模纳税人月销售额10万以下免征增值税"
    name_r = "小规模纳税人3%征收率减按1%"
    l_month = find_line(corpus.lines["F2023-19"], RE_MONTH_SALES)
    l_red = find_line(corpus.lines["F2023-19"], RE_REDUCED_RATE)
    ev = [corpus.evidence("F2023-19", x, "小规模纳税人增值税减免原文")
          for x in (l_month, l_red) if x > 0]

    taxpayer = p.raw.get("vat_taxpayer")
    sales = p.get("annual_sales_wan")
    if taxpayer != "小规模":
        lvl = NA if taxpayer in ("一般纳税人",) else NEED
        return [Result(key_e, name_e, lvl, reason="非小规模纳税人或纳税人身份未确认",
                     missing=[] if taxpayer else ["vat_taxpayer"], evidence=ev),
                Result(key_r, name_r, lvl, reason="非小规模纳税人或纳税人身份未确认",
                     missing=[] if taxpayer else ["vat_taxpayer"], evidence=ev)]
    monthly_sales = p.get("monthly_sales_wan")
    if (sales is not None and sales < 0) or (monthly_sales is not None and monthly_sales < 0):
        return [Result(key_e, name_e, NEED, reason="销售额不能为负，请检查画像输入", evidence=ev),
                Result(key_r, name_r, NEED, reason="销售额不能为负，请检查画像输入", evidence=ev)]
    if sales is None and monthly_sales is None:
        return [Result(key_e, name_e, NEED, reason="缺年销售额", missing=["annual_sales_wan"],
                     evidence=ev),
                Result(key_r, name_r, NEED, reason="缺年销售额", missing=["annual_sales_wan"],
                     evidence=ev)]

    monthly_cap = float(re.search(RE_MONTH_SALES, corpus.lines["F2023-19"][l_month - 1]
                                 ).group(1)) if l_month > 0 else None
    monthly_value = monthly_sales if monthly_sales is not None else (
        (sales / 12.0) if sales is not None else None)
    if monthly_cap is not None and monthly_value is not None and monthly_value <= monthly_cap:
        explicit = monthly_sales is not None
        lvl = STRONG if explicit else NEED
        missing = [] if explicit else ["monthly_sales_wan"]
        reason = (
            f"月销售额 {monthly_value:.2f} 万 ≤ {monthly_cap:g} 万，免征增值税"
            if explicit else
            f"年均月销售额 {monthly_value:.2f} 万 ≤ {monthly_cap:g} 万，但政策按月/按纳税期判定，"
            f"需确认各月销售额均未超限后再享受免征"
        )
        return [Result(key_e, name_e, lvl, amount_wan=round(monthly_value if explicit else sales, 4),
                     amount_label=AMOUNT_EXEMPT,
                     reason=reason,
                     missing=missing, evidence=ev),
                Result(key_r, name_r, NA, reason="若确认免征则减按政策互斥不适用",
                     evidence=ev)]
    if l_red > 0 and sales is not None:
        red_rate = float(re.search(RE_REDUCED_RATE, corpus.lines["F2023-19"][l_red - 1]
                                  ).group(1).rstrip("%")) / 100
        payable = sales / (1 + red_rate) * red_rate
        saved = sales / 1.03 * 0.03 - payable
        cap_note = f"{monthly_cap:g} 万" if monthly_cap is not None else "门槛"
        return [Result(key_e, name_e, NA,
                     reason=f"月均销售额 {sales / 12:.2f} 万 > {cap_note}，不满足免征条件",
                     evidence=ev),
                Result(key_r, name_r, STRONG, amount_wan=round(payable, 4),
                     amount_label=AMOUNT_TAX,
                     reason=f"年销售额 {sales:g} 万按 3% 减按 {red_rate:.0%} 征收，"
                            f"减按后应纳 {payable:.2f} 万元，较按 3% 少缴约 {saved:.2f} 万元"
                            f"（以年销售额为含税销售额口径估算）",
                     evidence=ev)]
    return [Result(key_r, name_r, NEED, reason="原文减按条款未抽取到或缺年销售额",
                   missing=[] if sales is not None else ["annual_sales_wan"], evidence=ev)]


def calc_six_taxes(corpus: Corpus, p: Profile) -> Result:
    """六税两费减半（小规模纳税人/小型微利企业/个体工商户，三者之一即可）。"""
    key, name = "six_taxes_half", "六税两费减半征收"
    lines12 = corpus.lines["F2023-12"]
    l_scope_policy = find_line(lines12, re.compile(r"小型微利企业.{0,80}减半征收.*资源税"))
    if l_scope_policy <= 0:
        l_scope_policy = find_line(lines12, re.compile(r"资源税.*减半征收"))
    l_qual = find_line(lines12, re.compile(r"小型微利企业，是指"))
    l_income = find_line(lines12, RE_INCOME_CAP)
    l_people = find_line(lines12, RE_PEOPLE)
    l_asset = find_line(lines12, RE_ASSET)
    ev = [corpus.evidence("F2023-12", x, "六税两费减半原文")
          for x in (l_scope_policy, l_qual, l_income, l_people, l_asset) if x > 0]
    if not ev:
        return Result(key, name, NEED, reason="原文条款未定位", evidence=[])
    actual = p.get("six_taxes_actual_wan")
    taxpayer = p.raw.get("vat_taxpayer")
    individual = p.flag("is_individual_business") is True or taxpayer in ("个体工商户", "个体户")
    if taxpayer == "小规模" or individual:
        eligible: bool | None = True
        missing: list[str] = []
    else:
        income = p.get("taxable_income_wan")
        emp = p.get("employees")
        asset = p.get("assets_wan")
        missing = [k for k, v in (("taxable_income_wan", income), ("employees", emp),
                                  ("assets_wan", asset)) if v is None]
        if missing or any(x <= 0 for x in (l_income, l_people, l_asset)):
            return Result(key, name, NEED,
                          reason="非小规模纳税人，需补全从业人数/资产总额/应纳税所得额以判断是否属小型微利企业",
                          missing=missing, evidence=ev)
        income_cap = _corpus_num(lines12, RE_INCOME_CAP, "F2023-12", l_income)
        people_cap = _corpus_num(lines12, RE_PEOPLE, "F2023-12", l_people)
        asset_cap = _corpus_num(lines12, RE_ASSET, "F2023-12", l_asset)
        eligible = (income <= income_cap and emp <= people_cap and asset <= asset_cap)
    if actual is None:
        return Result(key, name, NEED,
                     reason="六税两费减半后应纳额为实际应纳额的 50%，缺 six_taxes_actual_wan 无法算出金额，需确认",
                     missing=["six_taxes_actual_wan"], evidence=ev)
    if not eligible:
        return Result(key, name, NA,
                     reason="不属小规模纳税人/小型微利企业/个体工商户口径（从业人数、资产总额或应纳税所得额超限）",
                     evidence=ev)
    payable = actual * 0.5
    return Result(key, name, STRONG, amount_wan=round(payable, 4), amount_label=AMOUNT_TAX,
                  reason=f"六税两费原应纳 {actual:g} 万，减半征收后应纳 {payable:.2f} 万元"
                         f"（少缴 {payable:.2f} 万元）",
                  evidence=ev)


def calc_rd_deduction(corpus: Corpus, p: Profile) -> Result:
    """研发费用加计扣除。"""
    key, name = "rd_super_deduction", "研发费用税前加计扣除"
    lines7 = corpus.lines["F2023-07"]
    lines16 = corpus.lines["F2022-16"]
    lines44 = corpus.lines["F2023-44"]
    l7 = find_line(lines7, RE_ADD_PCT)
    l16 = find_line(lines16, RE_ADD_PCT)
    l44 = find_line(lines44, RE_ADD_PCT)
    l7a = find_line(lines7, RE_AMORT_PCT)

    def pct(doc: str, ln: int) -> float | None:
        if ln <= 0:
            return None
        m = re.search(RE_ADD_PCT, corpus.lines[doc][ln - 1])
        return float(m.group(1)) / 100 if m else None

    pct_general = pct("F2023-07", l7)
    pct_tech = pct("F2022-16", l16) if p.flag("is_tech_sme") else None
    pct_ic = pct("F2023-44", l44) if p.flag("is_ic_or_machine_tool") else None
    candidates = [x for x in (pct_general, pct_tech, pct_ic) if x is not None]
    ev = [corpus.evidence(d, ln, "研发加计比例原文")
          for d, ln in (("F2023-07", l7), ("F2022-16", l16), ("F2023-44", l44))
          if ln > 0]

    rd = p.get("rd_expense_wan")
    if rd is None or not candidates:
        missing = [] if rd is not None else ["rd_expense_wan"]
        return Result(key, name, NEED, reason="缺研发费用或原文比例未抽取",
                     missing=missing, evidence=ev)
    pct_app = max(candidates)
    intangible = p.flag("rd_intangible")
    if intangible is None:
        return Result(key, name, NEED,
                     reason="需确认研发费用是否形成无形资产（决定费用化加计 vs 无形资产成本摊销口径）",
                     missing=["rd_intangible"], evidence=ev)
    if intangible:
        # 形成无形资产：取各适用政策中最高的摊销比例（如集成电路/工业母机 220%、一般 200%）
        amort_opts: list[float] = []
        l7a = find_line(lines7, RE_AMORT_PCT)
        if l7a > 0:
            v = _corpus_num(lines7, RE_AMORT_PCT, "F2023-07", l7a)
            if v is not None:
                amort_opts.append(v)
        if p.flag("is_tech_sme"):
            l16a = find_line(lines16, RE_AMORT_PCT)
            if l16a > 0:
                v = _corpus_num(lines16, RE_AMORT_PCT, "F2022-16", l16a)
                if v is not None:
                    amort_opts.append(v)
        if p.flag("is_ic_or_machine_tool") and l44 > 0:
            v = _corpus_num(lines44, RE_AMORT_PCT, "F2023-44", l44)
            if v is not None:
                amort_opts.append(v)
                ev.append(corpus.evidence("F2023-44", l44, "研发加计比例原文"))
        amort_pct = max(amort_opts) if amort_opts else pct_app * 100
        base = rd * amort_pct / 100.0
        note = f"形成无形资产，按成本 {amort_pct:g}% 摊销，税前扣除基数 {base:.2f} 万元"
    else:
        base = rd * pct_app
        note = (f"未形成无形资产，据实扣除 {rd:g} 万之外再按 {pct_app:.0%} 加计，"
                 f"加计扣除基数 {base:.2f} 万元")
    return Result(key, name, STRONG, amount_wan=round(base, 4),
                  amount_label=AMOUNT_BASE, reason=note, evidence=ev)


def calculate(profile_dict: dict[str, Any]) -> dict[str, Any]:
    corpus = Corpus()
    p = Profile.from_dict(profile_dict)
    results: list[Result] = []
    results.append(calc_small_micro_income_tax(corpus, p))
    results.extend(calc_vat(corpus, p))
    results.append(calc_six_taxes(corpus, p))
    results.append(calc_rd_deduction(corpus, p))

    buckets: dict[str, float] = {}
    missing_all: list[str] = []
    for r in results:
        if r.level == STRONG and r.amount_wan is not None and r.amount_label:
            buckets[r.amount_label] = buckets.get(r.amount_label, 0.0) + r.amount_wan
        missing_all.extend(r.missing)
    return {
        "results": [r.to_dict() for r in results],
        "bucket_totals": {k: round(v, 4) for k, v in buckets.items()},
        "bucket_note": "不同口径金额不可相加；bucket_totals 只在同口径内汇总。",
        "missing_fields": sorted(set(missing_all)),
        "disclaimer": "测算基于本地政策原文语料，仅供申报前参考，不替代主管税务机关认定。",
    }


TOOL_NAME = "tax_incentive_calc"
DESCRIPTION = "根据企业画像测算税收优惠金额，所有比例从语料库原文抽取"
PARAMETERS = {
    "type": "object",
    "properties": {
        "profile": {"type": "object", "description": "企业画像对象，包含 employees、assets_wan、taxable_income_wan 等字段"}
    },
    "required": ["profile"]
}


class TaxIncentiveCalcTool:
    """税收优惠测算工具类。"""

    def run(self, payload: dict[str, Any]) -> dict[str, Any]:
        """执行测算。"""
        profile = payload.get("profile")
        if not profile or not isinstance(profile, dict):
            raise ValueError("profile 参数必须是对象")
        return calculate(profile)


if __name__ == "__main__":
    """CLI 入口：从 stdin 读 JSON，输出到 stdout；错误走 stderr 且非零退出码。"""
    try:
        input_data = json.load(sys.stdin)
        tool = TaxIncentiveCalcTool()
        result = tool.run(input_data)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
    except Exception as e:
        json.dump({"error": str(e)}, sys.stderr, ensure_ascii=False)
        sys.exit(1)