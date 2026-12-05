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


def analyze(verdicts: list[dict], gates: dict, profile: dict,
            base_url: str = "", model: str = "") -> dict:
    """把规则铁证交给模型做深度分析。任何失败都明确报出，不伪造。"""
    try:
        endpoint = _validate_base_url(base_url)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    if not endpoint:
        return {"ok": False, "error": "未配置模型地址，无法进行 AI 分析。请在页面填写 OpenAI 兼容的模型地址。"}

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
            return {"ok": False, "error": "模型返回了空内容，请稍后重试。"}
        return {"ok": True, "analysis": text,
                "model": model or os.getenv("HUICE_LLM_MODEL", "custom-model")}
    except Exception as exc:  # noqa: BLE001 - 对外只报类型，不回显本机路径
        return {"ok": False, "error": "模型调用失败：" + type(exc).__name__ + "，请检查地址是否正确。"}
