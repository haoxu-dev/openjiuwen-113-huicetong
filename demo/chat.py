# -*- coding: utf-8 -*-
"""惠策通 · 对话式政策顾问

把一句自然语言提问翻译成对确定性内核的调用：先判断问法，再复用
Corpus / Matcher / Orchestrator 的真实判定，最后只说原文里查得到的内容。
不接外部模型、不编数字，问答全程可离线复现。
"""
from __future__ import annotations

import re
import time
from typing import Any

from agents import Orchestrator
from core import CHECK, NA, STRONG, Corpus, Profile

# 用户口语里的叫法 → 内核里的政策键
POLICY_ALIASES = [
    (("小微", "小型微利", "企业所得税", "所得税"), "small_profit_income_tax"),
    (("增值税", "小规模", "月销售额", "季销售额"), "vat_small_scale"),
    (("研发", "加计扣除", "加计"), "rd_super_deduction"),
    (("六税两费", "六税", "两费"), "six_taxes_two_fees"),
    (("专精特新", "创新型中小企业", "专精"), "specialized_sme"),
]

POLICY_GATES = {
    "small_profit_income_tax": ("cap_income", "cap_people", "cap_assets",
                                "deduct_ratio", "tax_rate"),
    "vat_small_scale": ("cap_month_sales", "cap_quarter_sales", "tax_deadline"),
    "rd_super_deduction": ("rd_general_pct", "rd_general_amort",
                           "rd_special_pct", "rd_special_amort"),
    # 六税两费沿用小型微利企业三条件门槛
    "six_taxes_two_fees": ("cap_income", "cap_people", "cap_assets"),
    # 专精特新没有数值门槛，走 verdict 的原文证据（在 _gate_answer 里兜底）
    "specialized_sme": (),
}

_CORPUS = Corpus()


def _resolve_policy(text: str) -> str:
    for aliases, key in POLICY_ALIASES:
        if any(a in text for a in aliases):
            return key
    return ""


def _wan(raw: str, unit: str) -> float:
    n = float(str(raw).replace(",", ""))
    return round(n * (10000 if unit == "亿" else 1), 2)


def _amount(text: str, prefix: str) -> float | None:
    m = re.search(prefix + r"\s*(?:是|为|约|有|达到)?\s*([\d,]+(?:\.\d+)?)\s*(万|亿)", text)
    return _wan(m.group(1), m.group(2)) if m else None


