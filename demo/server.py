# -*- coding: utf-8 -*-
"""惠策通 · FastAPI 服务

  GET  /            前端页面
  GET  /api/corpus  原文库清单
  POST /api/match   {企业画像} → 三值判定 + 证据链 + 材料草稿 + 执行轨迹
"""
from __future__ import annotations

import math
import os
import pathlib
import sys
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, field_validator

sys.path.insert(0, str(pathlib.Path(__file__).parent))

# 官方 openJiuwen SDK：必须在任何依赖它的模块实例化之前注入 sys.path。
# 优先用项目自带的隔离目录（.sdk/），评委开箱即是官方引擎；也接受
# OPENJIUWEN_SDK_PATH 覆盖；两者都没有才退回离线内核。
for _sdk_path in (
    os.getenv("OPENJIUWEN_SDK_PATH"),
    str(pathlib.Path(__file__).parent / ".sdk"),
):
    if _sdk_path and os.path.isdir(_sdk_path) and _sdk_path not in sys.path:
        sys.path.insert(0, _sdk_path)

from agents import Orchestrator
from agentic import rule_run
from chat import answer as chat_answer
from core import Corpus, Profile
from memory_layers import MemoryLayers
from official_memory import OfficialExperienceMemory

WEB = pathlib.Path(__file__).parent / "web"
app = FastAPI(title="惠策通")


def _jsonable_detail(errors):
    """把校验错误里的 NaN/Infinity 转成字符串，避免 422 响应本身序列化成 500。"""
    out = []
    for e in errors:
        item = dict(e)
        val = item.get("input")
        if isinstance(val, float) and not math.isfinite(val):
            item["input"] = str(val)
        ctx = item.get("ctx")
        if isinstance(ctx, dict):
            item["ctx"] = {k: (str(v) if isinstance(v, BaseException) else v)
                           for k, v in ctx.items()}
        out.append(item)
    return out


@app.exception_handler(RequestValidationError)
async def _validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(status_code=422,
                        content={"detail": _jsonable_detail(exc.errors())})


_orch = Orchestrator()
# 经验层跨请求复用：上次缺过的字段，本次同画像再判定能给出真实提示。
_memory = MemoryLayers()
# 官方 long-term memory：同画像跨请求复用真实缺失字段，不预置主观结论。
_official_memory = OfficialExperienceMemory()

# 官方 openJiuwen 运行时：优先使用；SDK 不在时退回原 Orchestrator，保证离线可跑。
# SDK 存在但 import 失败（多半是 requirements.txt 未装全）时，不静默伪装成保底路径：
# _runtime_error 会保留异常类型，/api/runtime 的 error 字段会据此提示补依赖。
_runtime = None
_runtime_error = ""
_sdk_present = any(
    os.path.isdir(pathlib.Path(p) / "openjiuwen")
    for p in (os.getenv("OPENJIUWEN_SDK_PATH"), pathlib.Path(__file__).parent / ".sdk")
    if p
)
try:
    import jiuwen_runtime as _jr

    from openjiuwen.core.workflow import WorkflowCard as _Card

    _flow, _, _, _key = _jr.build_workflow()
    from openjiuwen.core.runner.runner import Runner
    Runner.resource_mgr.add_workflow(_Card(id=_key), lambda: _flow)
    _runtime = _jr
    _runtime.flow = _flow
except Exception as _exc:  # pragma: no cover - 离线环境兜底
    # 异常原文可能带本机绝对路径；只留类型供排障，不回显给评委（Q41）。
    _runtime_error = type(_exc).__name__
    # SDK 代码已在 .sdk/ 或 OPENJIUWEN_SDK_PATH 里，却仍导入失败 = 依赖缺失/版本不符。
    # 这是部署缺陷，不是"没装 SDK 的保底场景"，必须在启动日志和 /api/runtime 显式暴露。
    if _sdk_present:
        print(
            f"[FATAL-RUNTIME] 官方 SDK 已安装但初始化失败（{_runtime_error}）。"
            "请按 README 重新执行 python -m pip install -r requirements.txt "
            "补齐 SDK 传递依赖；当前运行在离线保底内核，不是官方路径。",
            file=sys.stderr,
        )

# 每次请求独立建图、独立 Tracer、独立官方 session，判定主体可并发执行。


