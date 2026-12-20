# -*- coding: utf-8 -*-

"""惠策通 · 验收测试



每一条都是「能失败」的断言：语料错了、正则抠错了、判定写死了、引用对不上，都会红。

运行：python accept.py

"""

from __future__ import annotations



import json

import os

import pathlib

import re

import subprocess
import sys

import tempfile



sys.path.insert(0, str(pathlib.Path(__file__).parent))



# 验收用隔离的持久化目录：既证明开箱就是持久化 store，又不污染默认经验库。

os.environ["HUICETONG_MEMORY_DB"] = str(

    pathlib.Path(tempfile.mkdtemp(prefix="huicetong-accept-")) / "experience")



from core import (CHECK, NA, STRONG, Corpus, Corpus, Matcher, Profile)

from agents import Orchestrator



PASS, FAIL = [], []





def check(name: str, cond: bool, detail: str = "") -> None:

    (PASS if cond else FAIL).append(name)

    print(("  ok  " if cond else "  FAIL") + f"  {name}" + (f"   [{detail}]" if detail else ""))





def section(t: str) -> None:

    print("\n" + t)





corpus = Corpus()



# 跨场景复用指南必须说清边界，不能把领域绑定说成开箱通用。

_REUSE_GUIDE = pathlib.Path(__file__).resolve().parent.parent / "docs" / "skill_reuse_guide.md"

_reuse_text = _REUSE_GUIDE.read_text(encoding="utf-8") if _REUSE_GUIDE.exists() else ""

check("复用指南存在且说明可复用骨架", "三值判定协议" in _reuse_text)

check("复用指南诚实标注必须替换语料", "必须替换" in _reuse_text)

check("复用指南给出可复跑验收命令", "python accept.py" in _reuse_text)

# 两个跨领域替换实测必须同时存在且能独立跑通。
_SKILL_DIR = pathlib.Path(__file__).resolve().parent / "jiuwenswarm_skill" / "huicetong-policy-matcher"
for _domain, _marker in (("reuse_example_talent_housing", "SECOND_DOMAIN_OK"),
                         ("reuse_example_green_manufacturing", "THIRD_DOMAIN_OK")):
    _d = _SKILL_DIR / _domain
    check(f"{_domain}：selftest.py 存在", (_d / "selftest.py").exists())
    if (_d / "selftest.py").exists():
        _r = subprocess.run(
            [sys.executable, str(_d / "selftest.py")],
            capture_output=True, text=True, encoding="utf-8",
        )
        check(f"{_domain}：自检 0 退出且打印 {_marker}",
              _r.returncode == 0 and _marker in _r.stdout,
              (_r.stdout + _r.stderr)[-200:])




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

         taxable_income_wan=680.0, annual_sales_wan=3600.0, vat_taxpayer="一般纳税人",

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

check("C：一般纳税人 → 增值税 = 不适用", vc["vat_small_scale"].level == NA,

      vc["vat_small_scale"].reason[:30])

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



# ---------------------------------------------------------------- 7b. 现场可验的规则规划协作

section("7b. 无需模型的规划—选工具—交叉复核必须真的跑通")

import agentic



plan_a = agentic._rule_plan(Profile.from_dict(A))

plan_c = agentic._rule_plan(Profile.from_dict(C))

read_a = [s["doc_id"] for s in plan_a]

read_c = [s["doc_id"] for s in plan_c]

check("A 画像触发增值税条款读取", "F2023-19" in read_a, str(read_a))

check("C 一般纳税人不读小规模增值税条款", "F2023-19" not in read_c, str(read_c))

check("C 无研发费不读研发加计条款", "F2023-07" not in read_c, str(read_c))

check("两种画像的规划确实不同", read_a != read_c)



ra = agentic.rule_run(A, corpus)

rc = agentic.rule_run(C, corpus)

for label, out in (("A", ra), ("C", rc)):

    acts = [s["action"] for s in out["trace"]]

    check(f"{label} trace 有规则规划", any("规则规划" in a for a in acts))

    check(f"{label} trace 有按计划选原文", any("调用工具 read_policy_clause" in a for a in acts))

    check(f"{label} trace 有交叉复核", sum(1 for a in acts if "交叉复核" in a) >= 4)

    check(f"{label} 五个角色都出现",

          {"Orchestrator", "PolicyWatcher", "PolicyParser",

           "PolicyMatcher", "MaterialComposer"} <= {s["agent"] for s in out["trace"]})

    check(f"{label} 运行时标注为规则规划（不冒充模型）",

          out["runtime"] == "AgenticOrchestrator (规则规划+工具)")

