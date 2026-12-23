# -*- coding: utf-8 -*-
"""惠策通 · 界面回归自检（离线，只读 demo/web/index.html）。

v22「一致性修订」断言：在 C v9 暗色点阵品牌 + 结果区玻璃卷宗基础上，
首屏只保留主名/副标题/角色与一句话，技术自证（官方徽标/运行时）移入结果区
下方「技术审计」折叠；结果页为三值分组渲染 + 强匹配定义句 + 申报依据与材料草稿。
运行：python selftest_ui.py
"""
from __future__ import annotations

import re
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


# ---------------------------------------------------------------- 首屏 hero（v22）

check(
    "首屏骨架：背景视频 + 点阵 canvas + 顶部导航/来源标 + 输入面板 + 数据条",
    has(
        'id="bg-video"', 'id="fx-canvas"', 'class="hero-top"', 'class="nav"',
        'class="built-with" id="built-with"', 'class="input-panel"', 'class="data-bar data-strip"',
    ),
)
check(
    "v22 主名/副标题/角色：title-space 下方 hero-positioning 三段且 sr-only h1 保留",
    has('class="hero-positioning"', 'class="hero-brand"', 'class="hero-role"',
        '惠策通 · 政策兑现智能体', '小微企业政策核对助手（当前版本）',
        '一句话说清企业情况', '<h1 class="sr-only">惠策通 — 让每条政策 有据可查</h1>'),
)
check(
    "v22 技术徽标移出首屏：hero 区内无 official-badge/runtime-pill，官方工程文案移出首屏（id 保留供 JS/测试）",
    hasnt('官方 openJiuwen Workflow+Runner 编排', '153 条 gov.cn 公开原文',
          '4 角色 · 独立 Session', '<p class="hero-sub">')
    and not re.search(r'<section class="hero".*?</section>', html, re.S).group(0).count('id="official-badge"')
    and not re.search(r'<div class="hero-center">.*?<div class="input-panel">', html, re.S).group(0).count('id="runtime-pill"')
    and html.count('id="official-badge"') == 1 and html.count('id="runtime-pill"') == 1,
)
check(
    "v22 导航与右上角：开始核对/政策原文/看示例/技术说明 + 右上角 #built-with 含 openJiuwen 外链与「本地运行」，无「查看技术说明」",
    has('data-nav="home">开始核对', 'data-action="corpus">政策原文',
        'data-nav="match">看示例', 'data-action="tech">技术说明',
        'class="built-with" id="built-with" role="note"',
        'href="https://www.openjiuwen.com/" target="_blank" rel="noopener noreferrer">openJiuwen</a>',
        '本地运行')
    and '查看技术说明' not in html,
)
check(
    "v22 输入区：textarea 默认文案与 SAMPLE_BRIEF 逐字一致（无前缀）+ 两个样例按钮 + 开始核对",
    has('常州阿尔法精密机械有限公司（演示样例），86 人，资产 3120 万，年销售额 96 万，应纳税所得额 268 万，增值税是小规模纳税人，去年研发费用 142 万且未形成无形资产，已经认定为科技型中小企业。</textarea>',
        "var SAMPLE_BRIEF = '常州阿尔法精密机械有限公司（演示样例），86 人，资产 3120 万，年销售额 96 万，应纳税所得额 268 万，增值税是小规模纳税人，去年研发费用 142 万且未形成无形资产，已经认定为科技型中小企业。';",
        '填入样例 A：常州阿尔法（86人）', '填入样例 C：杭州味远餐饮',
        'id="go" type="button"><span id="go-text">开始核对')
    and html.count('我们是一家') == 0
    and html.count('常州的精密机械厂') == 0
    and not re.search(r'<textarea id="brief"[^>]*>[^<]*我们是一家', html),
)
check(
    "v22 样例 C：FOOD_BRIEF 精确串（去前缀，数值/判定字段不变）且 parseBrief 名称正则可提取公司全名",
    has("var FOOD_BRIEF = '杭州味远餐饮管理有限公司（演示样例），餐饮业，从业人数 420 人，资产总额 4680 万，年销售额 3600 万，应纳税所得额 680 万，增值税一般纳税人，研发费用 0 万，不是科技型中小企业。';")
    and has(r'var nameM = s.match(/([\u4e00-\u9fa5A-Za-z0-9（）()·]{2,32}?(?:有限责任公司|有限公司|厂|研究院))/);')
    and re.search(r"var FOOD_BRIEF = '([^']+)'", html).group(1).startswith('杭州味远餐饮管理有限公司'),
)
check(
    "v22 首屏 scope 常显边界：服务对象/库外拒答/三值口径/不代申报不汇总金额",
    has('给小微企业主 / 财务 / 园区服务人员：只基于 9 份 gov.cn 原文 / 5 条政策；'
        '库外直接拒答；三值为原文条件初步核对，不代表资格认定、审批结果、必然能领或资金到账；'
        '不代申报、不碰资金账户、不汇总金额、不构成法律/税务意见。')
    and '能享哪条政策' not in html,
)
check(
    "v22 数据条标签：条政策条款→条原文映射，其余计数端点不变",
    has('条原文映射') and hasnt('条政策条款')
    and has('id="stat-docs"', 'id="stat-lines"', 'id="stat-verdicts"', 'id="stat-upload"',
          '份 gov.cn 原文', '条判定输出', '条数据上传'),
)
check(
    "v22 高级设置保留：默认离线/可选润色 summary 文案不变、逻辑 id 保留",
    has('id="advanced-settings"', '可选润色（模型辅助，默认关闭，不影响判定）',
        'id="mode-offline"', 'id="mode-model"', 'id="mode-note"'),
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
    "响应式与手机：560 断点、#brief 96px 防裁字、slogan 手机字号、hero-positioning 移动端适配",
    has('@media (max-width:560px)',
        '#brief{font-size:13px;min-height:96px;max-height:112px;height:96px}',
        '.slogan-line{font-size:clamp(15px,4.2vw,17px)',
        '.hero-positioning{margin-top:10px;gap:5px}'),
)

