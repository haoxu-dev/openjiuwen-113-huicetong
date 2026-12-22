# -*- coding: utf-8 -*-
"""惠策通 · 界面回归自检（离线，只读 demo/web/index.html）。

C v9 断言：AI Runtime 原版视频/硬矩阵 LED 点阵品牌「惠策通」（C 效果固化为默认品牌，
无 URL 分支/lab 导航/逐点闪烁/暖沙外环/实心 DOM 文字层/动态数字层）+ 正文 slogan + 一条式数据条；
结果区与首屏同世界观的玻璃卷宗；真实语料/接口/锚点/卷宗/技术记录；强制动效与移动端。
运行：python selftest_ui.py
"""
from __future__ import annotations

from pathlib import Path

HTML = Path(__file__).resolve().parent / "web" / "index.html"
html = HTML.read_text(encoding="utf-8")

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool) -> None:
    (PASS if cond else FAIL).append(name)


def has(*items: str) -> bool:
    return all(x in html for x in items)


def hasnt(*items: str) -> bool:
    return all(x not in html for x in items)


check(
    "首屏骨架：背景视频 + 点阵 canvas + 顶部导航/本地运行 + 信任胶囊 + 输入面板 + 数据条",
    has(
        'id="bg-video"', 'id="fx-canvas"', 'class="hero-top"', 'class="nav"',
        'class="local-pill"', 'class="trust-pill"', 'id="runtime-pill"',
        'class="input-panel"', 'class="data-bar data-strip"',
    ),
)
check(
    "删层检查：无实心 .title-fallback、无 slogan 点阵残留，仅 sr-only 标题 + 点阵品牌",
    hasnt('.title-fallback', 'class="title-fallback"', 'slogan-space', 'dotSlogan',
          'makeDotSlogan', 'sloganSpace')
    and has('<h1 class="sr-only">惠策通 — 让每条政策 有据可查</h1>'),
)
check(
    "slogan 正文层：让每条政策 · 有据可查（桌面 20–24px / 手机 15–17px，暖米白 + 阴影）",
    has(
        'class="slogan-line"', '<span>让每条政策</span>', '<span>有据可查</span>',
        'class="slogan-dot"', 'font-size:clamp(20px,1.55vw,24px)',
        'color:rgb(242,226,206)', 'font-weight:600', 'font-size:clamp(15px,4.2vw,17px)',
    ),
)
check(
    "品牌主视觉 C v9：硬矩阵 LED 纯 Canvas 点阵「惠策通」（buildDotLayer 采样 + edge 边缘识别，仅 alpha 分级），"
    "无实心 DOM 文字层、无 URL 参数分支、无 lab 导航",
    has(
        'function buildDotLayer', "buildDotLayer(['惠策通']", 'edge',
        'id="brand-canvas"', 'class="brand-dots"', 'function drawDotLayer', 'function makeDotTitle',
        'rgb(255,248,236)', 'rowMod', '第一遍：全点深色底影', '第二遍：全点白点',
    )
    and hasnt(
        'class="brand-solid"', 'class="brand-rim"', 'class="title-fallback"',
        'brandSheen', 'rimFlow', '-webkit-background-clip:text',
        'initDigits', 'drawDigits', 'URLSearchParams', 'brandLabNav',
        'flicker', 'baseAlpha', 'drawMode',
    ),
)
check(
    "品牌点阵参数 C v9：字号沿用桌面 108-120/手机 60-66；桌面 step 4.6/半径 1.78、手机 step 3.6/半径 1.35；"
    "底影 rgba(22,15,36,.30) 圆心 (px,py+1.2)/半径 d.r+0.08；扫光 0.965+0.035；推开 pushR 80/pushMax 6；slogan 正文在下方",
    has(
        'clamp(W * 0.078, 108, 120)', 'clamp(W * 0.165, 60, 66)',
        'var step = mobile ? 3.6 : 4.6;', 'var radius = mobile ? 1.35 : 1.78;',
        'rgba(22,15,36,.30)', 'pys[i] + 1.2', 'dots[i].r + 0.08',
        '0.965 + 0.035 * Math.sin(now * 0.0028',
        'mobile ? 0.045 : 0.016',
        'opts.pushRadius || 80', 'var pushMax = 6;',
        'font-size:clamp(20px,1.55vw,24px)',
    ),
)
check(
    "背景视频：整页 fixed、autoplay muted loop playsinline、内嵌 base64、无外链视频",
    has('id="bg-video"', 'autoplay muted loop playsinline', 'data:video/mp4;base64,',
        'position:fixed;')
    and hasnt('youtube', 'googlevideo'),
)
check(
    "强制动效：JS reduceMotion=false + CSS media 中和 min-width:999999px",
    has('var reduceMotion = false;', 'prefers-reduced-motion:reduce) and (min-width:999999px)'),
)
check(
    "一条式数据条：.data-bar 玻璃细条 + ds-item/ds-sep，四个真实计数端点保留",
    has(
        '.data-bar{', '.ds-item{', '.ds-sep{', 'id="stat-docs"', 'id="stat-lines"',
        'id="stat-verdicts"', 'id="stat-upload"', '份 gov.cn 原文', '条政策条款',
        '条判定输出', '条数据上传',
    ),
)
check(
    "数据条脚本：真实目标值 / 滚动计数 / 进入视口触发",
    has('function refreshStats', 'function animateStats', 'function renderStats',
        'IntersectionObserver', 'statTargets'),
)
check(
    "输入面板：唯一 textarea #brief 预填示例 + 开始核对 #go + 两个预设 + 解析摘要",
    has('id="brief"', 'id="go"', 'id="preset-sample"', 'id="preset-food"',
        'id="parse-summary"', '我们是一家常州的精密机械厂'),
)
check(
    "响应式与手机：560 断点、#brief 96px 防裁字、slogan 手机字号",
    has('@media (max-width:560px)',
        '#brief{font-size:13px;min-height:96px;max-height:112px;height:96px}',
        '.slogan-line{font-size:clamp(15px,4.2vw,17px)'),
)
check(
    "结果区与详情抽屉统一 v8 token：result-shell/drawer 同 rgba(10,10,12,.62)+26px+blur20 saturate1.08；drawer 760px；手机 92dvh 底部卷宗",
    has(
        '.result-shell{', 'width:min(1160px,100%)', 'border-radius:26px',
        'background:rgba(10,10,12,.62)', 'backdrop-filter:blur(20px) saturate(1.08)',
        'width:min(760px,56vw)', 'background:rgba(10,10,12,.62)',
        'body.drawer-open .result-shell', 'height:92dvh', 'border-radius:26px 26px 0 0',
        '.evidence{', 'border-radius:18px', '.detail-title{', 'font-size:clamp(24px,2vw,28px)',
    ),
)
check(
    "结果区同世界观：透明底 + 紫粉/沙色径向暖光 + 全页延续视频背景",
    has('radial-gradient', 'rgba(211,138,168', 'rgba(216,181,150', '.results{'),
)
check(
    "计数胶囊：04/01/00 三个玻璃小胶囊，保留 #count-* 与三值标签",
    has('id="count-strong"', 'id="count-check"', 'id="count-na"', '强匹配', '需确认',
        '不适用', '.count-item{'),
)
check(
    "判定卡片：.verdict-row 圆角卡片 + 边框 + 证据锚点/金额口径/徽标语义",
    has('.verdict-row{', 'border-radius:17px', 'background:rgba(0,0,0,.28)',
        '.verdict-dot', 'amount-line', 'anchor-hint', '原文锚点'),
)
check(
    "按钮统一：白胶囊主按钮 + 玻璃描边次按钮 + 结果标题/摘要/运行时",
    has('id="make-dossier"', 'class="white-pill"', 'class="outline-pill"',
        'class="result-title"', 'id="result-summary"', 'id="result-runtime"'),
)
check(
    "详情抽屉：判定理由 / 金额口径 / 缺失字段 / 原文证据锚点 / 行号 / citation / gov.cn 链接",
    has('id="detail-drawer"', 'id="detail-body"', 'evidence', 'anchor', 'line_no',
        'citation', 'gov.cn 原文'),
)
check(
    "第 5 条补字段：内联 #innovative-fix-input + #innovative-fix-submit 并重算",
    has('id="innovative-fix-input"', 'id="innovative-fix-submit"', '现在补上',
        '已认定为创新型中小企业', '未认定创新型中小企业'),
)
check(
    "原文抽屉：GET /api/corpus/full，9 份 / 153 条，行号/锚点/原文渲染",
    has('id="corpus-drawer"', "apiFetch('/api/corpus/full')", '9 份', '153 条',
        'id="corpus-count"'),
)
check(
    "技术记录抽屉：agentic trace + 历史实录 + 批量 + 3 通知渠道",
    has('id="tech-drawer"', 'id="run-agentic"', 'id="run-proof"', 'id="run-batch"',
        'id="run-channels"'),
)
check(
    "历史实录标注：历史真实运行 · 非本次现场实时模型调用",
    has('历史真实运行 · 非本次现场实时模型调用'),
)
check(
    "申报卷宗：仅列 material.sections 与 todo、不汇总金额、保留引用与 gov.cn 链接",
    has('id="dossier-overlay"', 'material.sections', 'material.todo',
        '不包含任何汇总金额', '申报卷宗'),
)
check(
    "真实本地接口：match / runtime / corpus/full / agentic / batch / channels / proof",
    has(
        "apiFetch('/api/match'", "apiFetch('/api/runtime'", "apiFetch('/api/corpus/full'",
        "apiFetch('/api/agentic/run?mode=rule'", "apiFetch('/api/batch'",
        "apiFetch('/api/channels'", "apiFetch('/static/agentic_proof.json'",
    ),
)
check(
    "解析口径：is_ic_or_machine_tool 仅 集成电路|工业母机 才 true；否定词不误判",
    has('if(/集成电路|工业母机/.test(s)) ic = true;',
        'if(/未形成无形资产|没有形成成果|未形成成果/.test(s)) ip = false;',
        'is_ic_or_machine_tool: ic', '科技型中小企业'),
)
check(
    "税费与字段：小规模/一般纳税人/研发加计扣除/金额口径文案保留",
    has('小规模', '一般纳税人', '100%', '120%', '加计扣除', '万元'),
)
check(
    "零外链与合规措辞：无 Google Fonts/FontAwesome/外站脚本；无 实时生成/实时分析",
    hasnt('fonts.googleapis.com', 'fontawesome', 'cdn.jsdelivr.net', 'unpkg.com',
          '实时分析', '实时生成', 'AI 实时'),
)
check(
    "真实运行时：/api/runtime 读取 openjiuwen.Workflow，不写死假数据",
    has('id="runtime-pill"', '运行时读取中', 'function runtimeText', 'function loadRuntime'),
)
check(
    "定位与边界文案：首屏 .scope-line 说明给谁用/能看啥/不代申报 + 结果区同口径小字，不改变既有标题/计数/卡片 ID",
    has('class="scope-line"', '给小微企业主 / 财务 / 园区服务', '仅覆盖 9 份 gov.cn 原文 · 5 条政策',
        '不代申报，不构成法律意见', '仅覆盖 9 份原文 / 5 条政策 · 不代申报 · 不构成法律意见',
        'id="result-summary"', 'id="count-strong"'),
)
check(
    "无障碍与提示：sr-only 标题、aria-label、toast 以及非空提示",
    has('class="sr-only"', 'aria-label', 'id="toast"', "showToast('"),
)
check(
    "模型驱动入口 + 能力角标 + 模型增强（可选）输入区：run-agentic-model + capability-pill + capability 检测 + mode=model + llm-base-url/llm-model/llm-api-key + llm-apply + 说明",
    has('id="run-agentic-model"', 'id="capability-pill"', "apiFetch('/api/agentic/capability')",
        '?mode=model', '模型端点未配置 · 可用规则重跑', '用模型自主决策重跑',
        'id="llm-augment"', 'id="llm-base-url"', 'id="llm-model"', 'id="llm-api-key"',
        'id="llm-apply"', '模型增强（可选）', 'http://127.0.0.1:11434/v1', '可选，不保存',
        '默认离线核验模式', 'PLAN → 工具 → REVIEW'),
)
check(
    "历史实录入口：show-proof / run-proof + 查看模型协作实录（与 accept.py 口径一致）",
    has('id="show-proof"', 'id="run-proof"', '查看模型协作实录', "apiFetch('/static/agentic_proof.json')"),
)

print("=" * 60)
for i, name in enumerate(PASS, 1):
    print(f"PASS {i:02d} {name}")
for name in FAIL:
    print(f"FAIL {name}")
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
raise SystemExit(1 if FAIL else 0)