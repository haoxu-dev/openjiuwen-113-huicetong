# -*- coding: utf-8 -*-
"""惠策通 · 多智能体政策匹配内核

本文件只做三件事，全部基于 corpus.json 里的政策原文：
  1. 从原文里用正则抽取数值门槛（不是写死的常量）
  2. 用抽出来的门槛对企业画像做三值判定
  3. 每条判定都带回指到原文「第几行」的证据链
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORPUS_PATH = Path(__file__).with_name("corpus.json")

# ---------------------------------------------------------------- 数据结构


@dataclass
class Clause:
    """原文里的一行，带定位信息。"""
    doc_id: str
    line_no: int
    text: str
    url: str
    page_title: str
    source_lines: list[str] = field(default_factory=list)

    @property
    def anchor(self) -> str:
        """可直接贴进申报材料的引用串。"""
        return f"{self.doc_id}#L{self.line_no}"

    @property
    def quote(self) -> str:
        return self.text

    @property
    def citation(self) -> str:
        """给人看的出处短名：发文字号 + 原文条号。

        发文字号取自语料文档第 2 行（如“财政部 税务总局公告2023年第12号”），
        不靠页面标题猜。条号只认公告正文里显式写出的“一、/二、…”，
        解读类文件的问答序号不标成“第X条”。
        """
        import re
        lines = self.source_lines
        doc = ""
        for ln in lines[:4]:
            if re.search(r"公告\s*20\d{2}年第\s*\d+号", ln):
                doc = ln.strip()
                break
        if not doc:
            doc = self.page_title.split("_")[0]
        tail = ""
        n = re.match(r"^\s*([一二三四五六七八九十百]+)、", self.text)
        if n and "解读" not in self.page_title:
            tail = " 第" + n.group(1) + "条"
        return (doc + tail).replace("　", " ")

    def to_dict(self) -> dict[str, Any]:
        return {
            "doc_id": self.doc_id,
            "line_no": self.line_no,
            "anchor": self.anchor,
            "text": self.text,
            "url": self.url,
            "page_title": self.page_title,
            "citation": self.citation,
        }


@dataclass
class Verdict:
    policy_key: str
    policy_name: str
    level: str            # 强匹配 / 需确认 / 不适用
    reason: str
    evidence: list[Clause] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    amount_wan: float | None = None   # 金额（万元），含义见 amount_label，仅强匹配时给
    amount_label: str | None = None   # 该金额是什么口径，不同口径不可相加

    def to_dict(self) -> dict[str, Any]:
        return {
            "policy_key": self.policy_key,
            "policy_name": self.policy_name,
            "level": self.level,
            "reason": self.reason,
            "evidence": [c.to_dict() for c in self.evidence],
            "missing": self.missing,
            "amount_wan": self.amount_wan,
            "amount_label": self.amount_label,
        }


class Corpus:
    """政策原文库。所有条款都从这里读，绝不凭空生成。"""

    def __init__(self, path: Path = CORPUS_PATH):
        self.raw = json.loads(path.read_text(encoding="utf-8"))

    def doc_ids(self) -> list[str]:
        return list(self.raw.keys())

    def doc_title(self, doc_id: str) -> str:
        return self.raw[doc_id]["page_title"]

    def doc_url(self, doc_id: str) -> str:
        return self.raw[doc_id]["url"]

    def lines(self, doc_id: str) -> list[str]:
        return self.raw[doc_id]["lines"]

    def find(self, doc_id: str, *needles: str, start: int = 0) -> Clause:
        """在 doc_id 里找第一条同时含全部 needles 的行，返回带定位的 Clause。"""
        for i, text in enumerate(self.lines(doc_id)):
            if i < start:
                continue
            if all(n in text for n in needles):
                return Clause(
                    doc_id=doc_id,
                    line_no=i,
                    text=text,
                    url=self.doc_url(doc_id),
                    page_title=self.doc_title(doc_id),
                    source_lines=self.lines(doc_id),
                )
        raise LookupError(
            f"在 {doc_id} 中找不到同时包含 {needles} 的条款，请检查语料"
        )


# ---------------------------------------------------------------- 原文数值抽取

# 每一项都从原文正则里抠，抠不到就报错，不允许有默认值兜底。
RE_AMOUNT_WAN = re.compile(r"不超过(\d+(?:\.\d+)?)万元")
RE_PEOPLE = re.compile(r"从业人数不超过(\d+)人")
RE_ASSET_WAN = re.compile(r"资产总额不超过(\d+(?:\.\d+)?)万元")
RE_DEDUCT_PCT = re.compile(r"减按(\d+(?:\.\d+)?)%")
RE_TAX_RATE = re.compile(r"按(\d+(?:\.\d+)?)%的税率")
RE_ADD_PCT = re.compile(r"再按照实际发生额的(\d+)%")
RE_AMORT_PCT = re.compile(r"无形资产成本的(\d+)%")
RE_MONTH_SALES = re.compile(r"月销售额(\d+(?:\.\d+)?)万元")
RE_QUARTER_SALES = re.compile(r"季度销售额未超过(\d+(?:\.\d+)?)万元")
RE_DATE = re.compile(r"(\d{4})年(\d{1,2})月(\d{1,2})日")


def grab(pattern: re.Pattern[str], text: str, what: str) -> float:
    m = pattern.search(text)
    if not m:
        raise LookupError(f"条款里没读到「{what}」：{text[:60]}")
    return float(m.group(1))


def grab_date(text: str) -> str:
    """取文本里最后一个日期，返回 YYYY-MM-DD。"""
    ms = RE_DATE.findall(text)
    if not ms:
        raise LookupError(f"条款里没读到日期：{text[:60]}")
    y, mo, d = ms[-1]
    return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"


# ---------------------------------------------------------------- 企业画像


@dataclass
class Profile:
    name: str
    industry: str                 # 国民经济行业门类
    employees: int | None         # 从业人数
    assets_wan: float | None      # 资产总额（万元）
    taxable_income_wan: float | None   # 年应纳税所得额（万元）
    annual_sales_wan: float | None     # 年销售额（万元）
    vat_taxpayer: str             # 小规模 / 一般
    rd_expense_wan: float | None = None
    is_ic_or_machine_tool: bool | None = None  # 集成电路 / 工业母机
    ip_formed: bool | None = None              # 研发是否形成无形资产
    innovative_sme_certified: bool | None = None  # 是否已获创新型中小企业资格

    def get(self, key: str) -> Any:
        return getattr(self, key, None)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Profile":
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__})


# ---------------------------------------------------------------- 三值判定


STRONG, CHECK, NA = "强匹配", "需确认", "不适用"


class Matcher:
    """政策匹配智能体：把画像和原文门槛摆在一起比，给出三值之一。"""

    def __init__(self, corpus: Corpus):
        self.corpus = corpus

    # ---- 通用工具 ----
    @staticmethod
    def _cmp(label: str, actual: float | None, limit: float, unit: str,
             *, miss_hint: str) -> tuple[str, str, str | None]:
        """返回 (结论, 说明, 缺失字段名)。

        结论 ∈ {STRONG, CHECK, NA}；实际值缺了就 CHECK。
        """
        if actual is None:
            return CHECK, f"{label}未知（{miss_hint}），需补录后判定", miss_hint
        # 非法值（负数/NaN/Inf）不能当"符合门槛"，否则负数也能刷出强匹配。
        if not math.isfinite(actual) or actual < 0:
            return CHECK, f"{label}值不合法（{actual!r}），请补录有效数字后判定", miss_hint
        if actual <= limit:
            return STRONG, f"{label} {actual:g}{unit} ≤ 门槛 {limit:g}{unit}", None
        return NA, f"{label} {actual:g}{unit} > 门槛 {limit:g}{unit}", None

    # ---- 政策 1：小型微利企业所得税 ----
    def small_profit_income_tax(self, p: Profile) -> Verdict:
        definition = self.corpus.find("F2023-12", "本公告所称小型微利企业", "三个条件")
        rate = self.corpus.find("F2023-12", "减按", "%的税率", "延续执行")

        cap_income = grab(RE_AMOUNT_WAN, definition.text, "年应纳税所得额上限")
        cap_people = grab(RE_PEOPLE, definition.text, "从业人数上限")
        cap_assets = grab(RE_ASSET_WAN, definition.text, "资产总额上限")
        deduct = grab(RE_DEDUCT_PCT, rate.text, "减计比例")
        tax_rate = grab(RE_TAX_RATE, rate.text, "优惠税率")
        deadline = grab_date(rate.text)

        checks = [
            self._cmp("年应纳税所得额", p.taxable_income_wan, cap_income, "万元",
                      miss_hint="taxable_income_wan"),
            self._cmp("从业人数", p.employees, cap_people, "人",
                      miss_hint="employees"),
            self._cmp("资产总额", p.assets_wan, cap_assets, "万元",
                      miss_hint="assets_wan"),
        ]
        missing = [c[2] for c in checks if c[2]]
        if any(c[0] == NA for c in checks):
            fail = next(c for c in checks if c[0] == NA)
            return Verdict("small_profit_income_tax", "小型微利企业所得税优惠",
                           NA, f"硬门槛未过：{fail[1]}", [definition, rate])
        if missing:
            return Verdict("small_profit_income_tax", "小型微利企业所得税优惠",
                           CHECK, "三项门槛中有待补数据，补录后可确定", [definition, rate],
                           missing=missing)

        amount = None
        if p.taxable_income_wan is not None:
            # 原文口径：减按 deduct% 计入应纳税所得额，再按 tax_rate% 计税
            amount = p.taxable_income_wan * deduct / 100 * tax_rate / 100
        return Verdict(
            "small_profit_income_tax", "小型微利企业所得税优惠", STRONG,
            f"三条件全部满足；减按{deduct:g}%计入应纳税所得额、按{tax_rate:g}%税率，"
            f"政策执行至 {deadline}",
            [rate, definition], amount_wan=amount,
            amount_label="按优惠税率应缴的企业所得税额（支出，非到手现金）",
        )

    # ---- 政策 2：小规模纳税人增值税 ----
    def vat_small_scale(self, p: Profile) -> Verdict:
        exempt = self.corpus.find("F2023-19", "月销售额", "免征增值税")
        reduced = self.corpus.find("F2023-19", "减按1%征收率")
        period = self.corpus.find("F2023-19", "执行至")
        quarter = self.corpus.find("F2023-01-ZG", "季度销售额未超过")

        cap_month = grab(RE_MONTH_SALES, exempt.text, "月销售额免征线")
        cap_quarter = grab(RE_QUARTER_SALES, quarter.text, "季度销售额免征线")
        deadline = grab_date(period.text)
        evidence = [exempt, reduced, quarter, period]

        if p.vat_taxpayer is None or p.vat_taxpayer == "":
            return Verdict("vat_small_scale", "增值税小规模纳税人减免", CHECK,
                           "未说明增值税纳税人类型，需确认是小规模还是一般纳税人",
                           evidence, missing=["vat_taxpayer"])
        if p.vat_taxpayer != "小规模":
            return Verdict("vat_small_scale", "增值税小规模纳税人减免", NA,
                           f"本企业为{p.vat_taxpayer}纳税人，不属于小规模纳税人",
                           evidence)
        if p.annual_sales_wan is None:
            return Verdict("vat_small_scale", "增值税小规模纳税人减免", CHECK,
                           "年销售额未知，无法判断是否越过免征线", evidence,
                           missing=["annual_sales_wan"])

        month_avg = p.annual_sales_wan / 12
        if month_avg <= cap_month:
            return Verdict(
                "vat_small_scale", "增值税小规模纳税人减免", STRONG,
                f"月均销售额 {month_avg:.2f} 万元 ≤ 免征线 {cap_month:g} 万元"
                f"（季度口径 {cap_quarter:g} 万元），可全额免征；执行至 {deadline}",
                evidence,
            )
        # 超过免征线：仅"适用3%征收率的应税销售收入"可减按1%，不是全额免征，
        # 也不能无条件判"强匹配"。需确认征收率与收入构成后再判定。
        return Verdict(
            "vat_small_scale", "增值税小规模纳税人减免", CHECK,
            f"月均销售额 {month_avg:.2f} 万元已超过免征线 {cap_month:g} 万元，"
            f"不适用全额免征；仅适用 3% 征收率的应税销售收入可减按 1% 征收，"
            f"具体按 1% 还是 3% 取决于征收率与收入构成，请咨询主管税务机关；执行至 {deadline}",
            evidence,
        )

    # ---- 政策 3：研发费用加计扣除 ----
    def rd_super_deduction(self, p: Profile) -> Verdict:
        general = self.corpus.find("F2023-07", "企业开展研发活动中实际发生的研发费用")
        special = self.corpus.find("F2023-44", "再按照实际发生额的120%")
        repeal = self.corpus.find("F2023-07", "同时废止")

        pct_general = grab(RE_ADD_PCT, general.text, "一般加计比例")
        amort_general = grab(RE_AMORT_PCT, general.text, "一般无形资产摊销比例")
        pct_special = grab(RE_ADD_PCT, special.text, "集成电路/工业母机加计比例")
        amort_special = grab(RE_AMORT_PCT, special.text, "集成电路/工业母机摊销比例")
        deadline = grab_date(special.text)

        # 现行口径（财政部 税务总局公告2023年第7号）：所有企业开展研发活动都可享
        # 100% 加计；集成电路/工业母机另有 120% 档。旧 2022 年第 16 号已被明文废止。
        if p.is_ic_or_machine_tool:
            if p.rd_expense_wan is None:
                return Verdict("rd_super_deduction", "研发费用加计扣除（集成电路/工业母机档）",
                               CHECK, "研发费用金额未知，无法测算加计扣除额",
                               [special], missing=["rd_expense_wan"])
            if p.rd_expense_wan <= 0:
                return Verdict("rd_super_deduction", "研发费用加计扣除（集成电路/工业母机档）",
                               NA, "研发费用未填或为 0，无可加计扣除的基数", [special])
            if p.ip_formed is None:
                return Verdict(
                    "rd_super_deduction", "研发费用加计扣除（集成电路/工业母机档）", CHECK,
                    f"属于集成电路/工业母机企业，研发费用实际发生额可按 {pct_special:g}% 加计扣除；"
                    f"若形成无形资产则按成本 {amort_special:g}% 摊销。请确认研发是否形成无形资产，"
                    f"以便按对应口径测算；执行至 {deadline}",
                    [special], missing=["ip_formed"],
                )
            if p.ip_formed is True:
                return Verdict(
                    "rd_super_deduction", "研发费用加计扣除（集成电路/工业母机档）", STRONG,
                    f"属于集成电路/工业母机企业，研发形成无形资产，按成本 {amort_special:g}% 在税前摊销；"
                    f"执行至 {deadline}",
                    [special], amount_wan=p.rd_expense_wan * amort_special / 100,
                    amount_label="按无形资产成本摊销额（用于抵扣应纳税所得额，非现金）",
                )
            return Verdict(
                "rd_super_deduction", "研发费用加计扣除（集成电路/工业母机档）", STRONG,
                f"属于集成电路/工业母机企业，研发未形成无形资产，按实际发生额的 {pct_special:g}% 加计扣除；"
                f"执行至 {deadline}",
                [special], amount_wan=p.rd_expense_wan * pct_special / 100,
                amount_label="可加计扣除的基数（用于抵扣应纳税所得额，非现金）",
            )

        # 现行 100% 档不再限定科技型中小企业：2023 年第 7 号公告废止了
        # 2022 年第 16 号等旧文，凡发生研发费用均可加计，故只查金额。
        if p.rd_expense_wan is None:
            return Verdict("rd_super_deduction", "研发费用加计扣除", CHECK,
                           "研发费用金额未知，无法测算加计扣除额",
                           [general, repeal], missing=["rd_expense_wan"])
        if p.rd_expense_wan <= 0:
            return Verdict(
                "rd_super_deduction", "研发费用加计扣除", NA,
                "研发费用未填或为 0，无可加计扣除的基数",
                [general, repeal],
            )
        if p.ip_formed is None:
            return Verdict(
                "rd_super_deduction", "研发费用加计扣除", CHECK,
                f"研发费用实际发生额可按 {pct_general:g}% 加计扣除；若形成无形资产则按成本 "
                f"{amort_general:g}% 摊销。请确认研发是否形成无形资产，以便按对应口径测算；"
                f"旧 2022 年第 16 号等文号已同时废止",
                [general, repeal], missing=["ip_formed"],
            )
        if p.ip_formed is True:
            return Verdict(
                "rd_super_deduction", "研发费用加计扣除", STRONG,
                f"研发形成无形资产，按成本 {amort_general:g}% 在税前摊销；"
                f"旧 2022 年第 16 号等文号已同时废止",
                [general, repeal], amount_wan=p.rd_expense_wan * amort_general / 100,
                amount_label="按无形资产成本摊销额（用于抵扣应纳税所得额，非现金）",
            )
        return Verdict(
            "rd_super_deduction", "研发费用加计扣除", STRONG,
            f"研发未形成无形资产，按实际发生额的 {pct_general:g}% 加计扣除；"
            f"旧 2022 年第 16 号等文号已同时废止",
            [general, repeal], amount_wan=p.rd_expense_wan * pct_general / 100,
            amount_label="可加计扣除的基数（用于抵扣应纳税所得额，非现金）",
        )

    # ---- 政策 4：六税两费减半 ----
    def six_taxes_two_fees(self, p: Profile) -> Verdict:
        clause = self.corpus.find("F2023-12", "减半征收资源税", "教育费附加")
        definition = self.corpus.find("F2023-12", "本公告所称小型微利企业", "三个条件")
        deadline = grab_date(clause.text)

        cap_income = grab(RE_AMOUNT_WAN, definition.text, "年应纳税所得额上限")
        cap_people = grab(RE_PEOPLE, definition.text, "从业人数上限")
        cap_assets = grab(RE_ASSET_WAN, definition.text, "资产总额上限")

        if p.vat_taxpayer == "小规模":
            # 小规模身份足以进入本条优惠，但画像必须有至少一项真实经营数据，
            # 防止空表单（什么都不填）白送一条"强匹配"。
            real_data = any(v is not None for v in (
                p.employees, p.assets_wan, p.taxable_income_wan,
                p.annual_sales_wan, p.rd_expense_wan))
            if not real_data:
                return Verdict("six_taxes_two_fees", "六税两费减半征收", CHECK,
                               "已说明是小规模纳税人，但未填任何经营数据，无法核对；"
                               "补录人数/资产/销售额任一项后判定",
                               [clause], missing=["employees", "assets_wan", "annual_sales_wan"])
            return Verdict("six_taxes_two_fees", "六税两费减半征收", STRONG,
                           f"属增值税小规模纳税人，可减半征收资源税、城建税、房产税、"
                           f"城镇土地使用税、印花税、耕地占用税及两项附加；执行至 {deadline}",
                           [clause])

        # 纳税人类型未说明：不能替企业断言是一般纳税人，先待补。
        if p.vat_taxpayer is None:
            return Verdict("six_taxes_two_fees", "六税两费减半征收", CHECK,
                           "未说明增值税纳税人类型，需确认是小规模还是一般纳税人才能判断能否减半",
                           [clause, definition], missing=["vat_taxpayer"])

        # 一般纳税人要靠「小型微利企业」身份进入本条
        checks = [
            self._cmp("年应纳税所得额", p.taxable_income_wan, cap_income, "万元",
                      miss_hint="taxable_income_wan"),
            self._cmp("从业人数", p.employees, cap_people, "人", miss_hint="employees"),
            self._cmp("资产总额", p.assets_wan, cap_assets, "万元", miss_hint="assets_wan"),
        ]
        missing = [c[2] for c in checks if c[2]]
        if missing:
            return Verdict("six_taxes_two_fees", "六税两费减半征收", CHECK,
                           "非小规模纳税人，需先确认是否属小型微利企业才能享减半",
                           [definition, clause], missing=missing)
        failed = [c for c in checks if c[0] == NA]
        if failed:
            return Verdict("six_taxes_two_fees", "六税两费减半征收", NA,
                           f"非小规模纳税人，且不满足小型微利企业条件（{failed[0][1]}），"
                           f"不适用本条",
                           [definition, clause])
        return Verdict("six_taxes_two_fees", "六税两费减半征收", STRONG,
                       f"非小规模纳税人，但三项条件全部满足、属小型微利企业，可享减半；"
                       f"执行至 {deadline}",
                       [definition, clause])

    # ---- 政策 5：专精特新梯度培育 ----
    def specialized_sme(self, p: Profile) -> Verdict:
        who = self.corpus.find("F2022-63-JD", "所有在中华人民共和国境内工商注册登记")
        excluded = self.corpus.find("F2022-63-JD", "暂不列为我们培育的对象")
        path = self.corpus.find("F2022-63-JD", "专精特新中小企业认定，由创新型中小企业")
        nofee = self.corpus.find("F2022-63-JD", "不委托任何机构")

        # 原文排除的是行业门类本身：住宿餐饮、批发零售、房地产、娱乐业。
        # 组合写法（住宿和餐饮业 / 住宿餐饮）、门类词带业务后缀（住宿服务业 /
        # 文化娱乐业）都要排除；但"餐饮设备制造"是制造业，不能误伤。
        blocked = ("住宿", "餐饮", "批发", "零售", "房地产", "娱乐")
        if p.industry in ("", None):
            return Verdict("specialized_sme", "专精特新中小企业认定", CHECK,
                           "行业未知，无法判断是否属培育对象", [who, excluded],
                           missing=["industry"])
        ind = p.industry.strip()

        # 门类词作中心词即排除：前面挂什么修饰词都算（食品批发、汽车零售、
        # KTV娱乐、酒店住宿、互联网零售），后面接中性业务词也仍是同一门类。
        # 只有明确落到制造/研发/软件等产品词时才保留（餐饮设备制造）。
        manufacturing = ("设备", "设施", "用品", "机械", "器材", "制造", "生产",
                         "加工", "研发", "咨询", "软件", "传媒", "产品")
        preserve_exact = ("住宿服务", "文化传媒", "房地产开发咨询",
                          "餐饮管理咨询", "住宿设施建设")
        # 只要含原文门类词、又没有明确的产品/制造词，就是被排除的门类。
        if ind in preserve_exact or any(w in ind for w in manufacturing):
            hit_blocked = False
        else:
            hit_blocked = any(b in ind for b in blocked)
        if hit_blocked:
            return Verdict("specialized_sme", "专精特新中小企业认定", NA,
                           f"所属行业「{p.industry}」在原文明确排除范围内", [excluded, who])
        if p.innovative_sme_certified is None:
            return Verdict(
                "specialized_sme", "专精特新中小企业认定", CHECK,
                f"行业「{p.industry}」不在排除清单内，但认定需先取得创新型中小企业资格，"
                f"再按属地原则向省级主管部门申请",
                [who, path, nofee],
                missing=["innovative_sme_certified"],
            )
        if p.innovative_sme_certified is False:
            return Verdict(
                "specialized_sme", "专精特新中小企业认定", NA,
                "尚未取得创新型中小企业资格，不满足专精特新认定的前置条件；"
                "原文明确须先取得该资格，再按属地原则申报",
                [path, nofee],
            )
        return Verdict(
            "specialized_sme", "专精特新中小企业认定", STRONG,
            f"行业「{p.industry}」不在排除清单内，且已取得创新型中小企业资格，"
            f"可按属地原则向省级主管部门申请专精特新中小企业认定",
            [who, path, nofee],
        )

    # ---- 总入口 ----
    def run_all(self, p: Profile) -> list[Verdict]:
        return [
            self.small_profit_income_tax(p),
            self.vat_small_scale(p),
            self.rd_super_deduction(p),
            self.six_taxes_two_fees(p),
            self.specialized_sme(p),
        ]