def parse_profile(text: str, base: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """从一句话里抠出明确的经营数据，只覆盖说到的字段，不猜没说的。"""
    p = dict(base)
    told: list[str] = []

    def put(key: str, value: Any, label: str) -> None:
        if value is not None:
            p[key] = value
            told.append(label)

    m = re.search(r"(\d+)\s*(?:名|位)?人", text) or re.search(
        r"(?:从业人数|员工|职工)\s*(?:是|为|约|有)?\s*(\d+)", text)
    put("employees", int(m.group(1)) if m else None, "人数")

    for key, prefix, label in (
        ("assets_wan", r"(?:资产(?:总额)?)", "资产"),
        ("annual_sales_wan", r"(?:(?:年)?(?:销售(?:收入|额)?|营业收入|营收))", "年销售"),
        ("taxable_income_wan", r"(?:(?:年度)?(?:应纳税所得额|所得(?:额)?|利润))", "所得"),
        ("rd_expense_wan", r"(?:研发(?:费用|投入)?)", "研发"),
    ):
        put(key, _amount(text, prefix), label)

    if re.search(r"研发(?:费用|投入)?\s*(?:是|为|约)?\s*0\s*(?:万|元|亿元)?", text):
        put("rd_expense_wan", 0.0, "研发")

    if re.search(r"非小规模|不是小规模|不属于小规模|一般纳税人", text):
        put("vat_taxpayer", "一般", "纳税人类型")
    elif re.search(r"小规模", text):
        put("vat_taxpayer", "小规模", "纳税人类型")

    if re.search(r"非集成电路|不是集成电路|非工业母机|不是工业母机", text):
        put("is_ic_or_machine_tool", False, "行业资格")
    elif re.search(r"集成电路|工业母机", text):
        put("is_ic_or_machine_tool", True, "行业资格")

    if re.search(r"(?:已(?:取得|拿到|获|拥有|具备)|有)[^，。；]{0,8}创新型中小企业", text):
        put("innovative_sme_certified", True, "创新型中小企业资格")
    elif re.search(r"(?:未(?:取得|拿到|获)|还没有|尚未)[^，。；]{0,8}创新型中小企业", text):
        put("innovative_sme_certified", False, "创新型中小企业资格")

    name = re.search(r"([一-龥A-Za-z0-9]{2,20}(?:有限公司|有限责任公司|集团|厂))", text)
    put("name", name.group(1) if name else None, "企业名称")

    for pattern, industry in (
        (r"软件|信息服务|数据科技|互联网", "软件和信息技术服务业"),
        (r"通用设备|机械厂|精密机械", "通用设备制造业"),
        (r"专用设备|重工|装备制造", "专用设备制造业"),
        (r"餐饮|饭店", "餐饮业"), (r"住宿|酒店", "住宿业"),
        (r"批发", "批发业"), (r"零售", "零售业"),
    ):
        if re.search(pattern, text):
            put("industry", industry, "行业")
            break
    return p, told


def _profile_line(p: dict[str, Any]) -> str:
    parts: list[str] = []
    if p.get("name"):
        parts.append(str(p["name"]))
    if p.get("industry"):
        parts.append(str(p["industry"]))
    if p.get("employees") is not None:
        parts.append(f"{p['employees']} 人")
    if p.get("assets_wan") is not None:
        parts.append(f"资产 {p['assets_wan']:g} 万")
    if p.get("annual_sales_wan") is not None:
        parts.append(f"年销售 {p['annual_sales_wan']:g} 万")
    if p.get("taxable_income_wan") is not None:
        parts.append(f"所得 {p['taxable_income_wan']:g} 万")
    if p.get("rd_expense_wan") is not None:
        parts.append(f"研发 {p['rd_expense_wan']:g} 万")
    parts.append(f"{p.get('vat_taxpayer') or '未说明'}纳税人")
    return " / ".join(parts)


def _cite(c: dict[str, Any]) -> dict[str, Any]:
    # 内核 Clause.line_no / anchor 是 0-based；对外展示统一 +1，
    # 与页面 openCorpusCite()、/api/corpus/line 的 1-based 行号一致。
    raw_line = c.get("line_no", "")
    line = raw_line + 1 if isinstance(raw_line, int) else raw_line
    doc = c.get("doc_id", "")
    anchor = c.get("anchor", "")
    if doc and isinstance(raw_line, int):
        anchor = f"{doc}#L{line}"
    return {
        "anchor": anchor,
        "text": (c.get("text") or c.get("clause") or "").strip(),
        "url": c.get("url", ""),
        "doc_id": doc,
        "line_no": line,
        "title": c.get("page_title", ""),
    }


def _run_match(p: dict[str, Any]) -> dict[str, Any]:
    orch = Orchestrator(Corpus())
    return orch.run(Profile.from_dict(p))


def _match_answer(p: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    verdicts = result.get("verdicts", [])
    counts = {lv: sum(1 for v in verdicts if v["level"] == lv)
              for lv in (STRONG, CHECK, NA)}
    lines = [
        f"按你现在的情况（{_profile_line(p)}），我核了 {len(verdicts)} 项政策："
        f"{counts[STRONG]} 项强匹配、{counts[CHECK]} 项需确认、{counts[NA]} 项不适用。"
    ]
    cards = []
    citations = []
    for v in verdicts:
        if v["level"] == NA:
            continue
        cards.append({
            "policy": v["policy_name"], "level": v["level"],
            "reason": v["reason"], "missing": v.get("missing", []),
            "amount": v.get("amount_wan"), "amount_label": v.get("amount_label", ""),
        })
        lines.append(f"【{v['level']}】{v['policy_name']}：{v['reason']}")
        for c in v.get("evidence", [])[:2]:
            item = _cite(c)
            if item["anchor"] and item["anchor"] not in [x["anchor"] for x in citations]:
                citations.append(item)
    if not cards:
        lines.append("这几项按现有信息都还够不上，可以先补齐下面的经营数据再问。")
    lines.append("每条判定下面都挂了原文位置，点一下就能逐字核对。")
    return {
        "answer": "\n".join(lines), "intent": "match", "cards": cards,
        "citations": citations[:8], "profile": p,
        "suggestions": ["为什么这样判？", "我看政策原文", "要准备哪些材料？"],
    }


def _gate_answer(key: str, text: str, p: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    gates = result.get("gates", {})
    keys = POLICY_GATES.get(key, ())
    name = next(v["policy_name"] for v in result["verdicts"] if v["policy_key"] == key)
    lines = [f"{name}的原文门槛是这样写的："]
    citations: list[dict[str, Any]] = []
    seen: set[str] = set()
    for gk in keys:
        g = gates.get(gk)
        if not g:
            continue
        lines.append(f"· {g['label']}：{g['value']}（原文命中「{g.get('matched_text', '')}」）")
        c = _cite(g)
        # 同一原文行被多个门槛命中时只列一次，且必须有 URL
        if c["anchor"] and c["anchor"] in seen:
            continue
        if c["anchor"]:
            seen.add(c["anchor"])
        if c.get("url"):
            citations.append(c)
    # 没有数值门槛的政策（如专精特新）：用该政策判定自带的原文证据兜底
    if not citations:
        vd = next((v for v in result["verdicts"] if v["policy_key"] == key), None)
        for ev in (vd or {}).get("evidence", []):
            c = _cite(ev)
            if c["anchor"] and c["anchor"] in seen:
                continue
            if c["anchor"]:
                seen.add(c["anchor"])
            if c.get("url"):
                citations.append(c)
    if len(citations) <= 1:
        lines.append("其他条件要看政策原文和主管部门口径，不能替你拍板。")
    lines.append("点下面的原文位置，能看到这一条是从哪份 gov.cn 文件抽出来的。")
    return {
        "answer": "\n".join(lines), "intent": "gate", "cards": [],
        "citations": citations, "profile": p,
        "suggestions": ["按我现在的情况能享受吗？", "我看政策原文"],
    }


def _evidence_answer(key: str, p: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    v = next((x for x in result["verdicts"] if x["policy_key"] == key), None)
    if v is None:
        return _match_answer(p, result)
    lines = [f"{v['policy_name']}为什么判「{v['level']}」：", v["reason"]]
    if v.get("missing"):
        lines.append("还差：" + "；".join(v["missing"]))
    citations = [_cite(c) for c in v.get("evidence", [])[:4]]
    lines.append("下面每一条都是原文逐字引用，点开可核对。"
                 if citations else "这一项没有可引用的原文行，建议直接向主管部门确认。")
    return {
        "answer": "\n".join(lines), "intent": "evidence", "cards": [],
        "citations": citations, "profile": p,
        "suggestions": ["这项的门槛是多少？", "要准备哪些材料？"],
    }


def _material_answer(p: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    material = result.get("material", {})
    sections = material.get("sections", [])
    todo = material.get("todo", [])
    lines = []
    if sections:
        lines.append(f"现在有 {len(sections)} 项强匹配可以直接写进申报材料：")
        for s in sections:
            lines.append(f"· {s['title']}：{s['basis']}")
    else:
        lines.append("目前还没有强匹配项，先别急着写材料。")
    if todo:
        lines.append("还需补确认：")
        for t in todo:
            lines.append(f"· {t['policy']}：{t['why']}（{t['need']}）")
    lines.append("材料草稿只按原文写依据，不替你填未经确认的事实。")
    citations = []
    for s in sections:
        for c in s.get("citations", [])[:2]:
            if c.get("anchor") and c["anchor"] not in [x["anchor"] for x in citations]:
                citations.append(_cite(c))
    return {
        "answer": "\n".join(lines), "intent": "material", "cards": [],
        "citations": citations[:8], "profile": p,
        "suggestions": ["为什么这样判？", "我看政策原文"],
    }


def _intro_answer(p: dict[str, Any]) -> dict[str, Any]:
    docs = []
    for did in _CORPUS.doc_ids():
        docs.append({"anchor": did + "#L1", "text": _CORPUS.doc_title(did),
                     "url": _CORPUS.doc_url(did), "doc_id": did, "line_no": 1,
                     "title": _CORPUS.doc_title(did)})
    return {
        "answer": "我是惠策通的政策顾问。你可以直接说企业情况，也可以问我某一项政策"
                  "能不能享受、门槛是多少、为什么这么判、要准备什么材料。"
                  "我只会按随包附带的 gov.cn 原文和确定性判定内核回答，"
                  "每个数字都能点开逐字核对。\n先说一句试试：我们有 86 人，资产 3120 万，"
                  "年销售 960 万，所得 268 万，研发 142 万，小规模纳税人。",
        "intent": "intro", "cards": [], "citations": docs, "profile": p,
        "suggestions": ["我有 86 人，资产 3120 万，能享受什么政策？",
                        "小型微利企业的门槛是多少？", "要准备哪些材料？"],
    }


def answer(message: str, base_profile: dict[str, Any] | None,
           history: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """一次问答。history 只用于扩展问法，不把模型记忆当成事实来源。"""
    t0 = time.perf_counter()
    text = (message or "").strip()
    p, told = parse_profile(text, dict(base_profile or {}))
    key = _resolve_policy(text)

    if not text or re.search(r"^(你好|您好|嗨|hi|hello|你是谁|能做什么|怎么用|帮助)[？?！!。]*$", text, re.I):
        return _intro_answer(p)

    result = _run_match(p)
    context = " ".join(str(h.get("content", "")) for h in (history or [])[-3:])

    if re.search(r"材料|准备|补什么|还差|缺什么", text) and not re.search(r"为什么|依据|门槛", text):
        out = _material_answer(p, result)
    elif key and re.search(r"为什么|凭什么|依据|证据|哪条|怎么判", text):
        out = _evidence_answer(key, p, result)
    elif key and re.search(r"门槛|条件|标准|上限|是多少|多少钱|多少|要求", text):
        out = _gate_answer(key, text, p, result)
    elif re.search(r"原文|政策文件|出处|哪份文件|哪篇", text) and not key:
        out = _intro_answer(p)
    else:
        out = _match_answer(p, result)

    out["told"] = told
    out["context_used"] = bool(context)
    out["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
    out["runtime"] = "offline.Orchestrator"
    return out
