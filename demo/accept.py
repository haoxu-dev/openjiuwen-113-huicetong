# -*- coding: utf-8 -*-
"""惠策通 · 验收测试

每一条都是「能失败」的断言：语料错了、正则抠错了、判定写死了、引用对不上，都会红。
运行：python accept.py
"""
from __future__ import annotations

import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

from core import (CHECK, NA, STRONG, Corpus, Corpus, Matcher, Profile)
from agents import Orchestrator

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print(("  ok  " if cond else "  FAIL") + f"  {name}" + (f"   [{detail}]" if detail else ""))


def section(t: str) -> None:
    print("\n" + t)


corpus = Corpus()

# ---------------------------------------------------------------- 1. 语料
section("1. 语料必须是真从 gov.cn 取的原文")
check("至少 9 份文件（含现行 F2023-07）", len(corpus.doc_ids()) >= 9, f"{len(corpus.doc_ids())} 份")
for did in corpus.doc_ids():
    u = corpus.doc_url(did)
    check(f"{did} 带 gov.cn 原始 URL", "gov.cn" in u, u[:52])
    check(f"{did} 正文非空", len("\n".join(corpus.lines(did))) > 80,
          f"{len(corpus.lines(did))} 条")
check("没有沿用软 404 的通用首页",
      all("中国政府网_中央人民政府门户网站" != corpus.doc_title(d)
          for d in corpus.doc_ids()))

# ---------------------------------------------------------------- 2. 原文关键句必须逐字存在
section("2. 关键条款必须能在原文里逐字找到（不是改写）")
MUST = [
    ("F2023-12", "对小型微利企业减按25%计算应纳税所得额，按20%的税率缴纳企业所得税"),
    ("F2023-12", "年度应纳税所得额不超过300万元、从业人数不超过300人、资产总额不超过5000万元"),
    ("F2023-19", "对月销售额10万元以下（含本数）的增值税小规模纳税人，免征增值税"),
    ("F2023-19", "减按1%征收率征收增值税"),
    ("F2023-07", "再按照实际发生额的100%在税前加计扣除"),
    ("F2023-07", "按照无形资产成本的200%在税前摊销"),
    ("F2023-07", "财政部 税务总局 科技部公告2022年第16号"),
    ("F2023-44", "再按照实际发生额的120%在税前扣除"),
    ("F2023-44", "按照无形资产成本的220%在税前摊销"),
    ("F2022-63-JD", "暂不列为我们培育的对象"),
    ("F2022-63-JD", "不委托任何机构"),
]
for did, needle in MUST:
    body = "\n".join(corpus.lines(did))
    check(f"{did} 含「{needle[:22]}…」", needle in body)

# ---------------------------------------------------------------- 3. 正则抽取
section("3. 数值门槛必须从原文抽出，且抽错会抛错")
m = Matcher(corpus)
g = {
    "income": re.search(r"不超过(\d+)万元", corpus.find("F2023-12", "三个条件").text),
    "people": re.search(r"从业人数不超过(\d+)人", corpus.find("F2023-12", "三个条件").text),
    "assets": re.search(r"资产总额不超过(\d+)万元", corpus.find("F2023-12", "三个条件").text),
    "deduct": re.search(r"减按(\d+)%", corpus.find("F2023-12", "延续执行").text),
    "rate": re.search(r"按(\d+)%的税率", corpus.find("F2023-12", "延续执行").text),
}
check("年应纳税所得额上限 = 300 万元", g["income"] and g["income"].group(1) == "300")
check("从业人数上限 = 300 人", g["people"] and g["people"].group(1) == "300")
check("资产总额上限 = 5000 万元", g["assets"] and g["assets"].group(1) == "5000")
check("减计比例 = 25%", g["deduct"] and g["deduct"].group(1) == "25")
check("优惠税率 = 20%", g["rate"] and g["rate"].group(1) == "20")

try:
    corpus.find("F2023-19", "这句话原文里肯定没有")
    check("找不到条款时抛 LookupError", False)
except LookupError:
    check("找不到条款时抛 LookupError", True)

