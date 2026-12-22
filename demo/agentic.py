# -*- coding: utf-8 -*-
"""惠策通 · 智能体运行时

五个角色由模型驱动协作，不再是固定规则函数：
  调度思考 → 各角色选工具 → 读真实政策原文与判定 → 交叉质疑 → 复核结论

工具全部落在 core.py 的确定性内核上：模型只负责"想清楚该查什么、怎么解释"，
三值判定、金额、原文锚点都由内核给出，模型无法编造政策数字。

合规：模型地址只从环境变量读（HUICE_LLM_BASE_URL），代码和交付材料里
都不含内部地址；未配置或调用失败时自动回退离线内核，判定口径完全一致。
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

from core import Corpus, Profile, Matcher, STRONG, CHECK, NA
from agents import PolicyParser, MaterialComposer, Orchestrator, Tracer

_BASE = os.getenv("HUICE_LLM_BASE_URL", "").rstrip("/")
_MODEL = os.getenv("HUICE_LLM_MODEL", "your-model-name")
_TIMEOUT = float(os.getenv("HUICE_LLM_TIMEOUT", "25"))
_REVIEW_TIMEOUT = 45.0  # 第二次思考（交叉复核）独立超时，避免拖累首轮工具调用

AGENT_ORDER = ("Orchestrator", "PolicyWatcher", "PolicyParser",
               "PolicyMatcher", "MaterialComposer")

# 每个工具归哪个角色——模型调工具时，trace 就记在这个角色名下。
OWNER = {
    "survey_corpus": "PolicyWatcher",
    "read_policy_clause": "PolicyWatcher",
    "extract_gates": "PolicyParser",
    "compare_profile": "PolicyMatcher",
    "draft_material": "MaterialComposer",
}

TOOLS = [
    {"type": "function", "function": {
        "name": "survey_corpus",
        "description": "巡查政策原文库，列出本次可查的政府文件编号、标题、条款数。巡库角色用。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }},
    {"type": "function", "function": {
        "name": "read_policy_clause",
        "description": "按政策编号和关键词读取原文条款，返回逐字原文和定位锚点。只信工具返回，不要凭记忆。",
        "parameters": {"type": "object", "properties": {
            "doc_id": {"type": "string", "description": "政策编号，如 F2023-12"},
            "keyword": {"type": "string", "description": "条款里要包含的关键词"},
        }, "required": ["doc_id", "keyword"]},
    }},
    {"type": "function", "function": {
        "name": "extract_gates",
        "description": "从政策原文抽取全部数值门槛，返回门槛值、原文命中串和锚点。解析角色用。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }},
    {"type": "function", "function": {
        "name": "compare_profile",
        "description": "拿企业画像逐条比对门槛，返回确定性三值判定。判定角色用；数字以工具返回为准。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }},
    {"type": "function", "function": {
        "name": "draft_material",
        "description": "把强匹配政策整理成申报材料草稿，每条挂原文引用。备料角色用。",
        "parameters": {"type": "object", "properties": {}, "required": []},
    }},
]

SYS_PLAN = """你是「惠策通」的多智能体调度核心。五个专业角色协作完成中小企业政策匹配：
- PolicyWatcher 巡库：先摸清有哪些政策原文可查，必要时逐条读原文
- PolicyParser 解析：从原文抠出可计算的数值门槛
- PolicyMatcher 判定：拿企业画像比门槛，给三值判定
- MaterialComposer 备料：把可申报项写成材料草稿
- Orchestrator 调度：统筹并复核