class ProfileIn(BaseModel):
    """企业画像输入。

    数值字段严格校验：负数、NaN、Infinity、布尔/字符串冒充数字一律拒绝（HTTP 422），
    避免"没填/填错反而判强匹配"和 JSON 序列化 500。未填就是 None，判定走"需确认"。
    """
    model_config = {"strict": True}

    name: str = "示例企业"
    industry: str = ""
    employees: int | None = None
    assets_wan: float | None = None
    taxable_income_wan: float | None = None
    annual_sales_wan: float | None = None
    vat_taxpayer: str | None = None  # 未填=None→需确认，不再默认"小规模"白送强匹配
    rd_expense_wan: float | None = None
    is_tech_sme: bool | None = None
    is_ic_or_machine_tool: bool | None = None
    ip_formed: bool | None = None
    innovative_sme_certified: bool | None = None

    @field_validator("employees", "assets_wan", "taxable_income_wan",
                     "annual_sales_wan", "rd_expense_wan")
    @classmethod
    def _non_negative_finite(cls, v):
        if v is None:
            return None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError("必须是数字")
        if not math.isfinite(v):
            raise ValueError("不能是 NaN 或无穷大")
        if v < 0:
            raise ValueError("不能为负数")
        if v > 1e12:  # 10000 亿元，远超任何真实企业，防金额溢出
            raise ValueError("数值超出合理范围")
        return v

    @field_validator("vat_taxpayer")
    @classmethod
    def _vat_value(cls, v):
        if v is None:
            return None
        if v not in ("小规模", "一般", "一般纳税人"):
            raise ValueError("纳税人类型只能是 小规模 / 一般")
        return "小规模" if v == "小规模" else "一般"


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


@app.get("/api/corpus")
def corpus_list():
    docs = []
    total = 0
    for did in _orch.corpus.doc_ids():
        n = len(_orch.corpus.lines(did))
        total += n
        docs.append({
            "doc_id": did,
            "title": _orch.corpus.doc_title(did),
            "url": _orch.corpus.doc_url(did),
            "lines": n,
        })
    return {"docs": docs, "total_lines": total}


@app.get("/api/corpus/full")
def corpus_full():
    """全部政策原文条款（供前端原文墙/扫描器真实联动，只读）。"""
    docs = []
    total = 0
    for did in _orch.corpus.doc_ids():
        lines = _orch.corpus.lines(did)
        total += len(lines)
        docs.append({
            "doc_id": did,
            "title": _orch.corpus.doc_title(did),
            "url": _orch.corpus.doc_url(did),
            "lines": [
                {"line_no": i, "anchor": f"{did}#L{i}", "text": txt}
                for i, txt in enumerate(lines)
            ],
        })
    return {"docs": docs, "total_lines": total}


@app.get("/api/corpus/line")
def corpus_line(doc_id: str, line: int):
    lines = _orch.corpus.lines(doc_id)
    if line < 1 or line > len(lines):
        return JSONResponse({"error": "line out of range"}, status_code=404)
    return {"doc_id": doc_id, "line": line, "text": lines[line - 1]}


def _strip_internal(result: dict) -> dict:
    """剥离官方引擎带出的内部计时字段（_component/_ms），两条路径返回结构一致。"""
    for key in ("_component", "_ms"):
        result.pop(key, None)
    if isinstance(result.get("watch"), dict):
        for key in ("_component", "_ms"):
            result["watch"].pop(key, None)
    return result


async def _postprocess(payload: dict, result: dict, runtime_name: str) -> dict:
    """两分支公共出口：统一 runtime 标记、注入三层记忆、剥离内部字段。"""
    result = _strip_internal(result)
    result["runtime"] = runtime_name
    profile_obj = Profile.from_dict(payload)
    profile_dict = {k: getattr(profile_obj, k) for k in profile_obj.__dataclass_fields__}
    result["memory"] = _memory.build(profile_dict, result.get("verdicts", []))
    official = await _official_memory.build(profile_dict, result.get("verdicts", []))
    if official is not None:
        result["memory"]["official"] = official
        result["trace"].extend(official["trace"])
    return result


