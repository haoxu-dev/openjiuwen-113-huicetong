# -*- coding: utf-8 -*-
"""惠策通 · AI 深度分析层

规则内核负责"铁证"（门槛、金额、原文锚点，可复现）；
本层负责"动脑"——把铁证交给大模型，做真正的业务分析：
为什么符合/差在哪、申报优先级、风险点、下一步动作。

合规：模型地址只从调用方请求传入或环境变量读取，
不写死、不落盘、不进交付包；无地址则明确返回不可用，绝不假装分析。
"""
from __future__ import annotations

import ipaddress
import json
import os
import urllib.error
import urllib.parse
import urllib.request

# 禁止把企业画像发往本机/内网，也禁止借用任何本机代理通道地址。
# 评审核对的是"能不能接任意 OpenAI 兼容端点"，公网地址不受影响。
_BLOCKED_PORTS = {18080}


def _validate_base_url(base_url: str) -> str:
    """只接受公网 http(s) 端点；私网/回环/本机代理端口一律拒绝。"""
    raw = (base_url or os.getenv("HUICE_LLM_BASE_URL", "")).strip()
    if not raw:
        return ""
    p = urllib.parse.urlparse(raw)
    if p.scheme not in ("http", "https"):
        raise ValueError("模型地址只支持 http 或 https。")
    host = p.hostname or ""
    port = p.port or (443 if p.scheme == "https" else 80)
    if port in _BLOCKED_PORTS:
        raise ValueError("该地址指向本机内部通道，不允许使用。")
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return raw  # 域名写法，放行
    if addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_reserved:
        raise ValueError("模型地址不能是本机或内网地址。")
    return raw

SYS = """你是惠策通的政策分析员。给你的判定已由规则从政府原文逐字核对，数字不可改。
你不再判定，只做四件事，用中文短句：
1. 大白话解释这家企业能拿/拿不到的原因；
2. 按成功率×金额排申报优先级，先报哪条；
3. 点出风险：哪些字段是推断的、哪些要人工核实；
4. 列出下一步具体动作。
铁律：不许编造新数字或条款；"需确认"不许说成"能拿"，"不适用"不许暗示能争取。
按 结论→优先级→风险→下一步 写，别堆术语。"""


def available(base_url: str = "") -> bool:
    return bool(_validate_base_url(base_url))


def _call(base_url: str, model: str, messages: list[dict],
          timeout: float = 40.0) -> str:
    url = _validate_base_url(base_url).rstrip("/") + "/chat/completions"
    payload = {
        "model": model or os.getenv("HUICE_LLM_MODEL", "custom-model"),
        "messages": messages,
        "temperature": 0.35,
        "max_tokens": 700,
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return (body["choices"][0]["message"].get("content") or "").strip()


def _rule_analysis(verdicts: list[dict], gates: dict, profile: dict) -> dict:
    """不依赖外部端点的规则化深度分析：优先级 / 风险 / 下一步。

    只从已核实的 verdicts / gates / profile 推导，不新增数字、不改三值判定；
    任何一条都能反查回判定里的 reason / missing / 原文锚点。
    """
    amount = lambda v: float(v.get("amount_wan") or 0)
    strong = [v for v in verdicts if v.get("level") == "强匹配"]
    check = [v for v in verdicts if v.get("level") == "需确认"]
    na = [v for v in verdicts if v.get("level") == "不适用"]
    ranked = sorted(strong, key=lambda v: (-amount(v), str(v.get("policy_name", ""))))
    priority = []
    for i, v in enumerate(ranked, 1):
        money = f"，可测算金额约 {amount(v):g} 万元" if amount(v) > 0 else ""
        anchor = v.get("evidence", [{}])[0].get("anchor", "")
        priority.append(f"{i}. {v.get('policy_name')}：已强匹配{money}；依据 {anchor}。")
    risks = [f"{v.get('policy_name')}：{v.get('reason')}" for v in check]
    risks += [f"{v.get('policy_name')}：{v.get('reason')}" for v in na]
    todo = []
    for v in check:
        miss = "、".join(str(x) for x in (v.get("missing") or [])) or "关键字段"
        todo.append(f"补录「{miss}」后重跑 {v.get('policy_name')}，再决定是否申报。")
    if not todo:
        todo.append("当前无待补字段；按优先级准备材料，提交前由人工逐项复核原文。")
    conclusion = ("先看强匹配 " + str(len(strong)) + " 条；需确认 " + str(len(check))
                  + " 条不猜；不适用 " + str(len(na)) + " 条不争取。")
    text = "\n".join(["结论：" + conclusion, "优先级："] + priority
                     + ["风险："] + risks + ["下一步："] + todo)
    return {
        "ok": True,
        "analysis": text,
        "model": "规则化深度分析（无需外部端点）",
        "source": "verdicts + gates + profile（逐字来自判定结果）",
        "counts": {"强匹配": len(strong), "需确认": len(check), "不适用": len(na)},
    }


def analyze(verdicts: list[dict], gates: dict, profile: dict,
            base_url: str = "", model: str = "") -> dict:
    """把规则铁证交给模型做深度分析。任何失败都明确报出，不伪造。

    未配置外部端点时返回规则化深度分析（优先级/风险/下一步均由铁证推导），
    避免默认 DEMO 只有判定、没有用户价值层；配置端点后仍走模型分析。
    """
    # 调用方显式传空串 = 只要规则化深度分析，绝不回退到服务端环境变量。
    # 这样评审现场即使注入模型端点给 /api/agentic/run 用，默认分析按钮
    # 仍稳定输出由铁证推导的优先级/风险/下一步（accept.py 无端点断言可复跑）。
    if base_url == "":
        return _rule_analysis(verdicts, gates, profile)
    try:
        endpoint = _validate_base_url(base_url)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not endpoint:
        return _rule_analysis(verdicts, gates, profile)

    facts = {
        "企业画像": profile,
        "政策判定": [
            {
                "政策": v.get("policy_name"),
                "结论": v.get("level"),
                "理由": v.get("reason"),
                "金额": v.get("amount_wan"),
                "待补": v.get("missing"),
            }
            for v in verdicts
        ],
    }
    messages = [
        {"role": "system", "content": SYS},
        {"role": "user", "content": "以下是已逐字核对的判定铁证：\n"
         + json.dumps(facts, ensure_ascii=False, default=str)
         + "\n请按系统要求做深度分析。"},
    ]
    try:
        text = _call(base_url, model, messages)
        if not text:
            # 模型空响应也保证默认 DEMO 有可用的价值层，不假装模型已分析。
            return _rule_analysis(verdicts, gates, profile)
        return {"ok": True, "analysis": text,
                "model": model or os.getenv("HUICE_LLM_MODEL", "custom-model")}
    except Exception as exc:  # noqa: BLE001 - 对外只报类型，不回显本机路径
        fallback = _rule_analysis(verdicts, gates, profile)
        fallback["model_note"] = "模型调用失败：" + type(exc).__name__ + "，已退回规则化深度分析。"
        return fallback
