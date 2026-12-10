# -*- coding: utf-8 -*-
"""第三领域替换实测：绿色制造奖励匹配内核。

复用惠策通 Skill 的骨架与协议（原文锚点、三值判定、金额口径、抽不到抛错），
只替换语料、正则与政策定义——与 reuse_example_talent_housing 一起，证明骨架
可在两个互不相关的领域独立复用，且每个领域都必须重写自己的门槛规则。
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
    amount: float | None = None
    amount_label: str | None = None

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
RE_ENERGY = re.compile(r"综合能耗须低于(\d+)吨标准煤")
RE_PER_OUTPUT = re.compile(r"单位产值能耗低于(\d+\.?\d*)吨标准煤/万元")
RE_REWARD = re.compile(r"(国家级绿色工厂|省级绿色工厂)一次性奖励不超过(\d+)万元")
RE_SAVING = re.compile(r"节能量须达到(\d+)吨标准煤以上")
RE_INVEST = re.compile(r"总投资须不低于(\d+)万元")
RE_RATE = re.compile(r"投资额的(\d+)%")
RE_CAP = re.compile(r"最高不超过(\d+)万元")


def grab(pattern: re.Pattern[str], text: str, what: str) -> Any:
    m = pattern.search(text)
    if not m:
        raise LookupError(f"条款里没读到「{what}」：{text[:60]}")
    return m


@dataclass
class Profile:
    name: str
    above_scale: bool | None            # 是否规模以上工业企业
    no_major_incident: bool | None      # 近两年无重大安全/环保事故
    energy_ton: float | None            # 年综合能耗（吨标准煤）
    energy_per_output: float | None     # 单位产值能耗（吨标准煤/万元）
    factory_level: str | None           # 国家级 / 省级 / 无
    saving_ton: float | None            # 项目节能量（吨标准煤）
    investment_wan: float | None        # 项目总投资（万元）
    audited: bool | None                # 已完工并通过节能量审核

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
            if actual >= limit:
                return STRONG, f"{label} {actual:g}{unit} ≥ 门槛 {limit:g}{unit}", None
            return NA, f"{label} {actual:g}{unit} < 门槛 {limit:g}{unit}", None
        if actual <= limit:
            return STRONG, f"{label} {actual:g}{unit} ≤ 门槛 {limit:g}{unit}", None
        return NA, f"{label} {actual:g}{unit} > 门槛 {limit:g}{unit}", None

    @staticmethod
    def _bool(label: str, actual: bool | None, miss_hint: str) -> tuple[str, str, str | None]:
        if actual is None:
            return CHECK, f"{label}未知（{miss_hint}）", miss_hint
        return (STRONG, f"{label}符合", None) if actual else (NA, f"{label}不符合", None)

    def green_factory(self, p: Profile) -> Verdict:
        obj = self.corpus.find("G2024-01", "规模以上", "重大")
        energy = self.corpus.find("G2024-01", "综合能耗须低于")
        std = self.corpus.find("G2024-01", "奖励标准")
        energy_cap = int(grab(RE_ENERGY, energy.text, "综合能耗上限").group(1))
        per_cap = float(grab(RE_PER_OUTPUT, energy.text, "单位产值能耗上限").group(1))
        rewards = {k: float(v) for k, v in RE_REWARD.findall(std.text)}
        if not rewards:
            raise LookupError("绿色工厂奖励标准抽不到")
        checks = [
            self._bool("规模以上工业企业", p.above_scale, "above_scale"),
            self._bool("近两年无重大事故", p.no_major_incident, "no_major_incident"),
            self._cmp("综合能耗", p.energy_ton, energy_cap, "吨标准煤", miss_hint="energy_ton"),
            self._cmp("单位产值能耗", p.energy_per_output, per_cap, "吨标准煤/万元",
                      miss_hint="energy_per_output"),
        ]
        missing = [c[2] for c in checks if c[2]]
        if any(c[0] == NA for c in checks):
            fail = next(c for c in checks if c[0] == NA)
            return Verdict("green_factory", "绿色工厂一次性奖励", NA,
                           f"硬门槛未过：{fail[1]}", [obj, energy, std])
        # 画像可用简称（国家级/省级），原文抽出的档位名带后缀（国家级绿色工厂）。
        level_key = p.factory_level
        if level_key not in rewards:
            level_key = next((k for k in rewards if k.startswith(level_key)), None) if level_key else None
        if level_key is None:
            if p.factory_level is None:
                return Verdict("green_factory", "绿色工厂一次性奖励", CHECK,
                               "示范级别未知（factory_level）", [obj, energy, std],
                               missing=["factory_level"])
            return Verdict("green_factory", "绿色工厂一次性奖励", NA,
                           f"示范级别 {p.factory_level} 不在档位 {list(rewards)} 内",
                           [obj, energy, std])
        if missing:
            return Verdict("green_factory", "绿色工厂一次性奖励", CHECK,
                           "规模/事故/能耗数据待补", [obj, energy, std], missing=missing)
        return Verdict("green_factory", "绿色工厂一次性奖励", STRONG,
                       f"{level_key}、能耗≤{energy_cap}、单位产值能耗≤{per_cap:g}",
                       [obj, energy, std], amount=rewards[level_key],
                       amount_label="一次性奖励上限（万元，按示范级别，非现金承诺）")

    def energy_saving(self, p: Profile) -> Verdict:
        obj = self.corpus.find("G2024-02", "节能量须达到")
        inv = self.corpus.find("G2024-02", "总投资须不低于")
        std = self.corpus.find("G2024-02", "补贴标准按")
        saving = int(grab(RE_SAVING, obj.text, "节能量门槛").group(1))
        invest = int(grab(RE_INVEST, inv.text, "投资额门槛").group(1))
        rate = float(grab(RE_RATE, std.text, "补贴比例").group(1))
        cap = float(grab(RE_CAP, std.text, "单项目上限").group(1))
        checks = [
            self._cmp("节能量", p.saving_ton, saving, "吨标准煤",
                      miss_hint="saving_ton", at_least=True),
            self._cmp("总投资", p.investment_wan, invest, "万元",
                      miss_hint="investment_wan", at_least=True),
            self._bool("已完工并通过审核", p.audited, "audited"),
        ]
        missing = [c[2] for c in checks if c[2]]
        if any(c[0] == NA for c in checks):
            fail = next(c for c in checks if c[0] == NA)
            return Verdict("energy_saving", "节能技改项目补贴", NA,
                           f"硬门槛未过：{fail[1]}", [obj, inv, std])
        if missing:
            return Verdict("energy_saving", "节能技改项目补贴", CHECK,
                           "节能量/投资额/审核状态待补", [obj, inv, std], missing=missing)
        amount = min(p.investment_wan * rate / 100.0, cap)
        return Verdict("energy_saving", "节能技改项目补贴", STRONG,
                       f"节能量≥{saving}吨、投资≥{invest}万元、已通过审核，按投资额{rate:g}%",
                       [obj, inv, std], amount=amount,
                       amount_label="补贴上限（万元，按核定投资额比例且不超过单项目上限，非现金承诺）")

    def run_all(self, p: Profile) -> list[Verdict]:
        return [self.green_factory(p), self.energy_saving(p)]