# ---------------------------------------------------------------- 结果页（v22）

check(
    "v22 结果总览：标题「本次核对结论」+ eyebrow 保留 + 真实画像摘要由 renderMatch 拼接三值计数",
    has('<h2 class="result-title">本次核对结论</h2>', 'LIVE VERDICT / 本次核对',
        "el.resultSummary.textContent = (p.name || '示例企业') + (sum ? (' · ' + sum) : '') +",
        "'。本次按原文条件初步核对：' + strong + ' 条强匹配、' + check + ' 条需确认、' + na + ' 条不适用。'")
    and hasnt('本次核对完成 · 五条判定'),
)
check(
    "v22 强匹配定义句：#strong-definition 逐字常显于 result-summary 之后",
    has('id="strong-definition"',
        '“强匹配”指填报信息与原文全部硬性条件初步相符，不代表资格认定、审批结果、必然能领或资金到账。'),
)
check(
    "v22 结果区 scope：仅基于 9 份 gov.cn 原文 / 5 条政策 · 库外直接拒答 · 不代申报 · 不汇总金额",
    has('仅基于 9 份 gov.cn 原文 / 5 条政策 · 库外直接拒答 · 不代申报 · 不汇总金额 · 不构成法律/税务意见',
        'class="scope-line result-scope"')
    and hasnt('仅覆盖 9 份原文 / 5 条政策 · 不代申报 · 不构成法律意见'),
)
check(
    "v22 结果按钮：查看申报依据与材料草稿（仍 #make-dossier）+ 技术记录与说明（data-action=tech）+ 下载核对报告（#download-report）",
    has('id="make-dossier" type="button">查看申报依据与材料草稿',
        'data-action="tech">技术记录与说明',
        'id="download-report" type="button">下载核对报告')
    and hasnt('生成申报卷宗'),
)
check(
    "v22 三值分组：强匹配（N 条）→ 需确认（补齐后重算）→ 不适用（展开看原因），顺序提示常显",
    has('强匹配（', '条）', '需确认（补齐后重算）', '不适用（展开看原因）',
        '顺序仅表示核对状态，不是推荐或优先级。',
        'groups.strong.map', 'groups.check.map', 'groups.na.map',
        "var key = v.level === '强匹配' ? 'strong' : (v.level === '需确认' ? 'check' : 'na');"),
)
check(
    "v22 分组保留原 data-index 与点击详情：verdictRowHtml 使用原 i 下标，点击仍 renderDetail(index)",
    has("data-index=\"' + i + '\"", 'var verdicts = Array.isArray(data.verdicts) ? data.verdicts : [];')
    and 'renderDetail(index)' in html,
)
check(
    "v22 需确认行缺失摘要：missing 非空才显示「需补：」+ fieldLabel()，结果摘要不用「可享/能领」",
    has("(v.level === '需确认' && missing.length)", "'<span class=\"missing-line\">需补：'",
        'missing.map(function(m){ return fieldLabel(m); }).join(\'、\')')
    and '点击任一条查看原文锚点' not in html
    and "'。本次按原文条件初步核对：'" in html,
)
check(
    "v22 不适用组：details 默认折叠、0/0/5 时自动 open、na=0 显示「本次 0 条不适用」",
    has('<details class="verdict-group group-na"', "(strong === 0 && check === 0 ? ' open' : '')",
        '<p class="group-na-empty">本次 0 条不适用</p>'),
)
check(
    "v22 模块标题：逐条判定（按原文条件初步核对），计数仍为接口返回条数",
    has('<span class="module-title">逐条判定（按原文条件初步核对）</span>',
        "vc.textContent = verdicts.length + ' 条判定'"),
)
check(
    "v22 技术审计折叠：audit-details 默认关闭、summary 一键入口、4 个业务组件状态文本、official-badge 移入且文案改",
    has('<details id="audit-details" class="audit-details">',
        '本次如何得出（技术审计）｜openJiuwen Workflow+Runner · 4 个业务组件 · 可展开',
        '4 个业务组件对应：建档 / 巡库（本地目录）/ 匹配 / 备料 = 可运行；'
        '本地模块：本地提醒文本 / 三层记忆；未实现（路线图）：真实政务源抓取 / IM 与账号推送 / 定时任务 / 真实复盘。',
        '本地 openJiuwen 编排证据（开源框架）')
    and not re.search(r'<details id="audit-details"[^>]*open', html),
)
check(
    "v22 审计区结构：official-evidence 及全部子 id 保留在 audit-details 内，JS 仍可达",
    has('id="official-dot"', 'id="official-title"', 'id="trace-toggle"', 'id="official-chain"',
        'id="official-runtime"', 'id="result-runtime"', 'id="workflow-trace"',
        "ev.classList.toggle('is-fallback', !!rt && !ok)")
    and html.index('<details id="audit-details"') < html.index('id="official-evidence"')
    and html.index('id="official-evidence"') < html.index('</details>\n        </div>\n      </div>\n    </section>'),
)
check(
    "v22 编排证据文案去「官方认证」化：三态标题/运行证据行/trace 标题均改本地 openJiuwen 表述，"
    "运行证据行角色数改「N 个业务组件」与审计入口一致，离线回退如实",
    has("ok ? '本地 openJiuwen 编排已运行' : (rt ? '离线回退运行' : '等待本地编排运行证据')",
        "'运行证据：等待判定接口返回'", "'运行证据：离线回退（'", "'运行证据：' + parts.join(' · ')",
        "parts.push((roles || 4) + ' 个业务组件');",
        'openJiuwen Workflow 运行轨迹（技术审计）', '等待判定接口返回 openJiuwen Workflow trace')
    and hasnt('官方智能体已运行', '等待官方智能体运行证据', '官方运行证据：', '官方 Workflow trace',
              '官方智能体运行证据', '官方认证', '官方背书', "' 个角色'"),
)
check(
    "v22 引导助手卡：标题「补信息 / 追问」、默认收起、#guide-toggle 逻辑保留",
    has('<span class="guide-card-title">补信息 / 追问</span>', 'id="guide-toggle"',
        "guideBtn.textContent = guideExpanded ? '收起助手' : '展开助手';")
    and hasnt('助手工作台</span>'),
)
check(
    "v22 申报依据与材料草稿：dossier 标题/aria-label 改、仍只渲染 material.sections/todo、无申请链接",
    has('申报依据与材料草稿（非官方申报表）', 'aria-label="申报依据与材料草稿"',
        'material.sections', 'material.todo',
        '不包含任何汇总金额', '已触发材料条目', '待补事项')
    and hasnt('申报卷宗', '立即申报', '去申报', '申领入口', '办理部门'),
)
check(
    "v22 footer 边界：默认离线不调用模型 · 可选润色默认关闭 · 不代申报、不构成法律/税务意见（两处同步）",
    html.count('默认离线不调用模型 · 可选润色默认关闭 · 政策原文来自 gov.cn · 不代申报、不构成法律/税务意见') == 2
    and hasnt('本地运行 · 不上传'),
)
check(
    "v22 措辞冲突检查：无「不估金额」类冲突文字；「不上传」仅保留在模型端点提示（页面内存）一处",
    hasnt('不估金额')
    and html.count('不上传') == 1
    and '不保存、不上传' in html,
)

