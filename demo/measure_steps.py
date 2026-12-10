# -*- coding: utf-8 -*-
"""实测默认官方 Workflow 在不同画像下的轨迹步数范围。"""
import sys, pathlib, asyncio, json, logging, io, contextlib
d = str(pathlib.Path(__file__).parent.resolve())
sys.path.insert(0, d)
sys.path.insert(0, str(pathlib.Path(d) / ".sdk"))
for name in ("openjiuwen", "common", "agentic"):
    logging.getLogger(name).setLevel(logging.ERROR)

buf = io.StringIO()
with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
    import jiuwen_runtime as jr

profiles = [
    {"name": "A", "industry": "通用设备制造业", "employees": 86, "assets_wan": 3120,
     "taxable_income_wan": 268, "annual_sales_wan": 96, "vat_taxpayer": "小规模",
     "rd_expense_wan": 142},
    {"name": "B", "industry": "软件和信息技术服务业", "employees": 220, "assets_wan": 8800,
     "taxable_income_wan": 620, "annual_sales_wan": 320, "vat_taxpayer": "一般",
     "rd_expense_wan": 380},
    {"name": "C", "industry": "批发业", "employees": 12, "assets_wan": 800,
     "taxable_income_wan": None, "annual_sales_wan": 60, "vat_taxpayer": "小规模"},
    {"name": "D", "industry": "工业", "employees": 300, "assets_wan": 15000,
     "taxable_income_wan": 1200, "annual_sales_wan": 500, "vat_taxpayer": "一般",
     "rd_expense_wan": 60},
]

async def main():
    results = []
    for p in profiles:
        out = await jr.run(p)
        results.append((p["name"], len(out.get("trace", []))))
    print("TRACE_STEPS", json.dumps(results, ensure_ascii=False))

asyncio.run(main())
