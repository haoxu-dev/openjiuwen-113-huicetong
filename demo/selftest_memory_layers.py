# -*- coding: utf-8 -*-
"""三层记忆库自检：独立文件，不改动已 blob 锚定的 selftest.py。"""
import sys

from agents import Orchestrator
from core import Corpus, Profile
from memory_layers import MemoryLayers

c = Corpus()
p = Profile.from_dict({
    "name": "苏州恒锐智能装备", "industry": "智能装备", "employees": 128,
    "assets_wan": 4680, "taxable_income_wan": 268, "rd_expense_wan": 186,
    "vat_taxpayer": "一般纳税人", "is_tech_sme": True,
})
r = Orchestrator(c).run(p)
layers = MemoryLayers().build(
    {k: getattr(p, k) for k in p.__dataclass_fields__}, r["verdicts"])

facts = layers["fact"]["filled"]
assert "employees" in facts, facts
assert None not in facts.values(), facts
assert "missing" in layers["fact"], layers["fact"]
assert layers["clause"]["count"] > 0, layers["clause"]
assert all(isinstance(a["line_no"], int) for a in layers["clause"]["anchors"]), layers["clause"]
assert all(a["anchor"] and a["url"] and "gov.cn" in a["url"]
           for a in layers["clause"]["anchors"]), layers["clause"]
assert isinstance(layers["experience"]["records"], int), layers["experience"]
assert "hints" in layers["experience"], layers["experience"]

print("三层记忆库自检：事实层 %d 项 / 条款层 %d 锚点 / 经验层 %d 条，全过" % (
    len(facts), layers["clause"]["count"], layers["experience"]["records"]))
sys.exit(0)