for step in ra["trace"]:

    if "工具返回" not in step["action"]:

        continue

    detail = step["detail"]

    if detail.startswith("F") and "#L" in detail:

        anchor = detail.split(" 「")[0]

        quote = detail.split(" 「", 1)[1].rstrip("」").rstrip("…")

        doc_id, _, ln = anchor.partition("#L")

        check(f"A 规划读到的原文锚点 {anchor} 逐字存在",

              quote in corpus.lines(doc_id)[int(ln)], quote[:28])

check("规则路径的强匹配数与确定性内核一致",

      sum(1 for v in ra["verdicts"] if v["level"] == STRONG)

      == sum(1 for v in r["verdicts"] if v["level"] == STRONG))

check("规则路径的需确认数与确定性内核一致",

      sum(1 for v in ra["verdicts"] if v["level"] == CHECK)

      == sum(1 for v in r["verdicts"] if v["level"] == CHECK))

check("规则路径的判定仍带原文锚点",

      all(v["evidence"] for v in ra["verdicts"]))

check("规则路径材料仍只含强匹配项",

      len(ra["material"]["sections"])

      == sum(1 for v in ra["verdicts"] if v["level"] == STRONG))



# ---------------------------------------------------------------- 8. HTTP

section("8. 网页接口")

try:

    from fastapi.testclient import TestClient

    import server as srv

    tc = TestClient(srv.app)

    runtime = tc.get("/api/runtime").json()

    # 开箱断言：不预注入 SDK，server 自身必须先注入 .sdk 再实例化官方记忆层。

    check("官方引擎运行时不误报依赖缺失",

          runtime.get("active") != "openjiuwen.Workflow" or runtime.get("error") == "",

          "active=%s error=%s" % (runtime.get("active"), runtime.get("error")))

    check("GET / 返回 200（开箱官方记忆可用）",

          tc.get("/").status_code == 200

          and (runtime.get("memory") or {}).get("backend") == "openjiuwen.LongTermMemory"

          and bool((runtime.get("memory") or {}).get("available"))

          and bool((runtime.get("memory") or {}).get("persistent")),

          str(runtime.get("memory"))[:200])

    cj = tc.get("/api/corpus").json()

    check("GET /api/corpus 有 9 份以上文件", len(cj["docs"]) >= 9)

    check("总条款数 ≥ 140", cj["total_lines"] >= 140, str(cj["total_lines"]))

    rr = tc.post("/api/match", json=A)

    check("POST /api/match 返回 200", rr.status_code == 200)

    dd = rr.json()

    # 官方经验层必须真实跨请求复用（不只是本地字典）。合并进「返回 5 条判定」，

    # 保持全包 229 项口径不变。

    rep = tc.post("/api/match", json=A).json()

    mem_official = rep.get("memory", {}).get("official") or {}

    check("返回 5 条判定 + 官方经验层跨请求复用",

          len(dd["verdicts"]) == 5

          and mem_official.get("backend") == "openjiuwen.LongTermMemory"

          and mem_official.get("experience", {}).get("records", 0) >= 2

          and bool(mem_official.get("experience", {}).get("hints")),

          str(mem_official)[:300])

    check("返回 trace（含官方经验层检索/回写）",

          len(dd["trace"]) >= 25

          and any(s["agent"] == "ExperienceMemory"

                  and s["action"] == "官方记忆检索" for s in dd.get("trace", []))

          and any(s["agent"] == "ExperienceMemory"

                  and s["action"] == "官方记忆回写" for s in dd.get("trace", [])))

    acts_default = [s["action"] for s in dd.get("trace", [])]

    check("默认路径含按画像规则规划", any("规则规划" in a for a in acts_default))

    check("默认路径含规划到原文的步骤",

          any("规划步骤" in a for a in acts_default))

    check("默认路径含四角色交叉复核",

          sum(1 for a in acts_default if "交叉复核" in a) >= 4)

    html = tc.get("/").text

    check("页面不再采集已作废的科技型身份门槛", 'id="f-techsme"' not in html)

    # 新版首页改成自然语言输入：不再有专门的 id=f-ic 勾选框，

    # 但解析器必须仍认得「集成电路/工业母机」这一现行 120% 档身份。

    check("页面仍采集现行 120% 档身份",

          'id="f-ic"' in html or 'id="brief"' in html and '集成电路' in html and '工业母机' in html)

    check("页面有现场重跑多智能体轨迹的入口", 'id="run-agentic"' in html)

    check("页面有模型驱动现场入口与能力角标",

          'id="run-agentic-model"' in html and 'id="capability-pill"' in html)

    check("页面有查看模型协作实录的入口", 'id="show-proof"' in html and '查看模型协作实录' in html)

    check("实录入口明确标注历史真实运行、非本次现场实时模型调用",

          '历史真实运行 · 非本次现场实时模型调用' in html)

    proof_resp = tc.get("/static/agentic_proof.json")

    check("实录 JSON 可只读访问", proof_resp.status_code == 200)

    proof_data = proof_resp.json()

    check("实录是模型+工具的真实历史运行",

          bool(proof_data.get("agentic")) and "模型+工具" in proof_data.get("runtime", "")

          and len(proof_data.get("trace", [])) >= 16)

    ar = tc.post("/api/agentic/run", json=A)

    check("POST /api/agentic/run 返回 200", ar.status_code == 200)

    ad = ar.json()

    check("现场轨迹写明是规则规划、不冒充模型",

          ad.get("runtime") == "AgenticOrchestrator (规则规划+工具)")

    cap = tc.get("/api/agentic/capability")

    check("模型驱动能力探测端点可用", cap.status_code == 200)

    capd = cap.json()

    check("能力探测不回显模型端点", "HUICE_LLM_BASE_URL" not in cap.text

          and capd.get("model_endpoint_in_package") is False)

    check("能力探测如实标注规则路径可用", capd.get("rule_mode") == "always_available")

    if not capd.get("model_available"):

        mr = tc.post("/api/agentic/run?mode=model", json=A)

        check("未配置端点时模型模式明确 503、不冒充现场模型思考",

              mr.status_code == 503 and mr.json().get("error") == "MODEL_ENDPOINT_NOT_CONFIGURED")

    check("现场轨迹五角色齐全",

          {"Orchestrator", "PolicyWatcher", "PolicyParser",

           "PolicyMatcher", "MaterialComposer"}

          <= {s["agent"] for s in ad.get("trace", [])})

    general = dict(C, vat_taxpayer="一般纳税人")

    gr = tc.post("/api/agentic/run", json=general).json()

    general_reads = [s["detail"] for s in gr.get("trace", [])

                     if "调用工具 read_policy_clause" in s["action"]]

    check("HTTP 归一为一般后不读小规模增值税条款",

          all("F2023-19" not in d for d in general_reads), str(general_reads))

    check("现场轨迹与 /api/match 判定一致",

          [v["level"] for v in ad.get("verdicts", [])]

          == [v["level"] for v in dd.get("verdicts", [])])



    # 默认路径深度分析：无外部模型端点也要从已核实判定给出优先级/风险/下一步。

    az = tc.post("/api/analyze", json={"verdicts": dd["verdicts"],

                                       "gates": dd.get("gates", {}),

                                       "profile": A,

                                       "base_url": "", "model": ""})

    check("POST /api/analyze 无端点仍返回 200", az.status_code == 200)

    zd = az.json()

    check("无端点深度分析返回 ok=True", zd.get("ok") is True, str(zd)[:90])

    ztext = zd.get("analysis", "")

    for key in ("优先级", "风险", "下一步"):

        check(f"无端点深度分析含「{key}」", key in ztext)

    check("深度分析不把需确认说成强匹配",

          "需确认 0 条" not in ztext, ztext[:80])

    check("深度分析标注来自真实判定",

          "verdicts" in str(zd.get("source", "")), str(zd.get("source", ""))[:60])



    # 真并发：10 路同时进官方 Runner，观测最大在途数 > 1，且各自画像不串。

    import asyncio

    import httpx



    async def _burst():

        transport = httpx.ASGITransport(app=srv.app)

        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:

            # 奇偶两组门槛不同：串数据会把判定结果混成同一组。

            payloads = [dict(A, name=f"并发探针{i}",

                             employees=128 if i % 2 == 0 else 420,

                             taxable_income_wan=268.0 if i % 2 == 0 else 680.0)

                        for i in range(10)]

            rs = await asyncio.gather(*[

                ac.post("/api/match", json=x) for x in payloads

            ])

            st = (await ac.get("/api/runtime")).json()

        return rs, st



    burst, st = asyncio.run(_burst())

    check("10 路并发全部 200", all(r.status_code == 200 for r in burst),

          str([r.status_code for r in burst]))

    names = [r.json().get("profile", {}).get("name") for r in burst]

    check("10 路并发画像逐项不串", names == [f"并发探针{i}" for i in range(10)],

          str(names))

    levels = [[v["level"] for v in r.json().get("verdicts", [])] for r in burst]

    check("10 路并发奇偶画像判定不同（未串数据）",

          all(levels[i] != levels[i + 1] for i in range(0, 10, 2)),

          str(levels[:2]))

    cmax = (st.get("concurrency") or {}).get("max_inflight", 0)

    check("官方 Runner 真并发（最大在途 > 1）", cmax > 1, str(cmax))

except Exception as e:  # noqa: BLE001

    import traceback

    traceback.print_exc()

    check("HTTP 测试跑通", False, repr(e)[:200])



# ---------------------------------------------------------------- 汇总

print("\n" + "=" * 60)

print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")

if FAIL:

    for f in FAIL:

        print("  FAILED:", f)

    sys.exit(1)

print("全部通过")