@app.post("/api/match")
async def match(p: ProfileIn):
    payload = p.model_dump()
    if _runtime is not None:
        # jiuwen_runtime.run() 每次请求独立建图、独立 Tracer、独立官方 session，
        # 判定主体不串行；官方 Runner 与图结构保持真实执行。
        result = await _runtime.run(payload)
        result = await _postprocess(payload, result, result.get("runtime") or "openjiuwen.Workflow")
        return JSONResponse(result)
    # 每次请求都用新的 Orchestrator，trace 才不会串
    orch = Orchestrator(Corpus())
    result = orch.run(Profile.from_dict(payload))
    result = await _postprocess(payload, result, "offline.Orchestrator")
    return JSONResponse(result)


class AnalyzeIn(BaseModel):
    # 模型地址/模型名只从本次请求传入，不落盘、不进包、不写日志。
    base_url: str = ""
    model: str = ""
    verdicts: list[dict] = []
    gates: dict = {}
    profile: dict = {}


class AgenticRunIn(ProfileIn):
    """/api/agentic/run 的单一请求体：企业画像字段 + 可选的临时模型配置。

    继承 ProfileIn 的全部画像字段与校验；llm_* 三字段仅 mode=model 使用，
    留空则回退服务端环境变量 HUICE_LLM_BASE_URL / HUICE_LLM_MODEL。
    仅本次请求内存在，绝不落盘、不写日志、不进 trace、不回显给前端。
    """

    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""


@app.post("/api/agentic/run")
async def agentic_run(p: AgenticRunIn, mode: str = "rule"):
    """现场可验的多智能体轨迹。

    mode=rule（默认）：规则规划 → 按画像选原文 → 交叉复核，不依赖外部模型，
        runtime 明确标注为规则规划，不冒充模型思考；忽略任何模型配置字段。
    mode=model：由模型端点驱动五角色自主调度 + 工具调用，
        runtime 标注为「AgenticOrchestrator (模型+工具)」。端点可来自服务端环境变量
        HUICE_LLM_BASE_URL，也可由请求体临时传入（llm_base_url/llm_model/llm_api_key，
        仅本次请求用、不落盘、不写日志、不进 trace）。两者都未提供时明确返回 503，
        绝不静默用规则轨迹冒充模型思考。
    两条路径的判定、金额、锚点都来自与 /api/match 相同的确定性内核。
    """
    # 画像字段（剔除 llm_* 临时配置）与 /api/match 保持同一 Profile 口径。
    profile_dump = p.model_dump(exclude={"llm_base_url", "llm_model", "llm_api_key"})
    if mode == "model":
        import agentic as _agentic
        # 请求体临时模型配置：仅本次请求用，绝不回显/落盘/进日志。
        req_base = (p.llm_base_url or "").strip()
        req_model = (p.llm_model or "").strip()
        req_key = (p.llm_api_key or "").strip()
        if req_base and not _agentic.validate_llm_base(req_base):
            # 降低 SSRF 风险：拒绝非 http(s)、内嵌凭证、私网/链路本地/元数据地址等；
            # 不回显用户输入内容。
            return JSONResponse({
                "error": "INVALID_LLM_BASE_URL",
                "hint": "模型端点仅支持 http/https 公网地址（DNS 解析结果必须全部为公网 IP）；"
                        "本机回环（http://127.0.0.1 / localhost）默认拒绝，"
                        "本地模型演示需服务端设置 HUICE_ALLOW_LOCAL_LLM=1；"
                        "不允许内嵌账号密码、query、私网/链路本地/云元数据地址。",
            }, status_code=400)
        # 可用性：请求体提供了 base 即视为已配置；否则以服务端 env 为准。
        if not _agentic.available(req_base):
            return JSONResponse({
                "error": "MODEL_ENDPOINT_NOT_CONFIGURED",
                "hint": "未提供模型端点。可在请求体传 llm_base_url/llm_model（可选 llm_api_key）现场重跑，"
                        "或由服务端设置 HUICE_LLM_BASE_URL / HUICE_LLM_MODEL；"
                        "规则规划轨迹请用默认 mode=rule，历史实录见 /static/agentic_proof.json。",
            }, status_code=503)
        try:
            orch = _agentic.AgenticOrchestrator(
                Corpus(), llm_base=req_base or None, llm_model=req_model or None,
                llm_api_key=req_key or None)
            result = orch.run(profile_dump)
        except Exception as exc:
            # 异常原文可能带端点/凭证；只留类型，不回显。
            return JSONResponse({
                "error": "MODEL_RUN_FAILED",
                "detail": type(exc).__name__,
            }, status_code=502)
        result = await _postprocess(profile_dump, result, result["runtime"])
        return JSONResponse(result)
    # mode=rule：忽略请求体里的任何模型配置字段，始终走离线规则规划。
    result = rule_run(profile_dump, Corpus())
    result = await _postprocess(profile_dump, result, result["runtime"])
    return JSONResponse(result)