# ---------------------------------------------------------------- 4. 三值判定
section("4. 三值判定：不同输入必须给出不同结论")
A = dict(name="A", industry="专用设备制造业", employees=128, assets_wan=4680.0,
         taxable_income_wan=268.0, annual_sales_wan=96.0, vat_taxpayer="小规模",
         rd_expense_wan=186.0, is_tech_sme=True, is_ic_or_machine_tool=False,
         ip_formed=False)
B = dict(A, name="B", industry="软件和信息技术服务业", employees=50,
         assets_wan=1000.0, taxable_income_wan=100.0, annual_sales_wan=600.0,
         vat_taxpayer="一般", rd_expense_wan=80.0)
C = dict(A, name="C", industry="餐饮业", employees=420, assets_wan=4680.0,
         taxable_income_wan=680.0, annual_sales_wan=3600.0, vat_taxpayer="一般",
         rd_expense_wan=0.0, is_tech_sme=False)
D = dict(A, name="D", industry="", employees=None, assets_wan=None,
         taxable_income_wan=None, annual_sales_wan=None, rd_expense_wan=None,
         is_tech_sme=None, is_ic_or_machine_tool=None)


def verdicts(raw):
    return {v.policy_key: v for v in m.run_all(Profile.from_dict(raw))}


va, vb, vc, vd = verdicts(A), verdicts(B), verdicts(C), verdicts(D)

check("A：小微所得税 = 强匹配", va["small_profit_income_tax"].level == STRONG,
      va["small_profit_income_tax"].reason[:36])
check("A：研发加计 = 强匹配", va["rd_super_deduction"].level == STRONG)
check("A：专精特新 = 需确认", va["specialized_sme"].level == CHECK)

check("B：一般纳税人 → 增值税 = 不适用", vb["vat_small_scale"].level == NA,
      vb["vat_small_scale"].reason[:30])
check("B：仍属小微 → 小微所得税 = 强匹配",
      vb["small_profit_income_tax"].level == STRONG)
check("B：非小规模但属小微 → 六税两费 = 强匹配",
      vb["six_taxes_two_fees"].level == STRONG, vb["six_taxes_two_fees"].reason[:34])

check("C：所得 680 万 → 小微所得税 = 不适用",
      vc["small_profit_income_tax"].level == NA)
check("C：餐饮业 → 专精特新 = 不适用", vc["specialized_sme"].level == NA,
      vc["specialized_sme"].reason[:30])
check("C：研发费用为 0 → 研发加计 = 不适用", vc["rd_super_deduction"].level == NA)
check("C：五项全不适用", all(v.level == NA for v in vc.values()))

check("D：信息缺失 → 至少 3 项需确认",
      sum(1 for v in vd.values() if v.level == CHECK) >= 3)
check("D：需确认项必须列出缺哪些字段",
      all(v.missing for v in vd.values() if v.level == CHECK))

check("同一政策在四种输入下出现过至少两种取值",
      len({va["small_profit_income_tax"].level,
           vc["small_profit_income_tax"].level,
           vd["small_profit_income_tax"].level}) >= 2)

# ---------------------------------------------------------------- 5. 金额算式
section("5. 金额必须按原文口径算，不能拍脑袋")
# 268 万 × 25% 计入应纳税所得额 × 20% 税率 = 13.4 万
check("A 小微所得税估算 = 268×25%×20% = 13.40 万元",
      va["small_profit_income_tax"].amount_wan is not None
      and abs(va["small_profit_income_tax"].amount_wan - 13.40) < 1e-6,
      str(va["small_profit_income_tax"].amount_wan))
# 186 万 × 100% = 186 万
check("A 研发加计估算 = 186×100% = 186.00 万元",
      abs(va["rd_super_deduction"].amount_wan - 186.0) < 1e-6,
      str(va["rd_super_deduction"].amount_wan))

