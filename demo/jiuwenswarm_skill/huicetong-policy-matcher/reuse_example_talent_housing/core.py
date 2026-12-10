# -*- coding: utf-8 -*-
"""第二领域替换实测：人才安居补贴匹配内核。

复用惠策通 Skill 的骨架与协议（原文锚点、三值判定、金额口径、抽不到抛错），
只替换语料、正则与政策定义——用来客观证明该骨架可跨领域复用。
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CORPUS_PATH = Path(__file__).with_name("corpus.json")


@dataclass
class Clause:
    doc_id: str
    line_no: int
    text: str
    url: str
    page_title: str
    source_lines: list[str] = field(default_factory=list)

    @property
    def anchor(self) -> str:
        return f"{self.doc_id}#L{self.line_no}"

    def to_dict(self) -> dict[str, Any]:
        return {"doc_id": self.doc_id, "line_no": self.line_no,
                "anchor": self.anchor, "text": self.text, "url": self.url,
                "page_title": self.page_title}


@dataclass
class Verdict:
    policy_key: str
    policy_name: str
    level: str            # 强匹配 / 需确认 / 不适用
    reason: str
    evidence: list[Clause] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    amount: float | None = None       # 金额，单位见 amount_label
    amount_label: str | None = None   # 口径标注，不同口径不可相加

    def to_dict(self) -> dict[str, Any]:
        return {"policy_key": self.policy_key, "policy_name": self.policy_name,
                "level": self.level, "reason": self.reason,
                "evidence": [c.to_dict() for c in self.evidence],
                "missing": self.missing, "amount": self.amount,
                "amount_label": self.amount_label}


class Corpus:
    def __init__(self, path: Path = CORPUS_PATH):
        self.raw = json.loads(path.read_text(encoding="utf-8"))

    def lines(self, doc_id: str) -> list[str]:
        return self.raw[doc_id]["lines"]

    def find(self, doc_id: str, *needles: str) -> Clause:
        for i, text in enumerate(self.lines(doc_id)):
            if all(n in text for n in needles):
                return Clause(doc_id=doc_id, line_no=i, text=text,
                              url=self.raw[doc_id]["url"],
                              page_title=self.raw[doc_id]["page_title"],
                              source_lines=self.lines(doc_id))
        raise LookupError(f"在 {doc_id} 中找不到同时包含 {needles} 的条款")


# 门槛全部从原文正则抽取，抽不到抛 LookupError，不写默认值兜底。
RE_AGE = re.compile(r"年龄不超过(\d+)周岁")
RE_SOCIAL_MONTHS = re.compile(r"连续缴纳社保满(\d+)个月")
RE_EMPLOY_MONTHS = re.compile(r"就业满(\d+)个月")
RE_RENT = re.compile(r"(博士|硕士|本科)每月不超过(\d+)元")
RE_RENT_MONTHS = re.compile(r"最长发放(\d+)个月")
RE_SETTLE = re.compile(r"(正高级职称|博士)不超过(\d+)万元")
RE_TRAIN = re.compile(r"(中级|高级|技师)不超过(\d+)元")
RE_CONTRACT_YEARS = re.compile(r"不少于(\d+)年的劳动合同")


def grab(pattern: re.Pattern[str], text: str, what: str) -> Any:
    m = pattern.search(text)
    if not m:
        raise LookupError(f"条款里没读到「{what}」：{text[:60]}")
    return m


@dataclass
class Profile:
    name: str
    age: int | None
    education: str                 # 博士 / 硕士 / 本科 / 其他
    title: str | None              # 正高级职称 / 无
    social_months: int | None
    employ_months: int | None
    contract_years: int | None
    skill_level: str | None        # 技师 / 高级 / 中级 / 无

    def get(self, key: str) -> Any:
        return getattr(self, key, None)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Profile:
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__})


STRONG, CHECK, NA = "强匹配", "需确认", "不适用"


class Matcher:
    def __init__(self, corpus: Corpus):
        self.corpus = corpus

    @staticmethod
    def _cmp(label: str, actual: float | None, limit: float, unit: str,
             *, miss_hint: str, at_least: bool = False) -> tuple[str, str, str | None]:
        if actual is None:
            return CHECK, f"{label}未知（{miss_hint}），需补录后判定", miss_hint
        if not math.isfinite(actual) or actual < 0:
            return CHECK, f"{label}值不合法（{actual!r}）", miss_hint
        if at_least:
            # 「满 N 个月」是下限门槛，与原政策的「不超过」上限语义相反，
            # 这正是跨领域替换必须重写规则的证据。
            if actual >= limit:
                return STRONG, f"{label} {actual:g}{unit} ≥ 门槛 {limit:g}{unit}", None
            return NA, f"{label} {actual:g}{unit} < 门槛 {limit:g}{unit}", None
        if actual <= limit:
            return STRONG, f"{label} {actual:g}{unit} ≤ 门槛 {limit:g}{unit}", None
        return NA, f"{label} {actual:g}{unit} > 门槛 {limit:g}{unit}", None

    def rent_subsidy(self, p: Profile) -> Verdict:
        obj = self.corpus.find("T2024-01", "年龄不超过", "青年人才")
        edu = self.corpus.find("T2024-01", "本科及以上", "社保满")
        std = self.corpus.find("T2024-01", "每月不超过", "最长发放")
        age_cap = int(grab(RE_AGE, obj.text, "年龄上限").group(1))
        months = int(grab(RE_SOCIAL_MONTHS, edu.text, "社保月数").group(1))
        rents = {k: float(v) for k, v in RE_RENT.findall(std.text)}
        if not rents:
            raise LookupError("租房补贴标准抽不到")
        max_months = int(grab(RE_RENT_MONTHS, std.text, "发放月数").group(1))
        checks = [self._cmp("年龄", p.age, age_cap, "周岁", miss_hint="age"),
                  self._cmp("社保月数", p.social_months, months, "个月",
                            miss_hint="social_months", at_least=True)]
        missing = [c[2] for c in checks if c[2]]
        if any(c[0] == NA for c in checks):
            fail = next(c for c in checks if c[0] == NA)
            return Verdict("rent_subsidy", "青年人才租房补贴", NA,
                           f"硬门槛未过：{fail[1]}", [obj, edu, std])
        if p.education not in rents:
            return Verdict("rent_subsidy", "青年人才租房补贴", NA,
                           f"学历 {p.education} 不在补贴档位 {list(rents)} 内",
                           [obj, edu, std])
        if missing:
            return Verdict("rent_subsidy", "青年人才租房补贴", CHECK,
                           "年龄/社保有待补数据", [obj, edu, std], missing=missing)
        return Verdict("rent_subsidy", "青年人才租房补贴", STRONG,
                       f"年龄≤{age_cap}、社保≥{months}个月、{p.education}档，最长{max_months}个月",
                       [obj, edu, std], amount=rents[p.education] * max_months,
                       amount_label="补贴上限总额（元，按月标准×最长月数，非现金承诺）")

    def settlement_grant(self, p: Profile) -> Verdict:
        obj = self.corpus.find("T2024-02", "高层次人才", "博士研究生学历")
        age = self.corpus.find("T2024-02", "年龄不超过", "劳动合同")
        std = self.corpus.find("T2024-02", "一次性安家费标准")
        age_cap = int(grab(RE_AGE, age.text, "年龄上限").group(1))
        years = int(grab(RE_CONTRACT_YEARS, age.text, "合同年限").group(1))
        grants = {k: float(v) for k, v in RE_SETTLE.findall(std.text)}
        if not grants:
            raise LookupError("安家费标准抽不到")
        qualified = p.education == "博士" or p.title == "正高级职称"
        checks = [self._cmp("年龄", p.age, age_cap, "周岁", miss_hint="age")]
        if p.contract_years is None:
            checks.append((CHECK, "合同年限未知（contract_years）", "contract_years"))
        else:
            checks.append((STRONG if p.contract_years >= years else NA,
                           f"合同 {p.contract_years} 年 ≥ {years} 年" if p.contract_years >= years
                           else f"合同 {p.contract_years} 年 < {years} 年", None))
        missing = [c[2] for c in checks if c[2]]
        if not qualified:
            return Verdict("settlement_grant", "高层次人才一次性安家费", NA,
                           "学历非博士且无正高级职称，硬门槛未过", [obj, age, std])
        if any(c[0] == NA for c in checks):
            fail = next(c for c in checks if c[0] == NA)
            return Verdict("settlement_grant", "高层次人才一次性安家费", NA,
                           f"硬门槛未过：{fail[1]}", [obj, age, std])
        if missing:
            return Verdict("settlement_grant", "高层次人才一次性安家费", CHECK,
                           "年龄/合同年限有待补数据", [obj, age, std], missing=missing)
        key = "正高级职称" if p.title == "正高级职称" else "博士"
        return Verdict("settlement_grant", "高层次人才一次性安家费", STRONG,
                       f"博士/正高、年龄≤{age_cap}、合同≥{years}年",
                       [obj, age, std], amount=grants[key],
                       amount_label="一次性安家费上限（万元，非现金承诺）")

    def training_subsidy(self, p: Profile) -> Verdict:
        obj = self.corpus.find("T2024-03", "职业技能等级证书", "就业满")
        std = self.corpus.find("T2024-03", "补贴标准按")
        once = self.corpus.find("T2024-03", "每人每年最多申报")
        months = int(grab(RE_EMPLOY_MONTHS, obj.text, "就业月数").group(1))
        levels = {k: float(v) for k, v in RE_TRAIN.findall(std.text)}
        if not levels:
            raise LookupError("培训补贴标准抽不到")
        if p.skill_level is None:
            return Verdict("training_subsidy", "技能人才培训补贴", CHECK,
                           "技能等级未知（skill_level）", [obj, std, once],
                           missing=["skill_level"])
        if p.skill_level not in levels:
            return Verdict("training_subsidy", "技能人才培训补贴", NA,
                           f"技能等级 {p.skill_level} 不在档位 {list(levels)}",
                           [obj, std, once])
        res = self._cmp("就业月数", p.employ_months, months, "个月",
                        miss_hint="employ_months", at_least=True)
        if res[0] == NA:
            return Verdict("training_subsidy", "技能人才培训补贴", NA,
                           f"硬门槛未过：{res[1]}", [obj, std, once])
        if res[0] == CHECK:
            return Verdict("training_subsidy", "技能人才培训补贴", CHECK,
                           res[1], [obj, std, once], missing=[res[2]])
        return Verdict("training_subsidy", "技能人才培训补贴", STRONG,
                       f"就业≥{months}个月、{p.skill_level}档，每年限1次",
                       [obj, std, once], amount=levels[p.skill_level],
                       amount_label="培训补贴上限（元，每人每年1次）")

    def run_all(self, p: Profile) -> list[Verdict]:
        return [self.rent_subsidy(p), self.settlement_grant(p), self.training_subsidy(p)]