@app.get("/api/agentic/capability")
def agentic_capability():
    """现场自证：模型驱动路径是否已配置、规则路径是否可用。不暴露任何地址或凭证。"""
    import agentic as _agentic
    return {
        "model_available": _agentic.available(),
        "model_mode": "configured" if _agentic.available() else "not_configured",
        "rule_mode": "always_available",
        "model_endpoint_in_package": False,
        "request_config_supported": True,
        "hint": ("可 POST /api/agentic/run?mode=model 现场重跑模型驱动协作"
                 if _agentic.available() else
                 "未配置模型端点；默认 mode=rule 现场可重跑，历史模型实录见 /static/agentic_proof.json"),
    }


@app.post("/api/analyze")
async def analyze(req: AnalyzeIn):
    from analysis import analyze as _analyze
    result = _analyze(req.verdicts, req.gates, req.profile, req.base_url, req.model)
    return JSONResponse(result)


class ChatIn(BaseModel):
    message: str = ""
    profile: ProfileIn | None = None
    history: list[dict[str, str]] | None = None


@app.post("/api/chat")
async def chat(req: ChatIn):
    base = req.profile.model_dump() if req.profile else None
    result = chat_answer(req.message, base, req.history)
    return JSONResponse(result)


class GuideIn(BaseModel):
    """/api/assistant/guide 请求体：原话 + 画像 + 可选模型配置。

    llm_* 三字段仅 mode=model 使用，仅本次请求内存在，绝不落盘、不写日志、不回显。
    """
    message: str = ""
    profile: dict = {}
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""


@app.post("/api/assistant/guide")
def assistant_guide(req: GuideIn):
    # 同步路由：model_guide 的 HTTP 调用会阻塞，交给 FastAPI 线程池，避免拖住离线切换等并发请求。
    """引导助手层：识别字段 → 追问选择题 → 建议。

    mode=offline（默认）：纯确定性算法，不调用任何模型。
    mode=model：请求体带 llm_base_url 时走 model_guide（严格校验，任何异常降级离线）。
    官方 SDK 可用时，本端点也由 openJiuwen Workflow + Runner 的 AssistantAdvisor 组件执行；
    SDK 不可用时退回直接调用，行为与之前一致。判定/金额/锚点始终由 /api/match 的确定性内核给出。
    """
    import asyncio as _asyncio
    import assistant as _assistant
    import agentic as _agentic

    message = req.message or ""
    profile = req.profile if isinstance(req.profile, dict) else {}
    req_base = (req.llm_base_url or "").strip()
    req_model = (req.llm_model or "").strip()
    explicit_base = bool(req_base)
    use_model = explicit_base

    if not req_base:
        # 未传请求级端点：若服务端已配置 HUICE_LLM_BASE_URL，则模型辅助走 env 端点；
        # 否则才是纯离线模式（不发起任何模型请求）。
        env_base = str(getattr(_agentic, "_BASE", "") or "").strip()
        if env_base:
            req_base = env_base
            use_model = True

    # 仅校验请求体传入的端点（env 端点是运维显式配置，由 model_guide 内部校验/降级）；
    # 不回显用户输入内容。
    if explicit_base and not _agentic.validate_llm_base(req_base):
        return JSONResponse({
            "error": "INVALID_LLM_BASE_URL",
            "hint": "模型端点仅支持 http/https 公网地址；本机回环需服务端设置 "
                    "HUICE_ALLOW_LOCAL_LLM=1；不允许内嵌凭证/私网/元数据地址。",
        }, status_code=400)

    guide = None
    if _runtime is not None:
        try:
            guide = _asyncio.run(_runtime.run_guide(
                message, profile,
                req_base if use_model else "",
                req_model if use_model else "",
                (req.llm_api_key or "") if use_model else "",
                use_model,
            ))
            if not isinstance(guide, dict) or "recognized" not in guide:
                guide = None
        except Exception:
            guide = None

    if guide is None:
        # SDK 不可用或官方工作流异常时的兼容回退；行为与原实现完全一致。
        if use_model:
            guide = _assistant.model_guide(
                message, profile, req_base, req_model or None, req.llm_api_key or "")
            guide["mode"] = "model"
            if guide.get("model_used") and not guide.get("steps"):
                guide["steps"] = ["读描述", "找缺口", "核原文", "给建议"]
        else:
            guide = _assistant.offline_guide(message, profile)
            guide["mode"] = "offline"
            guide["model_used"] = False
            guide["degraded"] = False
        guide["runtime"] = "direct-fallback"
        guide["workflow_trace"] = []
    else:
        if use_model:
            guide["mode"] = "model"
            if guide.get("model_used") and not guide.get("steps"):
                guide["steps"] = ["读描述", "找缺口", "核原文", "给建议"]
        else:
            guide["mode"] = "offline"
            guide["model_used"] = False
            guide["degraded"] = False

    return JSONResponse(guide)