# ---------------------------------------------------------------- 6. 证据链
section("6. 每条判定都必须带可回查的原文锚点")
for label, vs in (("A", va), ("B", vb), ("C", vc)):
    for k, v in vs.items():
        if v.level == NA and not v.evidence:
            check(f"{label}/{k} 不适用项也要有原文依据", False)
        for c in v.evidence:
            ok = (c.line_no < len(corpus.lines(c.doc_id))
                  and corpus.lines(c.doc_id)[c.line_no] == c.text)
            check(f"{label}/{k} 锚点 {c.anchor} 内容与语料逐字一致", ok)
            check(f"{label}/{k} 锚点 {c.anchor} 带 gov.cn URL", "gov.cn" in c.url)

# ---------------------------------------------------------------- 7. 编排
section("7. 四个智能体必须都真的跑了")
r = Orchestrator(corpus).run(Profile.from_dict(A))
agents_seen = {t["agent"] for t in r["trace"]}
for a in ("Orchestrator", "PolicyWatcher", "PolicyParser",
          "PolicyMatcher", "MaterialComposer"):
    check(f"trace 里出现 {a}", a in agents_seen)
check("trace 至少 25 步", len(r["trace"]) >= 25, f"{len(r['trace'])} 步")
check("抽出的门槛 ≥ 10 个", len(r["gates"]) >= 10, f"{len(r['gates'])} 个")
check("每个门槛都带原文命中串",
      all(g["matched_text"] for g in r["gates"].values()))

# 12 个门槛逐个核对：值要对、锚点要对、命中串必须真的在那一行里
EXPECT = {
    "cap_income": 300.0, "cap_people": 300.0, "cap_assets": 5000.0,
    "deduct_ratio": 25.0, "tax_rate": 20.0,
    "cap_month_sales": 10.0, "cap_quarter_sales": 30.0,
    "rd_general_pct": 100.0, "rd_general_amort": 200.0,
    "rd_special_pct": 120.0, "rd_special_amort": 220.0,
}
for k, want in EXPECT.items():
    g = r["gates"].get(k)
    ok = g is not None and abs(float(g["value"]) - want) < 1e-9
    check(f"门槛 {k} = {want:g}", ok, "" if g is None else str(g["value"]))
for k, g in r["gates"].items():
    doc_id, _, ln = g["anchor"].partition("#L")
    line = corpus.lines(doc_id)[int(ln)]
    check(f"门槛 {k} 的命中串在原文第 {ln} 行里逐字存在", g["matched_text"] in line,
          g["matched_text"][:28])
check("材料草稿只包含强匹配项",
      len(r["material"]["sections"]) == sum(1 for v in r["verdicts"]
                                            if v["level"] == STRONG))
check("端到端 < 3000 ms", r["elapsed_ms"] < 3000, f"{r['elapsed_ms']} ms")
check("结果可 JSON 序列化", len(json.dumps(r, ensure_ascii=False)) > 5000)

# ---------------------------------------------------------------- 8. HTTP
section("8. 网页接口")
try:
    from fastapi.testclient import TestClient
    import server as srv
    tc = TestClient(srv.app)
    check("GET / 返回 200", tc.get("/").status_code == 200)
    cj = tc.get("/api/corpus").json()
    check("GET /api/corpus 有 9 份以上文件", len(cj["docs"]) >= 9)
    check("总条款数 ≥ 140", cj["total_lines"] >= 140, str(cj["total_lines"]))
    rr = tc.post("/api/match", json=A)
    check("POST /api/match 返回 200", rr.status_code == 200)
    dd = rr.json()
    check("返回 5 条判定", len(dd["verdicts"]) == 5)
    check("返回 trace", len(dd["trace"]) >= 25)
    html = tc.get("/").text
    check("页面不再采集已作废的科技型身份门槛", 'id="f-techsme"' not in html)
    check("页面仍采集现行 120% 档身份", 'id="f-ic"' in html)
except Exception as e:  # noqa: BLE001
    check("HTTP 测试跑通", False, repr(e)[:90])

# ---------------------------------------------------------------- 汇总
print("\n" + "=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
if FAIL:
    for f in FAIL:
        print("  FAILED:", f)
    sys.exit(1)
print("全部通过")