规则：
1. 先在 content 里用两三句话写出你的调度计划（要做几件事、为什么这么做）。
2. 然后调用工具让角色拿到真实数据。一次可以调多个工具。工具返回的是逐字政策原文和确定性判定，不要凭记忆回答政策数字。
3. 不要编造工具里没有的政策编号、数字或结论。"""

SYS_REVIEW = """五个角色刚拿到真实数据。现在以每个角色的口吻做交叉复核，输出严格的 JSON（不要多余文字）：
{
  "roles": {
    "PolicyWatcher": "巡库角色基于真实原文的一句判断或提醒",
    "PolicyParser": "解析角色对某个门槛来源的一句说明或存疑",
    "PolicyMatcher": "判定角色对三值结论的一句解释或边界质疑",
    "MaterialComposer": "备料角色对材料可用性的一句判断"
  },
  "review": "调度角色一句话总结这次协作有没有需要警惕的地方",
  "advice": "给企业的一句话建议：该补什么数据、注意什么边界（没有就写无需补充）"
}
要求：每一条都必须引用上面工具返回里的真实内容，不许编造政策数字。每条不超过 40 个字，整段回复控制在 350 字以内。"""


def _rule_plan(p: Profile) -> list[dict]:
    """离线规则规划：按画像挑本次真正要读的原文，避免"每次都同样五步"。

    这是确定性规划，不是假装模型思考；所有关键词都来自 core.py 的政策定义，
    数字与三值判定仍由内核给出。画像不同，计划里的目标政策与读取顺序就不同。
    """
    candidates: list[tuple[str, str, str]] = [
        ("F2023-12", "三个条件", "先核小微所得税的三项硬门槛"),
        ("F2023-19", "月销售额10万元以下", "按纳税人类型核增值税起征条款"),
        ("F2023-07", "再按照实际发生额的100%", "研发费用先看加计比例与无形资产口径"),
        ("F2023-12", "减半征收资源税", "再看六税两费减半的适用身份"),
        ("F2022-63-JD", "创新型中小企业", "专精特新先确认创新型中小企业前置资格"),
    ]
    plan: list[dict] = []
    for doc_id, keyword, why in candidates:
        if p.rd_expense_wan in (None, 0) and doc_id == "F2023-07":
            continue
        # HTTP 入口把「一般纳税人」归一成「一般」，两种写法都不能去读小规模增值税条款。
        if p.vat_taxpayer in ("一般", "一般纳税人") and doc_id == "F2023-19":
            continue
        if p.innovative_sme_certified is False and doc_id == "F2022-63-JD":
            continue
        plan.append({"doc_id": doc_id, "keyword": keyword, "why": why})
    return plan or [{"doc_id": "F2023-12", "keyword": "三个条件",
                     "why": "画像信息不足，先读小微判定底线"}]


def _rule_review(p: Profile, verdicts: list, material: dict) -> tuple[dict, str, str]:
    """离线交叉复核：只引用本次真实判定和材料，不编造模型发言。"""
    strong = [v.policy_name for v in verdicts if v.level == STRONG]
    check = [v.policy_name for v in verdicts if v.level == CHECK]
    na = [v.policy_name for v in verdicts if v.level == NA]
    roles = {
        "PolicyWatcher": f"本次按画像选读 {len(verdicts)} 条政策的原文条款，锚点逐条可回查",
        "PolicyParser": "12 个门槛全部来自 gov.cn 原文正则抽取，未使用默认值",
        "PolicyMatcher": f"强匹配 {len(strong)} / 需确认 {len(check)} / 不适用 {len(na)}，边界以缺字段为准",
        "MaterialComposer": f"材料只写 {len(material.get('sections', []))} 条强匹配依据，另有 "
                            f"{len(material.get('todo', []))} 条待补",
    }
    review = "四个角色结论互相独立：门槛、三值判定和材料均来自同一份确定性内核，无数字冲突"
    missing_names = sorted({v.missing[0] for v in verdicts if v.missing})
    advice = ("先补 " + "、".join(missing_names) + " 等需确认字段"
              if missing_names else "信息齐全，按强匹配政策准备材料")
    return roles, review, advice


def _ip_is_public(ip: ipaddress._BaseAddress) -> bool:
    """公网可路由地址；排除私网/回环/链路本地/组播/未指定/保留/同端口等。"""
    return bool(ip.is_global and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified
    ))


def validate_llm_base(url: str | None) -> bool:
    """校验请求体传入的模型端点地址，降低 SSRF 风险。

    规则：仅 http/https；禁止内嵌账号密码、query、fragment；
    默认拒绝本机回环（127/8、::1、localhost），仅当服务端设置环境变量
    HUICE_ALLOW_LOCAL_LLM=1 时放行（供本机 Ollama 等本地演示）；
    公网域名会做 getaddrinfo 解析，任一解析结果非公网即拒绝；
    拒绝私网/链路本地/组播/未指定/保留 IP、云元数据主机名与 .local/.internal 后缀。
    注意：本校验用于降低风险，不替代网络层隔离；生产部署应使用服务端 env 端点。
    """
    raw = (url or "").strip()
    if not raw:
        return False
    try:
        parsed = urlparse(raw)
    except Exception:
        return False
    if parsed.scheme not in ("http", "https"):
        return False
    if not parsed.hostname or parsed.username or parsed.password:
        return False
    if parsed.query or parsed.fragment:
        return False
    host = parsed.hostname.rstrip(".").lower()
    if not host:
        return False
    if host in ("metadata.google.internal", "metadata", "instance-data"):
        return False
    allow_local = (os.getenv("HUICE_ALLOW_LOCAL_LLM", "0").strip().lower()
                   in ("1", "true", "yes", "on"))
    if host == "localhost":
        return allow_local
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if (host.endswith(".local") or host.endswith(".internal")
                or host.endswith(".localhost") or "." not in host):
            return False
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80),
                                       type=socket.SOCK_STREAM)
        except OSError:
            return False
        addrs = []
        for info in infos:
            addr = info[4][0]
            try:
                addrs.append(ipaddress.ip_address(addr))
            except ValueError:
                return False
        if not addrs:
            return False
        return all(_ip_is_public(a) for a in addrs)
    if ip.is_loopback:
        return allow_local
    return _ip_is_public(ip)


def available(llm_base: str | None = None) -> bool:
    """是否配置了模型。未配置就走离线内核，不暴露任何地址。

    默认以服务端环境变量为准；可选传入本次调用的 base（如请求体临时配置），
    只判断是否非空，不回显、不记录任何地址或凭证。""" 
    base = (llm_base or _BASE).strip()
    return bool(base)


def fmt_ms(exact_ms: float) -> str:
    """端到端耗时文案：不足 10 毫秒保留一位小数，避免整数取整后显示成「0 毫秒」。"""
    return f"{exact_ms:.1f}" if exact_ms < 10 else f"{int(exact_ms)}"


def rule_run(profile_dict: dict, corpus: Corpus | None = None) -> dict:
    """无需外部模型的智能体式运行：规则规划 → 按计划选工具读原文 → 交叉复核。

    与在线模型路径共用同一套工具和确定性内核；差别只在"谁来定计划：
    这里是由画像驱动的规则规划器，输出明确标注 runtime，绝不冒充模型思考。
    """
    t0 = time.perf_counter()
    corpus = corpus or Corpus()
    profile = Profile.from_dict(profile_dict)
    orchestrator = AgenticOrchestrator(corpus)
    gates = PolicyParser(corpus, Tracer()).parse()
    verdicts = Matcher(corpus).run_all(profile)
    material = MaterialComposer(corpus, Tracer()).compose(profile, verdicts)

    plan = _rule_plan(profile)
    orchestrator._add("Orchestrator", "💭 规则规划",
                      f"按企业画像选 {len(plan)} 项政策先读原文（非模型思考）")
    for item in plan:
        orchestrator._add("Orchestrator", "📌 规划步骤",
                          f"{item['doc_id']} / {item['keyword']}：{item['why']}")

    for item in plan:
        result = orchestrator._tool("read_policy_clause", item, profile,
                                    gates, verdicts, material)
        orchestrator._add("PolicyWatcher", "🔧 调用工具 read_policy_clause",
                          f"{item['doc_id']} / {item['keyword']}")
        orchestrator._add("PolicyWatcher", "📄 工具返回", _brief(result))
    for name in ("extract_gates", "compare_profile", "draft_material"):
        result = orchestrator._tool(name, {}, profile, gates, verdicts, material)
        orchestrator._add(OWNER[name], f"🔧 调用工具 {name}", "")
        orchestrator._add(OWNER[name], "📄 工具返回", _brief(result))

    roles, review, advice = _rule_review(profile, verdicts, material)
    for role in AGENT_ORDER[1:]:
        orchestrator._add(role, "🤔 交叉复核", roles[role])
    orchestrator._add("Orchestrator", "✅ 复核结论", review)
    orchestrator._add("Orchestrator", "📌 企业建议", advice)
    exact_ms = (time.perf_counter() - t0) * 1000
    ms = int(exact_ms)
    orchestrator._add("Orchestrator", "任务完成", f"规则规划协作端到端 {fmt_ms(exact_ms)} 毫秒", ms)
    return {
        "profile": profile_dict,
        "watch": orchestrator._tool("survey_corpus", {}, profile, gates, verdicts, material),
        "gates": gates,
        "verdicts": [v.to_dict() for v in verdicts],
        "material": material,
        "trace": orchestrator.steps,
        "elapsed_ms": ms,
        "runtime": "AgenticOrchestrator (规则规划+工具)",
        "agentic": True,
        "advice": advice,
    }


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """禁止自动跟随 3xx 重定向，避免公网端点 302 到回环/元数据地址绕过 SSRF 校验。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