@app.get("/api/runtime")
def runtime_status():
    # Q41 合规：不回显本机绝对路径，只给可核验的运行时状态。
    stats = {}
    if _runtime is not None and hasattr(_runtime, "concurrency_stats"):
        stats = _runtime.concurrency_stats()
    return {
        "active": "openjiuwen.Workflow" if _runtime else "offline.Orchestrator",
        "sdk_version": _runtime.sdk_version() if _runtime else "",
        "sdk_installed": _sdk_present,
        "error": _runtime_error if _runtime is None else "",
        "hint": ("" if _runtime else (
            "官方 SDK 已安装但依赖/版本不满足，请执行 python -m pip install -r requirements.txt"
            if _sdk_present else "未安装官方 SDK，运行在离线保底内核（判定结果一致）")),
        "concurrency": stats,
        "memory": _official_memory.status(),
    }


@app.get("/api/watchlist")
def watchlist(today: str | None = None):
    """盯窗（路线图第 5 步）：执行期截止前 7/3/1 天提醒，从原文抽截止日。

    只读、只提醒人去核对，不代提交。today 用 YYYY-MM-DD 注入便于复核。
    """
    from datetime import date
    from watchlist import collect_windows, render_reminders
    try:
        day = date.fromisoformat(today) if today else date.today()
    except ValueError:
        return JSONResponse({"error": "today 需为 YYYY-MM-DD"}, status_code=400)
    windows = collect_windows(_orch.corpus, day)
    return {"today": day.isoformat(), "windows": windows,
            "reminders": render_reminders(windows)}


class BatchIn(BaseModel):
    profiles: list[dict[str, Any]] = []


BatchIn.model_rebuild()


@app.post("/api/batch")
async def batch_endpoint(req: BatchIn):
    """园区批量版：多家企业共用同一判定内核，逐条带原文锚点。"""
    from batch import batch_match
    return batch_match(req.profiles)


@app.get("/api/channels")
def channels():
    """IM 推送模板与本地向量记忆适配器的可核验样例（不接真实账号）。"""
    from ecosystem_channels import (build_notification, render_dingtalk_markdown,
                                    render_feishu_card, render_wecom_markdown,
                                    vector_memory)
    c = build_notification("小型微利企业所得税优惠", "2027-12-31", "F2023-12#L7",
                           "https://www.gov.cn/zhengce/zhengceku/202308/content_6896379.htm")
    vm = vector_memory()
    vm.add("F2023-12#L7", "小型微利企业所得税优惠，年度应纳税所得额不超过300万元",
           {"doc_id": "F2023-12"})
    return {
        "payloads": c,
        "templates": {
            "wecom": render_wecom_markdown(c),
            "dingtalk": render_dingtalk_markdown(c),
            "feishu": render_feishu_card(c),
        },
        "vector_hits": vm.search("应纳税所得额 300 万元", top_k=1),
        "boundary": "仅生成模板与本地适配器，不向真实账号发送消息",
    }


app.mount("/static", StaticFiles(directory=str(WEB)), name="static")

if __name__ == "__main__":
    import uvicorn
    # 默认 8848；端口冲突时可用 HUICE_PORT 覆盖，无需改代码。
    port = int(os.environ.get("HUICE_PORT", "8848"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
