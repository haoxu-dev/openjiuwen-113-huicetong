# -*- coding: utf-8 -*-
"""惠策通 · 界面细节回归自检（离线，只读 demo/web/index.html）。

每一条都是「改坏就会红」的断言：字体子集、页脚层级、画像单位、批量说明、渠道中文名、
用时格式、原文条数单位、否定句解析、判定卡金额行去重、实录口径标注、首屏视觉结构、判定卡着色与折叠锚点。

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


check(
    "标题字体已内嵌为 WOFF2 子集（未装 Noto 的机器也能保持标题字重）",
    'data:font/woff2;base64,' in html
    and 'font-family:"Huicetong Serif"' in html
    and '--display:"Huicetong Serif","Noto Serif SC","Songti SC","Source Han Serif SC",serif;' in html,
)
check("页脚位于固定水波画布之上（position:relative;z-index:3）", 'footer{position:relative;z-index:3;' in html)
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
    "((d.watch&&d.watch.total_lines)||153)+' 条'" in html and '<b id="fact-lines">153 条</b>' in html,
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
check(
    "首屏视觉升级：3D 画布、玻璃顶栏、光晕、政策浮签与滚动进度条",
    all(
        x in html
        for x in [
            "cv.id='zero3d-canvas'",
            'class="topbar"',
            'class="topnav"',
            'hero-orb orb-a',
            'class="hero-float"',
            'id="scroll-progress"',
            "backdrop-filter:blur(18px)",
            "font-size:clamp(38px,4.1vw,60px)",
        ]
    ),
)
check(
    "判定卡按档位着色并带入场动画索引",
    "class=\"verdict '+(LEVEL_CLS[v.level]||'na')+'\" style=\"--i:'+i+'\"" in html
    and ".verdict.check:before" in html
    and "animation-delay:calc(var(--i,0)*55ms)" in html,
)
check(
    "折叠区锚点导航与滚动进度脚本已接入",
    'data-open-fold="extras"' in html
    and 'data-open-fold="trace"' in html
    and "querySelectorAll('[data-open-fold]')" in html
    and "bar.style.transform='scaleX('" in html,
)

print("=" * 60)
for n in PASS:
    print("PASS", n)
for n in FAIL:
    print("FAIL", n)
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
sys.exit(0 if not FAIL else 1)
