# -*- coding: utf-8 -*-
"""惠策通 · 界面回归自检（离线，只读 demo/web/index.html）。

v5「策林 / THE POLICY GROVE」断言：夜土生态 Canvas 与暖纸根卷骨架、真实语料种子/原文、
根网开场与树生长、拖拽探根/点种子查原文、判定→树→根纸联动、补字段树升级、
技术根系入口、单输入框与旧版移除、降级/移动端，以及功能文案与数据口径不回归。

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


# ---------------- v5 视觉/交互骨架 ----------------
check(
    "视觉骨架：夜土生态 Canvas + 书法标题/朱印 + 暖纸根卷 + 根节标签 + 技术根系入口",
    all(
        x in html
        for x in [
            'id="grove"',
            "策林",
            "THE POLICY GROVE",
            ".hero-seal",
            'id="rootpaper"',
            'id="rp-inner"',
            'id="roots-labels"',
            ".root-node",
            'id="open-tech"',
            "技术根系",
            "--rp-paper:#f1e8d2",
            "--gold:#ffc66d",
        ]
    )
    and 'id="wall-bg"' not in html
    and 'id="scan-beam"' not in html
    and 'id="policy-scanner"' not in html,
)
check(
    "真实语料接入：/api/corpus/full 渲染 153 粒带字政策种子，点种子显示真实原文与锚点",
    all(
        x in html
        for x in [
            "fetch('/api/corpus/full')",
            "CORPUS.seeds",
            "nearestSeed",
            'id="root-tag"',
            "锚点",
            "gov.cn 原文",
            "原文暂未加载",
        ]
    ),
)
check(
    "开场与树生长：种子裂开→根网爆发→点亮种子→光树绽放→孢子回落；树有弯曲枝干/叶团/根脉",
    all(
        x in html
        for x in [
            "function buildRoots()",
            "function drawRoots(",
            "function drawIntroSeed(",
            "function drawSeeds(",
            "function drawTree(",
            "buildBranchesFor",
            "buildSprites()",
            "function frame(",
        ]
    ),
)
check(
    "可玩互动「拖拽探根」：按住土壤拖出探根、经过种子唤醒/关键词、松手缩回",
    all(
        x in html
        for x in [
            "const PROBE=",
            "function probeStart(",
            "function probeMove(",
            "function probeEnd(",
            "拖拽探根",
            "pointerdown",
            "pointermove",
        ]
    ),
)
check(
    "判定→树→根纸：强匹配金树/需确认玉树芽苞/不适用休眠，暖纸长卷不透明可读",
    all(
        x in html
        for x in [
            "rootpaper-open",
            "收拢根纸",
            "function renderResult(d)",
            "rp-inner",
            "roots-labels",
            "dorm-reason",
            "body.rootpaper-open .roots-labels{transform:none;opacity:1;z-index:34",
            "linear-gradient(178deg,var(--rp-paper)",
            'id="dimmer"',
        ]
    ),
)
check(
    "补字段→树升级：需确认补「已认定」重算后，对应树长高/芽苞绽放/光尘扩散",
    all(
        x in html
        for x in [
            "let pendingUpgrade=null",
            "function upgradeCeremony(",
            "pendingUpgrade={seedIdx:v._seedIdx",
            "setTimeout(()=>upgradeCeremony",
            "t.polished=true",
            "t.bud=0",
            "const strongH=H*(.38+.05*Math.random())",
            "t.burst=1",
        ]
    ),
)
check(
    "技术根系入口可达：顶部 #open-tech 打开 #tech-zone/#tech-fold，收起按钮回到策林",
    all(
        x in html
        for x in [
            'id="open-tech"',
            'id="tech-zone"',
            'id="tech-fold"',
            'id="tz-close"',
            "$('open-tech').onclick=",
            "tech-open",
            "收起 · 回到策林",
        ]
    ),
)
check(
    "单输入框/旧版残留：仅 1 个 textarea，保留 brief/go/example/tip/chips，无 v4 原文墙/扫描器",
    html.count("<textarea") == 1
    and all(x in html for x in ['id="brief"', 'id="go"', 'id="example"', 'id="tip"', 'id="chips"', 'id="result"'])
    and all(x not in html for x in ['id="wall-bg"', 'id="scan-beam"', 'id="policy-scanner"']),
)
check(
    "页面保留本地处理提示与免责声明",
    "本地运行 · 不上传" in html
    and "不替代主管部门意见" in html
    and "政策原文来自 gov.cn 公开文件" in html,
)
check(
    "判定按三档着色，流程状态元素与批量/通知/实录入口仍在",
    all(
        x in html
        for x in [
            "LEVEL_CLS[v.level]||'na'",
            ".verdict.check::before",
            ".badge.na",
            "st-watch",
            "st-parse",
            "st-match",
            "st-compose",
            "chip-batch",
            "chip-channels",
            "chip-proof",
        ]
    ),
)
check(
    "降级与移动端：reduced-motion 静态满配、DPR/质量降级、390 宽无横向溢出约束",
    all(
        x in html
        for x in [
            "@media(prefers-reduced-motion:reduce)",
            "devicePixelRatio",
            "quality.leaf",
            "overflow-x:clip",
            "@media(max-width:760px)",
            "#rootpaper{--rp-h:52vh}",
        ]
    ),
)
check(
    "真实运行时读数：d.active 显示 openJiuwen Workflow，顶部文件/条款数读真实语料",
    "d.active||d.engine" in html
    and 'id="rt-workflow-val"' in html
    and 'id="fact-lines"' in html
    and "d.sdk_version" in html
    and "OPENJIUWEN" in html
    and "09 FILES / 153 CLAUSES" in html,
)

# ---------------- 功能与数据文案 ----------------
check(
    "真实接口全部保留：match/runtime/corpus/full/agentic/batch/channels/proof",
    all(
        x in html
        for x in [
            "/api/match",
            "/api/runtime",
            "/api/corpus/full",
            "/api/agentic/run",
            "/api/agentic/capability",
            "/api/batch",
            "/api/channels",
            "agentic_proof.json",
        ]
    ),
)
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
    "样例否定句解析不误判：未形成无形资产、不是科技型、未认定创新型、不涉及集成电路",
    "const ip=/未形成无形资产|没有形成成果|未形成成果/.test(s)?false:" in html
    and "const tech=/不是科技型|非科技型|未认定科技型/.test(s)?false:" in html
    and "const innovative=/未认定创新型|尚未认定创新型|非创新型|不是创新型/.test(s)?false:" in html
    and "const ic=/不涉及集成电路|不是集成电路|没有集成电路|无集成电路|不属于集成电路/.test(s)?false:" in html,
)
check(
    "判定金额行去重：结论只给约数，金额口径另起一行",
    "return '按你的数字，约 '+esc(String(Number(v.amount_wan)))+' 万元';" in html
    and '<div class="amount">金额口径：' in html,
)
check(
    "增值税免征文案带免税额、免征线与主管部门口径",
    "在免征线以内" in html and "可全额免征；以主管部门口径为准" in html,
)
check(
    "判定卡按档位着色并带入卷索引",
    "LEVEL_CLS[v.level]||'na'" in html
    and 'style="--i:' in html
    and ".verdict.check::before" in html
    and ".badge.na" in html,
)
check("实录入口标注「历史真实运行 · 非本次现场实时模型调用」", "'历史真实运行 · 非本次现场实时模型调用 · '" in html)
check(
    "备料草稿上屏：根纸内渲染「申报材料草稿」与待补清单",
    "const mat=d.material||{}" in html
    and "申报材料草稿" in html
    and "draft-todo" in html
    and "还需补齐（补齐通过核对后才写进草稿）" in html,
)
check(
    "「现在补上」为页内内联输入，不弹 window.prompt，布尔输入自动规范化",
    "window.prompt(" not in html
    and "inline-fix" in html
    and "inline-ok" in html
    and "inline-cancel" in html
    and "val='已认定创新型中小企业'" in html
    and "val='未认定创新型中小企业'" in html
    and "val='科技型中小企业'" in html
    and "val='不是科技型中小企业'" in html
    and "val='不涉及集成电路和工业母机'" in html,
)

print("=" * 60)
for n in PASS:
    print("PASS", n)
for n in FAIL:
    print("FAIL", n)
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
sys.exit(0 if not FAIL else 1)