# ---------------------------------------------------------------- 原有覆盖保留项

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
    "样例文本名称可提取：两条样例的首段即以精确公司名开头（parseBrief 名称正则可提取公司全名，无旧前缀）",
    re.search(r"var SAMPLE_BRIEF = '([^']+)'", html).group(1).startswith('常州阿尔法精密机械有限公司')
    and re.search(r"var FOOD_BRIEF = '([^']+)'", html).group(1).startswith('杭州味远餐饮管理有限公司')
    and hasnt('我们是一家常州', '我们是一家杭州', '常州的精密机械厂'),
)
check(
    "levelText 精确「不适用」：徽标与详情统一返回单值，旧「不适用 / 未触发 / 休眠」文案已删除",
    has("if(level === '不适用') return '不适用';",
        "function levelText(level){")
    and hasnt('不适用 / 未触发 / 休眠'),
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
    "真实运行时：/api/runtime 读取 openjiuwen.Workflow，不写死假数据（徽标已移入审计区但 id 保留）",
    has('id="runtime-pill"', '运行时读取中', 'function runtimeText', 'function loadRuntime',
        'el.runtimePill.textContent = text'),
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

check(
    "v22 下载核对报告：结果操作区第三按钮（outline-pill 复用）+ 点击绑定 downloadReviewReport + window.__buildReviewReport 测试钩子",
    has('id="download-report"',
        "download-report').addEventListener('click',downloadReviewReport",
        'window.__buildReviewReport = buildReviewReport')
    and re.search(r'<div class="result-actions">.*?</div>', html, re.S).group(0).count('<button') == 3,
)
check(
    "v22 核对报告生成器：buildReviewReport 只读 lastMatch，未完成判定返回空串且 showToast 提示（不报错）",
    has('function buildReviewReport()',
        "if(!lastMatch || !Array.isArray(lastMatch.verdicts)) return '';",
        'function downloadReviewReport()',
        'URL.revokeObjectURL(url')
    and "showToast('请先完成一次核对。')" in html,
)
check(
    "v22 核对报告文件名安全：非法字符与空白转 _、截断≤30字、不写本地路径、带时间戳",
    has('function reportName(', "reportStamp() + '.html'",
        "'惠策通核对报告-'", "s.length > 30", 's.slice(0,30)')
    and "replace(/[\\\\ /:*?\"<>|]/g,'_')" in html and "replace(/\\s+/g,'_')" in html,
)
check(
    "v22 核对报告内容：标题/副标题/生成时间/输入原句/画像已知字段/摘要计数/强匹配定义句 全部来自 lastMatch 与最近输入",
    has('惠策通 · 政策核对报告',
        '本地核对记录（非官方申报表，不构成资格认定、审批结果或法律/税务意见）',
        '生成时间（浏览器本地）',
        '本次按原文条件初步核对：',
        '条强匹配、', '条需确认、', '条不适用',
        '指填报信息与原文全部硬性条件初步相符，不代表资格认定、审批结果、必然能领或资金到账。',
        'reportProfileCell(profile,',
        'el.brief.value'),
)
check(
    "v22 核对报告逐条判定：政策名/等级/判定理由/金额口径（单条原文口径，不汇总，不代表到账）/缺失字段 fieldLabel/证据锚点+行号+原文引句+gov.cn URL",
    has('逐条判定（共 ', '按返回顺序）', '判定理由：', '金额口径：',
        '万元（单条原文口径，不汇总，不代表到账）', '本条未给出金额口径',
        '缺失字段：', 'fieldLabel(m)', '锚点：', '行号：L', 'gov.cn 原文：',
        '接口未返回原文片段。')
    and 'v.amount_wan != null' in html,
)
check(
    "v22 核对报告材料草稿与边界：material.sections（title/basis/citations）+ todo（policy/why/need）或空态句 + 边界原句与页面 scope 一致",
    has('材料草稿', 'sec.title', 'sec.basis', 'c.quote', 'c.anchor', 'c.line_no',
        't.policy', 't.why', 't.need', '本次无可进入材料草稿的强匹配事项',
        '仅基于 9 份 gov.cn 原文 / 5 条政策 · 库外直接拒答 · 不代申报 · 不碰资金账户 · 不汇总金额 · 不构成法律/税务意见'),
)
check(
    "v22 核对报告技术审计摘要：仅安全字段（runtime/trace 步数/SDK 版本可选）+ 固定本地生成声明，不输出路径/密钥/模型端点",
    has("'runtime：'", "'trace：'", "' 步'", 'runtimeInfo && runtimeInfo.sdk_version',
        '本报告在本地浏览器生成，判定数据来自本地 /api/match 响应；报告不是官方文件。')
    and 'api_key' not in html.split('function buildReviewReport')[1].split('function ')[0].lower(),
)
check(
    "v22 核对报告 HTML 自包含：内置 CSS（A4 可打印/白底黑字/表格卡片边界/@media print）+ Ctrl/Cmd+P 提示 + 无 JS + 无外链 script/link 资源",
    has('@media print', '按 Ctrl/Cmd+P 可另存为 PDF', 'break-inside:avoid',
        '<!DOCTYPE html>', "type:'text/html;charset=utf-8'")
    and not re.search(r'<script[^>]+src=', html.split('function buildReviewReport')[1].split('function downloadReviewReport')[0], re.I)
    and not re.search(r'<link[^>]+href=', html.split('function buildReviewReport')[1].split('function downloadReviewReport')[0], re.I)
    and not re.search(r'fetch\(|XMLHttpRequest|import\(', html.split('function buildReviewReport')[1].split('function downloadReviewReport')[0]),
)
print("=" * 60)
for i, name in enumerate(PASS, 1):
    print(f"PASS {i:02d} {name}")
for name in FAIL:
    print(f"FAIL {name}")
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
raise SystemExit(1 if FAIL else 0)