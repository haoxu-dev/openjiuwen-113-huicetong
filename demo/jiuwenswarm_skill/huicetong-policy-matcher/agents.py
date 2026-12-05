# -*- coding: utf-8 -*-
"""惠策通 · 四个智能体的协作编排

真实实现，不是示意图：
  PolicyWatcher  —— 巡库，报告本次扫描了哪些原文、共多少条款
  PolicyParser   —— 逐项把原文里的数值门槛抠出来（正则命中位置一并记录）
  PolicyMatcher  —— 拿企业画像比门槛，给三值判定 + 证据链
  MaterialComposer —— 把强匹配项排成一份可直接抄的申报材料草稿

调度器把每个智能体的输入/输出/耗时都记进 trace，前端原样展示。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from core import (CHECK, NA, STRONG, Corpus, Matcher, Profile, Verdict,
                  grab, grab_date, RE_ADD_PCT, RE_AMORT_PCT, RE_AMOUNT_WAN,
                  RE_ASSET_WAN, RE_DATE, RE_DEDUCT_PCT, RE_MONTH_SALES,
                  RE_PEOPLE, RE_QUARTER_SALES, RE_TAX_RATE)

# ---------------------------------------------------------------- trace


@dataclass
class Step:
    agent: str
    action: str
    detail: str
    ms: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {"agent": self.agent, "action": self.action,
                "detail": self.detail, "ms": self.ms}


class Tracer:
    def __init__(self) -> None:
        self.steps: list[Step] = []

    def add(self, agent: str, action: str, detail: str, ms: int = 0) -> None:
        self.steps.append(Step(agent, action, detail, ms))

    def to_list(self) -> list[dict[str, Any]]:
        return [s.to_dict() for s in self.steps]


# ---------------------------------------------------------------- 1. Watcher


class PolicyWatcher:
    """巡库智能体：确认语料是活的，报出本次的工作面。"""

    NAME = "PolicyWatcher"

    def __init__(self, corpus: Corpus, trace: Tracer) -> None:
        self.corpus = corpus
        self.trace = trace

    def sweep(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        docs = []
        for did in self.corpus.doc_ids():
            docs.append({
                "doc_id": did,
                "title": self.corpus.doc_title(did),
                "url": self.corpus.doc_url(did),
                "lines": len(self.corpus.lines(did)),
            })
        total = sum(d["lines"] for d in docs)
        ms = int((time.perf_counter() - t0) * 1000)
        self.trace.add(self.NAME, "扫描原文库",
                       f"{len(docs)} 份政府文件、{total} 条原文条款，全部来自 gov.cn 原页",
                       ms)
        for d in docs:
            self.trace.add(self.NAME, "载入", f"{d['doc_id']} {d['title'][:34]}… "
                                             f"({d['lines']} 条)")
        return {"docs": docs, "total_lines": total}


# ---------------------------------------------------------------- 2. Parser


class PolicyParser:
    """条款解析智能体：把原文里的数字变成结构化门槛，并记下命中的原文。"""

    NAME = "PolicyParser"

    def __init__(self, corpus: Corpus, trace: Tracer) -> None:
        self.corpus = corpus
        self.trace = trace

    def parse(self) -> dict[str, Any]:
        t0 = time.perf_counter()
        gates: dict[str, Any] = {}

        def one(key: str, doc: str, needles: tuple[str, ...],
                pattern: Any, label: str, kind: str = "num") -> None:
            clause = self.corpus.find(doc, *needles)
            if kind == "date":
                # value 用规范化的 YYYY-MM-DD 便于计算；
                # matched_text 必须保留原文写法（如「2027年12月31日」），
                # 否则「命中串逐字出现在原文里」这条证据链就断了。
                val = grab_date(clause.text)
                hits = list(RE_DATE.finditer(clause.text))
                hit = hits[-1].group(0) if hits else ""
            else:
                val = grab(pattern, clause.text, label)
                m = pattern.search(clause.text)
                hit = m.group(0) if m else ""
            gates[key] = {
                "value": val,
                "label": label,
                "doc_id": doc,
                "line_no": clause.line_no,
                "anchor": clause.anchor,
                "matched_text": hit,
                "clause": clause.text,
                # 门槛问答的引用卡片要用，缺了会导致"看原文"没链接
                "url": clause.url,
                "page_title": clause.page_title,
            }
            self.trace.add(self.NAME, "抽取门槛",
                           f"{label} = {val}，命中原文「{hit}」({clause.anchor})")

        one("cap_income", "F2023-12", ("本公告所称小型微利企业", "三个条件"),
            RE_AMOUNT_WAN, "年应纳税所得额上限(万元)")
        one("cap_people", "F2023-12", ("本公告所称小型微利企业", "三个条件"),
            RE_PEOPLE, "从业人数上限(人)")
        one("cap_assets", "F2023-12", ("本公告所称小型微利企业", "三个条件"),
            RE_ASSET_WAN, "资产总额上限(万元)")
        one("deduct_ratio", "F2023-12", ("减按", "%的税率", "延续执行"),
            RE_DEDUCT_PCT, "减计比例(%)")
        one("tax_rate", "F2023-12", ("减按", "%的税率", "延续执行"),
            RE_TAX_RATE, "优惠税率(%)")
        one("cap_month_sales", "F2023-19", ("月销售额", "免征增值税"),
            RE_MONTH_SALES, "月销售额免征线(万元)")
        one("cap_quarter_sales", "F2023-01-ZG", ("季度销售额未超过",),
            RE_QUARTER_SALES, "季度销售额免征线(万元)")
        one("rd_general_pct", "F2023-07", ("再按照实际发生额的100%",),
            RE_ADD_PCT, "一般研发加计比例(%)")
        one("rd_general_amort", "F2023-07", ("按照无形资产成本的200%",),
            RE_AMORT_PCT, "一般无形资产摊销比例(%)")
        one("rd_special_pct", "F2023-44", ("再按照实际发生额的120%",),
            RE_ADD_PCT, "集成电路/工业母机加计比例(%)")
        one("rd_special_amort", "F2023-44", ("再按照实际发生额的120%",),
            RE_AMORT_PCT, "集成电路/工业母机摊销比例(%)")
        one("tax_deadline", "F2023-19", ("执行至",),
            None, "增值税减免截止日", kind="date")

        ms = int((time.perf_counter() - t0) * 1000)
        self.trace.add(self.NAME, "解析完成",
                       f"共抽出 {len(gates)} 个可计算门槛，全部带原文锚点", ms)
        return gates


# ---------------------------------------------------------------- 3. Matcher


class PolicyMatcherAgent:
    """匹配智能体：包一层 Matcher，把每条判定和它的理由记进 trace。"""

    NAME = "PolicyMatcher"

    def __init__(self, corpus: Corpus, trace: Tracer) -> None:
        self.matcher = Matcher(corpus)
        self.trace = trace

    def match(self, p: Profile) -> list[Verdict]:
        t0 = time.perf_counter()
        self.trace.add(self.NAME, "接收画像",
                       f"{p.name} / {p.industry} / 从业 {p.employees} 人 / "
                       f"资产 {p.assets_wan} 万 / 年应纳税所得额 "
                       f"{p.taxable_income_wan} 万 / 年销售 {p.annual_sales_wan} 万 / "
                       f"{p.vat_taxpayer}纳税人")
        verdicts = self.matcher.run_all(p)
        for v in verdicts:
            self.trace.add(self.NAME, v.level,
                           f"{v.policy_name}：{v.reason}（证据 {len(v.evidence)} 条）")
        ms = int((time.perf_counter() - t0) * 1000)
        counts = {lv: sum(1 for v in verdicts if v.level == lv)
                  for lv in (STRONG, CHECK, NA)}
        self.trace.add(self.NAME, "判定汇总",
                       f"强匹配 {counts[STRONG]} 条 / 需确认 {counts[CHECK]} 条 / "
                       f"不适用 {counts[NA]} 条", ms)
        return verdicts


# ---------------------------------------------------------------- 4. Composer


class MaterialComposer:
    """材料智能体：只把强匹配项写成申报草稿，每条都挂原文引用。"""

    NAME = "MaterialComposer"

    def __init__(self, corpus: Corpus, trace: Tracer) -> None:
        self.corpus = corpus
        self.trace = trace

    def compose(self, p: Profile, verdicts: list[Verdict]) -> dict[str, Any]:
        t0 = time.perf_counter()
        strong = [v for v in verdicts if v.level == STRONG]
        sections = []
        for v in strong:
            bullets = []
            for c in v.evidence:
                bullets.append({
                    "quote": c.quote,
                    "anchor": c.anchor,
                    "url": c.url,
                    "line_no": c.line_no,
                })
            sections.append({
                "title": v.policy_name,
                "basis": v.reason,
                "amount_wan": v.amount_wan,
                "citations": bullets,
            })
        todo = []
        for v in verdicts:
            if v.level == CHECK:
                todo.append({"policy": v.policy_name,
                             "why": v.reason,
                             "need": v.missing})
        ms = int((time.perf_counter() - t0) * 1000)
        self.trace.add(self.NAME, "生成草稿",
                       f"输出 {len(sections)} 段可引用的申报依据、"
                       f"{len(todo)} 条待补清单", ms)
        return {"sections": sections, "todo": todo}


# ---------------------------------------------------------------- 调度器


class Orchestrator:
    """调度智能体：按固定流水线串起四个角色，全程记录。"""

    NAME = "Orchestrator"

    def __init__(self, corpus: Corpus | None = None) -> None:
        self.corpus = corpus or Corpus()
        self.trace = Tracer()
        self.watcher = PolicyWatcher(self.corpus, self.trace)
        self.parser = PolicyParser(self.corpus, self.trace)
        self.matcher_agent = PolicyMatcherAgent(self.corpus, self.trace)
        self.composer = MaterialComposer(self.corpus, self.trace)

    def run(self, p: Profile) -> dict[str, Any]:
        t0 = time.perf_counter()
        self.trace.add(self.NAME, "任务下发",
                       f"企业「{p.name}」政策匹配，流水线：巡库 → 解析 → 匹配 → 出材料")
        watch = self.watcher.sweep()
        gates = self.parser.parse()
        verdicts = self.matcher_agent.match(p)
        material = self.composer.compose(p, verdicts)
        ms = int((time.perf_counter() - t0) * 1000)
        self.trace.add(self.NAME, "任务完成", f"端到端 {ms} 毫秒", ms)
        return {
            "profile": p.__dict__,
            "watch": watch,
            "gates": gates,
            "verdicts": [v.to_dict() for v in verdicts],
            "material": material,
            "trace": self.trace.to_list(),
            "elapsed_ms": ms,
        }