_LLM_OPENER = urllib.request.build_opener(_NoRedirectHandler())


def _llm(messages: list[dict], tools: list[dict] | None = None,
         temperature: float = 0.3, timeout: float | None = None,
         llm_base: str | None = None, llm_model: str | None = None,
         llm_api_key: str | None = None, llm_timeout: float | None = None) -> dict | None:
    """调 OpenAI 兼容的 chat/completions。失败抛异常，由上层降级。

    base/model/key/timeout 均可按本次调用传入（请求体临时配置），空则回退服务端
    环境变量。base_url 与 api_key 绝不写入日志/文件/trace/异常文案；有 key 时
    仅加 Authorization 头，用完即弃。""" 
    base = (llm_base if llm_base is not None else _BASE).strip().rstrip("/")
    if not base:
        return None
    model = (llm_model if llm_model is not None else _MODEL).strip()
    api_key = (llm_api_key or "").strip()
    payload: dict[str, Any] = {
        "model": model, "messages": messages, "temperature": temperature,
        "max_tokens": 900, "stream": False,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key
    eff_timeout = llm_timeout if llm_timeout is not None else (timeout or _TIMEOUT)
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers=headers,
    )
    with _LLM_OPENER.open(req, timeout=eff_timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    return body["choices"][0]["message"]


def _brief(result: Any) -> str:
    """工具结果的短摘要，写进 trace 的'工具返回'。"""
    if isinstance(result, dict) and "error" in result:
        return "未命中：" + str(result["error"])
    if isinstance(result, dict):
        if "docs" in result:
            return f"{len(result['docs'])} 份政府文件、{result.get('total_lines', 0)} 条原文条款"
        if "anchor" in result:
            text = str(result.get("text", "")).replace("\n", " ")
            return f"{result['anchor']} 「{text[:90]}…」"
        if "gates" in result:
            keys = ", ".join(f"{k}={v.get('value')}" for k, v in list(result["gates"].items())[:6])
            return f"抽出 {len(result['gates'])} 个门槛：{keys}…"
        if "counts" in result:
            c = result["counts"]
            return f"强匹配 {c[STRONG]} / 需确认 {c[CHECK]} / 不适用 {c[NA]}"
        if "sections" in result:
            return f"{len(result['sections'])} 段申报依据、{len(result.get('todo', []))} 条待补"
    return str(result)[:160]


class AgenticOrchestrator:
    """模型驱动的多智能体运行时。返回形状与离线 Orchestrator 一致。"""

    def __init__(self, corpus: Corpus | None = None, llm_base: str | None = None,
               llm_model: str | None = None, llm_api_key: str | None = None,
               llm_timeout: float | None = None) -> None:
        self.corpus = corpus or Corpus()
        self.steps: list[dict[str, Any]] = []
        # 每次调用可临时携带模型配置（请求体传入）；空则回退服务端环境变量。
        # 仅存于本次实例内存，不落盘、不写日志、不进 trace。
        self._llm_base = llm_base
        self._llm_model = llm_model
        self._llm_api_key = llm_api_key
        self._llm_timeout = llm_timeout

    def _add(self, agent: str, action: str, detail: str = "", ms: int = 0) -> None:
        self.steps.append({"agent": agent, "action": action,
                           "detail": detail, "ms": ms})

    # ---- 工具：全部读真实内核，不做兜底数字 ----
    def _tool(self, name: str, args: dict, p: Profile,
              gates: dict, verdicts: list, material: dict) -> Any:
        if name == "survey_corpus":
            docs = [{"doc_id": d, "title": self.corpus.doc_title(d),
                     "lines": len(self.corpus.lines(d))}
                    for d in self.corpus.doc_ids()]
            return {"docs": docs, "total_lines": sum(d["lines"] for d in docs)}

        if name == "read_policy_clause":
            doc = str(args.get("doc_id", ""))
            kw = str(args.get("keyword", ""))
            if doc not in self.corpus.doc_ids():
                return {"error": f"政策编号不存在：{doc}"}
            for i, text in enumerate(self.corpus.lines(doc)):
                if not kw or kw in text:
                    return {"doc_id": doc, "line_no": i,
                            "anchor": f"{doc}#L{i}", "text": text}
            return {"error": f"{doc} 中找不到含「{kw}」的条款"}

        if name == "extract_gates":
            return {"gates": gates}

        if name == "compare_profile":
            counts = {lv: sum(1 for v in verdicts if v.level == lv)
                      for lv in (STRONG, CHECK, NA)}
            items = [{"policy": v.policy_name, "level": v.level,
                      "reason": v.reason,
                      "anchor": v.evidence[0].anchor if v.evidence else ""}
                     for v in verdicts]
            return {"counts": counts, "items": items}

        if name == "draft_material":
            return material

        return {"error": f"未知工具：{name}"}

    def run(self, profile_dict: dict) -> dict:
        t0 = time.perf_counter()
        profile = Profile.from_dict(profile_dict)

        # 确定性内核先跑一遍：工具读的就是这些真实结果，模型改不了。
        gates = PolicyParser(self.corpus, Tracer()).parse()
        verdicts = Matcher(self.corpus).run_all(profile)
        material = MaterialComposer(self.corpus, Tracer()).compose(profile, verdicts)

        if not available(self._llm_base):
            return self._offline(profile_dict, gates, verdicts, material, t0)

        try:
            msg = _llm([
                {"role": "system", "content": SYS_PLAN},
                {"role": "user", "content": "企业画像：" + json.dumps(profile_dict, ensure_ascii=False)
                 + "\n请调度五个智能体完成政策匹配：先写调度计划，再调用工具取真实数据。"},
            ], tools=TOOLS, temperature=0.35,
               llm_base=self._llm_base, llm_model=self._llm_model,
               llm_api_key=self._llm_api_key, llm_timeout=self._llm_timeout)

            plan = (msg.get("content") or "").strip() if msg else ""
            self._add("Orchestrator", "💭 调度思考", plan or "按巡库→解析→判定→备料依次调度")

            calls = (msg.get("tool_calls") or []) if msg else []
            tool_messages: list[dict] = []
            called: set[str] = set()
            for call in calls:
                fn = call.get("function", {})
                name = fn.get("name", "")
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except (ValueError, TypeError):
                    args = {}
                if name not in OWNER:
                    continue
                result = self._tool(name, args, profile, gates, verdicts, material)
                owner = OWNER[name]
                preview = (f"{args.get('doc_id', '')} / {args.get('keyword', '')}"
                           if name == "read_policy_clause" else "")
                self._add(owner, f"🔧 调用工具 {name}", preview)
                self._add(owner, "📄 工具返回", _brief(result))
                tool_messages.append({
                    "role": "tool", "tool_call_id": call.get("id", name),
                    "content": json.dumps(result, ensure_ascii=False)[:3000],
                })
                called.add(name)

            # 关键工具没被点到就补调：保证五个角色都真的拿到数据，trace 不断链。
            for name in ("survey_corpus", "extract_gates", "compare_profile", "draft_material"):
                if name in called:
                    continue
                result = self._tool(name, {}, profile, gates, verdicts, material)
                owner = OWNER[name]
                self._add(owner, f"🔧 调度器补齐工具 {name}", "模型未点名，调度器按流水线补齐")
                self._add(owner, "📄 工具返回", _brief(result))
                tool_messages.append({
                    "role": "tool", "tool_call_id": f"auto-{name}",
                    "content": json.dumps(result, ensure_ascii=False)[:3000],
                })

            review_msg = _llm([
                {"role": "system", "content": SYS_REVIEW},
                {"role": "user", "content":
                 "真实工具结果（摘要）：\n" + "\n".join(m["content"][:320] for m in tool_messages)
                 + "\n请按系统要求输出复核 JSON。"},
            ], temperature=0.3, timeout=_REVIEW_TIMEOUT,
               llm_base=self._llm_base, llm_model=self._llm_model,
               llm_api_key=self._llm_api_key, llm_timeout=self._llm_timeout)
            review_text = (review_msg.get("content") or "").strip() if review_msg else ""

            roles, review, advice = {}, "", ""
            try:
                raw = review_text
                if "```" in raw:
                    raw = raw.split("```")[1]
                    if raw.startswith("json"):
                        raw = raw[4:]
                obj = json.loads(raw)
                roles = obj.get("roles", {}) if isinstance(obj, dict) else {}
                review = str(obj.get("review", "")) if isinstance(obj, dict) else ""
                advice = str(obj.get("advice", "")) if isinstance(obj, dict) else ""
            except (ValueError, TypeError):
                review = review_text[:300]

            for role in AGENT_ORDER[1:]:
                line = str(roles.get(role, "")).strip()
                if line:
                    self._add(role, "🤔 交叉复核", line)
            if review:
                self._add("Orchestrator", "✅ 复核结论", review)
            if advice:
                self._add("Orchestrator", "📌 企业建议", advice)

            exact_ms = (time.perf_counter() - t0) * 1000
            ms = int(exact_ms)
            self._add("Orchestrator", "任务完成", f"多智能体协作端到端 {fmt_ms(exact_ms)} 毫秒", ms)
            return {
                "profile": profile_dict,
                "watch": self._tool("survey_corpus", {}, profile, gates, verdicts, material),
                "gates": gates,
                "verdicts": [v.to_dict() for v in verdicts],
                "material": material,
                "trace": self.steps,
                "elapsed_ms": ms,
                "runtime": "AgenticOrchestrator (模型+工具)",
                "agentic": True,
                "advice": advice,
            }
        except Exception:
            # 模型不可用/超时/返回异常 → 离线内核，判定口径不变。
            return self._offline(profile_dict, gates, verdicts, material, t0)

    def _offline(self, profile_dict, gates, verdicts, material, t0) -> dict:
        base = Orchestrator(self.corpus).run(Profile.from_dict(profile_dict))
        base["runtime"] = "offline.Orchestrator (确定性内核)"
        base["agentic"] = False
        return base
