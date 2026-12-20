# -*- coding: utf-8 -*-
"""惠策通 · 界面回归自检（离线，只读 demo/web/index.html）。

每一条都是「改坏就会红」的断言：去 AI 化工具页骨架、单输入框与一行画像摘要、
结果先于技术折叠区、画像单位、批量说明、渠道中文名、用时格式、原文条数单位、
否定句解析、判定卡金额行去重、实录口径标注、材料草稿上屏、内联补字段。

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


# ---------------- 去 AI 化 / 工具化骨架 ----------------
check(
    "首屏是工具页：一句话标题 + 单个输入框 + 结果紧随，不再有口号/徽章",
    "输入企业情况，查清能申报哪些政策" in html
    and html.count("<textarea") == 1
    and 'id="brief"' in html
    and "2026 复赛 DEMO" not in html
    and "4 个智能体分工" not in html
    and "国务院政策文件库 · 逐条核对" not in html
    and "hero-float" not in html,
)
check(
    "去掉 AI 宣传页装饰：无 WebGL 水波、无玻璃模糊、无渐变标题、无滚动进度条/光晕",
    all(
        x not in html
        for x in [
            "@font-face",
            "zero3d-canvas",
            "backdrop-filter",
            "linear-gradient",
            "scroll-progress",
            "hero-orb",
            "topnav",
        ]
    )
    and 'class="site-header"' in html,
)
check(
    "输入区不再堆 9 个画像 chips 与三个入口：只剩一行“已识别”摘要",
    '<div class="chips" id="chips">' not in html
    and '<div class="recognized" id="chips"></div>' in html
    and "recognized-label" in html
    and "rec-sep" in html
)
check(
    "主流程先给结果：结果区在技术细节折叠区之前，流程卡片收进折叠区",
    html.find('id="results"') < html.find('id="tech-fold"')
    and all(x in html for x in ['id="process"', 'class="process-steps"', 'id="st-watch"', 'id="st-parse"', 'id="st-match"', 'id="st-compose"'])
    and 'class="pipeline"' not in html,
)
check(
    "技术入口不占首屏：批量/通知/历史模型协作记录都放在折叠区（静态按钮）",
    all(x in html for x in ['id="tech-fold"', 'id="chip-batch"', 'id="chip-channels"', 'id="chip-proof"'])
    and html.find('id="chip-batch"') > html.find('id="tech-fold"'),
)
check(
    "页面明确本地处理与免责声明",
    "数据仅在本机处理，不上传" in html
    and "政策原文来自 gov.cn 公开文件" in html
    and "不替代主管部门意见" in html
    and "footer{position:relative;z-index:3;" in html,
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
check(
    "判定卡按档位着色并标注入场索引",
    "LEVEL_CLS[v.level]||'na'" in html
    and ".verdict.check:before" in html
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
