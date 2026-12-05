# -*- coding: utf-8 -*-
"""惠策通 · 命令行自检（不依赖网页，用来证明内核真的在算）。"""
import json
import sys

from agents import Orchestrator
from core import Profile

PROFILE = {
    "name": "常州阿尔法精密机械有限公司",
    "industry": "通用设备制造业",
    "employees": 86,
    "assets_wan": 3120.0,
    "taxable_income_wan": 268.0,
    "annual_sales_wan": 96.0,
    "vat_taxpayer": "小规模",
    "rd_expense_wan": 142.0,
    "is_tech_sme": True,
    "is_ic_or_machine_tool": False,
    "ip_formed": False,
}

# 同一套逻辑跑四种典型企业形态，证明三个值都会真实出现、且不是写死的
CASES = {
    "A 小规模·小微·有研发": PROFILE,
    "B 一般纳税人但属小微": {
        "name": "南京云枢软件有限公司", "industry": "软件和信息技术服务业",
        "employees": 50, "assets_wan": 1000.0, "taxable_income_wan": 100.0,
        "annual_sales_wan": 600.0, "vat_taxpayer": "一般",
        "rd_expense_wan": 80.0, "is_tech_sme": True,
        "is_ic_or_machine_tool": False, "ip_formed": True,
    },
    "C 餐饮业·大额所得": {
        "name": "杭州味远餐饮管理有限公司", "industry": "餐饮业",
        "employees": 420, "assets_wan": 4680.0, "taxable_income_wan": 680.0,
        "annual_sales_wan": 3600.0, "vat_taxpayer": "一般",
        "rd_expense_wan": 0.0, "is_tech_sme": False,
        "is_ic_or_machine_tool": False, "ip_formed": False,
    },
    "D 信息大面积缺失": {
        "name": "待补录企业", "industry": "", "employees": None,
        "assets_wan": None, "taxable_income_wan": None,
        "annual_sales_wan": None, "vat_taxpayer": "小规模",
        "rd_expense_wan": None, "is_tech_sme": None,
        "is_ic_or_machine_tool": None, "ip_formed": None,
    },
}


def main() -> int:
    p = Profile.from_dict(PROFILE)
    result = Orchestrator().run(p)

    print("=" * 78)
    print("企业画像：", p.name)
    print("=" * 78)
    print(f"\n【PolicyWatcher】扫描 {len(result['watch']['docs'])} 份政府文件、"
          f"{result['watch']['total_lines']} 条原文条款")
    for d in result["watch"]["docs"]:
        print(f"    {d['doc_id']:14s} {d['lines']:3d}条  {d['title'][:40]}")
        print(f"    {'':14s}         {d['url']}")

    print(f"\n【PolicyParser】抽出 {len(result['gates'])} 个可计算门槛")
    for k, g in result["gates"].items():
        print(f"    {g['label']:26s} = {str(g['value']):10s} "
              f"命中「{g['matched_text'][:22]}」 → {g['anchor']}")

    print("\n【PolicyMatcher】三值判定")
    for v in result["verdicts"]:
        amt = f"  估算 {v['amount_wan']:.2f} 万元" if v["amount_wan"] else ""
        print(f"    [{v['level']}] {v['policy_name']}{amt}")
        print(f"        {v['reason']}")
        for e in v["evidence"]:
            print(f"        引用 {e['anchor']}  {e['text'][:56]}…")

    print("\n【MaterialComposer】申报依据草稿")
    for s in result["material"]["sections"]:
        print(f"    - {s['title']}")
        for c in s["citations"]:
            print(f"        {c['anchor']}  {c['quote'][:52]}…")
    print(f"    待补事项 {len(result['material']['todo'])} 条：")
    for t in result["material"]["todo"]:
        print(f"        · {t['policy']} —— 缺 {t['need']}")

    print("\n【trace】共 %d 步，端到端 %d 毫秒"
          % (len(result["trace"]), result["elapsed_ms"]))

    # ---- 四个形态跑一遍，证明三个值都不是写死的 ----
    print("\n" + "=" * 78)
    print("对照：四种企业形态的判定分布（同一套规则，不同输入）")
    print("=" * 78)
    totals = {"强匹配": 0, "需确认": 0, "不适用": 0}
    for label, raw in CASES.items():
        r = Orchestrator().run(Profile.from_dict(raw))
        line = []
        for v in r["verdicts"]:
            totals[v["level"]] += 1
            mark = {"强匹配": "✓", "需确认": "?", "不适用": "×"}[v["level"]]
            line.append(f"{mark}{v['policy_name'][:6]}")
        print(f"  {label:22s}  {' '.join(line)}")
    print(f"\n  四次合计：强匹配 {totals['强匹配']} / "
          f"需确认 {totals['需确认']} / 不适用 {totals['不适用']}")
    assert totals["强匹配"] > 0 and totals["需确认"] > 0 and totals["不适用"] > 0, \
        "三值必须都出现过，否则说明判定被写死了"
    print("  ✓ 三个取值全部真实出现")

    print("\nJSON 长度:", len(json.dumps(result, ensure_ascii=False)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
