# -*- coding: utf-8 -*-
"""惠策通 · 界面回归自检（离线，只读 demo/web/index.html）。

断言：科技主视觉骨架（WebGL/雷达/粒子/HUD）、真实运行时读数读取、单输入框与结果先行、
技术入口收进折叠区、本地处理声明、数据仪表/判定着色，以及画像单位、批量说明、渠道中文名、
用时格式、原文条数单位、否定句解析、判定卡金额行去重、增值税文案、实录口径、材料草稿、内联补字段。

运行：python selftest_ui.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HTML = Path(__file__).resolve().parent / "web" / "index.html"
html = HTML.read_text(encoding="utf-8")

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool) -> None:
    (PASS if cond else FAIL).append(name)


# ---------------- 科技主视觉 / 可用性骨架 ----------------
check(
    "科技主视觉骨架：WebGL 极光画布 + Canvas 政策雷达 + 粒子层 + HUD 读数",
    all(
        x in html
        for x in [
            'id="glbg"',
            'id="radar"',
            'id="particle-net"',
            "radar-stage",
            'id="rt-engine"',
            "getContext('webgl'",
            "uMouse",
            'data-gauge="strong"',
            'data-count="strong"',
            'id="ticker-track"',
        ]
    ),
)
check(
    "真实数据联动：运行时读数读取 d.active（openjiuwen.Workflow），显示 153 条原文",
    "d.active||d.engine" in html
    and "Radar.setEngine" in html
    and 'id="fact-lines"' in html
    and "153 条原文锚点" in html,
)
check(
    "首屏仍以输入/结果为主：只有一个 textarea，结果区在技术细节折叠区之前",
    html.count("<textarea") == 1
    and 'id="brief"' in html
    and html.find('id="results"') < html.find('id="tech-fold"')
    and 'id="chips"' in html
    and "recognized-label" in html,
)
check(
    "技术入口收在底部折叠区：批量/通知/实录按钮都在 #tech-fold 之后",
    all(x in html for x in ['id="tech-fold"', 'id="process"', 'id="trace"', 'id="extras"',
                            'id="chip-batch"', 'id="chip-channels"', 'id="chip-proof"'])
    and html.find('id="chip-batch"') > html.find('id="tech-fold"'),
)
check(
    "页面保留本地处理提示与免责声明",
    ("本机处理 · 不上传" in html or "数据仅在本机处理，不上传" in html)
    and "不替代主管部门意见" in html
    and "政策原文来自 gov.cn 公开文件" in html,
)
check(
    "判定结果按三档着色，折叠区有流程状态元素",
    "LEVEL_CLS[v.level]||'na'" in html
    and ".verdict.check::before" in html
    and ".badge.na" in html
    and all(x in html for x in ["st-watch", "st-parse", "st-match", "st-compose"]),
)

# ---------------- 功能与数据文案 ----------------
check(
    "画像字段带单位（人数/资产/销售额/所得额/研发费）",
    all(
        s in html
        for s in [
            "p.employees+' 人'",
            "p.assets_wan+' 万'",
            "p.annual_sales_wan+' 万'",
            "p.taxable_income_wan+' 万'",
            "p.rd_expense_wan+' 万'",
        ]
    ),
)
check("批量对照企业带规模与所得额说明", "name:'对照企业（420 人 · 所得额 680 万）'" in html)
check(
    "通知渠道显示中文名（企业微信/钉钉/飞书）",
    all(
        s in html
        for s in [
            "wecom:'企业微信 · Markdown 模板'",
            "dingtalk:'钉钉 · Markdown 模板'",
            "feishu:'飞书 · 交互卡片 JSON'",
        ]
    ),
)
check(
    "用时按毫秒/秒显示（fmtMs：不足 1 毫秒 / 毫秒 / 秒）",
    "function fmtMs(ms){" in html and "return ms>=1000?(ms/1000).toFixed(1)+' 秒'" in html,
)
check(
    "核对结果原文条数带单位（153 条）",
    "((d.watch&&d.watch.total_lines)||153)+' 条'" in html and '<b id="fact-lines">153</b>' in html,
)
check(
    "样例否定句解析不误判：未形成无形资产、不是科技型、未认定创新型",
    "const ip=/未形成无形资产|没有形成成果|未形成成果/.test(s)?false:" in html
    and "const tech=/不是科技型|非科技型|未认定科技型/.test(s)?false:" in html
    and "const innovative=/未认定创新型|尚未认定创新型|非创新型|不是创新型/.test(s)?false:" in html,
)
check(
    "判定卡金额行去重：结论只给约数，金额口径另起一行",
    "return '按你的数字，约 '+esc(String(Number(v.amount_wan)))+' 万元';" in html
    and '<div class="amount">金额口径：' in html,
)
check(
    "增值税免征文案带免税额、免征线与主管部门口径",
    "在免征线以内" in html and "可全额免征；以主管部门口径为准" in html,
)
check(
    "判定卡按档位着色并带入场索引",
    "LEVEL_CLS[v.level]||'na'" in html
    and ".verdict.check::before" in html
    and ".badge.na" in html
    and "style=\"--i:'+i+'\"" in html,
)
check("实录入口标注「历史真实运行 · 非本次现场实时模型调用」", "'历史真实运行 · 非本次现场实时模型调用 · '" in html)
check(
    "备料智能体草稿上屏：结果区渲染「申报材料草稿」与待补清单",
    "const mat=d.material||{}" in html
    and "申报材料草稿" in html
    and "draft-todo" in html
    and "还需补齐（补齐通过核对后才写进草稿）" in html,
)
check(
    "「现在补上」改为页内内联输入，不再弹 window.prompt",
    "window.prompt(" not in html
    and "inline-fix" in html
    and "inline-ok" in html
    and "inline-cancel" in html,
)

print("=" * 60)
for n in PASS:
    print("PASS", n)
for n in FAIL:
    print("FAIL", n)
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
sys.exit(0 if not FAIL else 1)
