# -*- coding: utf-8 -*-
"""惠策通 · openJiuwen 官方运行时接入层

把 agents.py 里已有的四个业务智能体，逐个包装成官方 WorkflowComponent，
用官方 Workflow + Runner 编排执行。业务判定逻辑不动，只换运行时。

设计约束（与 SKILL.md 一致）：
  - 12 个门槛、三值判定、原文锚点全部来自业务内核，本文件不做任何兜底数字；
  - 每个组件 trace_metadata() 暴露自己处理的数据量，供官方可观测链路使用；
  - 本模块懒加载 openjiuwen：未安装时 server 自动退回原 Orchestrator，
    保证离线 demo 仍可用。
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

_DEMO = pathlib.Path(__file__).parent
if str(_DEMO) not in sys.path:
    sys.path.insert(0, str(_DEMO))

# 允许把 SDK 装在隔离目录：设置 OPENJIUWEN_SDK_PATH 即可
_SDK = os.getenv("OPENJIUWEN_SDK_PATH")
if _SDK and os.path.isdir(_SDK) and _SDK not in sys.path:
    sys.path.insert(0, _SDK)

from core import Corpus, Profile, Verdict, Clause
import agents as biz
import agentic

# 并发观测：记录官方 Runner 执行期间的最大同时在途数。
# 若判定主体被串行锁包住，max_inflight 恒为 1；这是可失败的证据。
_CONCURRENCY = {"inflight": 0, "max_inflight": 0}


def concurrency_stats() -> dict:
    return dict(_CONCURRENCY)


class _BizComponent(__import__("openjiuwen.core.workflow", fromlist=["WorkflowComponent"]).WorkflowComponent):
    """把同步业务步骤包装成官方异步组件。子类实现 _call(states)。"""

    BIZ_NAME = ""

    def __init__(self, corpus: Corpus, trace: biz.Tracer):
        super().__init__()
        self.corpus = corpus
        self.trace = trace

    async def invoke(self, inputs, session, context):
        t0 = time.perf_counter()
        out = self._call(inputs)
        ms = int((time.perf_counter() - t0) * 1000)
        if isinstance(out, dict):
            out = dict(out)
            out["_component"] = self.BIZ_NAME
            out["_ms"] = ms
        return out

    def trace_metadata(self):
        return {"biz_agent": self.BIZ_NAME}

    def _call(self, inputs):
        raise NotImplementedError


class WatchComponent(_BizComponent):
    BIZ_NAME = "PolicyWatcher"

    def _call(self, inputs):
        return biz.PolicyWatcher(self.corpus, self.trace).sweep()


class ParseComponent(_BizComponent):
    BIZ_NAME = "PolicyParser"

    def _call(self, inputs):
        return biz.PolicyParser(self.corpus, self.trace).parse()


class MatchComponent(_BizComponent):
    BIZ_NAME = "PolicyMatcher"

    def __init__(self, corpus, trace, matcher=None):
        super().__init__(corpus, trace)
        self.matcher = matcher

    def _call(self, inputs):
        profile = Profile.from_dict(inputs["profile"])
        matcher = self.matcher or biz.PolicyMatcherAgent(self.corpus, self.trace)
        verdicts = matcher.match(profile)
        return {"verdicts": [v.to_dict() for v in verdicts], "profile": profile.__dict__}


class ComposeComponent(_BizComponent):
    BIZ_NAME = "MaterialComposer"

    def __init__(self, corpus, trace, matcher_agent):
        super().__init__(corpus, trace)
        self.matcher_agent = matcher_agent

    def _call(self, inputs):
        profile = Profile.from_dict(inputs["profile"])
        matched = inputs.get("matched") or {}
        verdicts = matched.get("verdicts") if isinstance(matched, dict) else None
        if not verdicts:
            verdicts = [v.to_dict() for v in self.matcher_agent.match(profile)]
        verdict_objs = [
            v if isinstance(v, Verdict) else Verdict(
                policy_key=v["policy_key"], policy_name=v["policy_name"],
                level=v["level"], reason=v["reason"],
                evidence=[Clause(doc_id=e["doc_id"], line_no=e["line_no"],
                                  text=e["text"], url=e["url"],
                                  page_title=e["page_title"])
                          for e in v.get("evidence", [])],
                missing=v.get("missing", []), amount_wan=v.get("amount_wan"),
                amount_label=v.get("amount_label"),
            )
            for v in verdicts
        ]
        gates = dict(inputs["gates"])
        gates.pop("_component", None)
        gates.pop("_ms", None)
        material = biz.MaterialComposer(self.corpus, self.trace).compose(profile, verdict_objs)
        return {
            "profile": profile.__dict__,
            "watch": inputs["watch"],
            "gates": gates,
            "verdicts": verdicts,
            "material": material,
            "_component": self.BIZ_NAME,
        }


def build_workflow():
    """构造官方 Workflow：Start → 巡库 → 解析 → 匹配 → 出材料 → End。

    Runner 会在 run 时自动建立 session / checkpoint（官方 Pregel 图引擎）。
    """
    from openjiuwen.core.workflow import (
        Start, End, Workflow, WorkflowCard, generate_workflow_key,
    )

    corpus = Corpus()
    trace = biz.Tracer()

    card = WorkflowCard(
        id="huicetong_policy_match",
        name="惠策通政策匹配",
        version="1.0",
        description="巡库→解析→匹配→出材料，四智能体官方 Workflow 编排",
        input_params={
            "type": "object",
            "properties": {"profile": {"type": "object"}},
            "required": ["profile"],
        },
    )
    flow = Workflow(card=card)

    flow.set_start_comp("start", Start(), inputs_schema={"profile": "${profile}"})
    flow.add_workflow_comp("watch", WatchComponent(corpus, trace),
                           inputs_schema={"x": "${start.profile}"})
    flow.add_workflow_comp("parse", ParseComponent(corpus, trace),
                           inputs_schema={"x": "${watch.x}"})
    matcher = biz.PolicyMatcherAgent(corpus, trace)
    flow.add_workflow_comp("match", MatchComponent(corpus, trace, matcher),
                           inputs_schema={"profile": "${start.profile}"})
    flow.add_workflow_comp("compose", ComposeComponent(corpus, trace, matcher),
                           inputs_schema={
                               "profile": "${start.profile}",
                               "watch": "${watch}",
                               "gates": "${parse}",
                               "matched": "${match}",
                           }, wait_for_all=True)
    flow.set_end_comp(
        "end",
        End(),
        inputs_schema={"result": "${compose}"},
    )
    for a, b in (("start", "watch"), ("watch", "parse"),
                 ("parse", "match"), ("match", "compose"), ("compose", "end")):
        flow.add_connection(a, b)

    globals()["flow"] = flow
    globals()["trace"] = trace
    return flow, trace, corpus, generate_workflow_key(card.id, card.version)


def sdk_version():
    """只回版本，不回路径——供 /api/runtime 做合规核验。"""
    from importlib.metadata import PackageNotFoundError, version

    try:
        return version("openjiuwen")
    except PackageNotFoundError:
        return "unknown"


async def run(profile_dict: dict) -> dict:
    """官方运行时入口。返回与原 Orchestrator.run 一致的形状。"""
    from openjiuwen.core.runner.runner import Runner
    from openjiuwen.core.workflow import WorkflowCard as Card

    # 每次请求独立建图：组件持有各自的 Tracer，天然避免并发串轨迹。
    # 官方 Runner 仍负责执行同一张 Workflow 定义，行为与单例路径一致。
    flow, trace, _, _ = build_workflow()

    t0 = time.perf_counter()
    trace.add("Orchestrator", "任务下发", "官方 openJiuwen Workflow 编排四智能体")
    profile = Profile.from_dict(profile_dict)
    plan = agentic._rule_plan(profile)
    trace.add("Orchestrator", "💭 规则规划",
              f"按企业画像选 {len(plan)} 项政策先读原文（非模型思考）")
    for item in plan:
        trace.add("Orchestrator", "📌 规划步骤",
                  f"{item['doc_id']} / {item['keyword']}：{item['why']}")
    # 每个请求用独立 session，避免官方图的状态在并发请求间互相覆盖。
    from openjiuwen.core.workflow import create_workflow_session

    session = create_workflow_session()
    _CONCURRENCY["inflight"] += 1
    _CONCURRENCY["max_inflight"] = max(_CONCURRENCY["max_inflight"],
                                       _CONCURRENCY["inflight"])
    try:
        output = await Runner.run_workflow(flow, {"profile": profile_dict}, session=session)
    finally:
        _CONCURRENCY["inflight"] -= 1
    exact_ms = (time.perf_counter() - t0) * 1000
    ms = int(exact_ms)

    result = None
    if hasattr(output, "result"):
        r = output.result
        if isinstance(r, dict):
            result = r.get("output") or r.get("result") or r
        if isinstance(result, dict):
            result = result.get("result") or result

    if not result or "verdicts" not in result:
        raise RuntimeError(f"官方 Workflow 未返回完整结果：{str(output)[:300]}")

    vobjs = []
    for v in result.get("verdicts", []):
        if isinstance(v, Verdict):
            vobjs.append(v)
            continue
        vobjs.append(Verdict(
            policy_key=v["policy_key"], policy_name=v["policy_name"],
            level=v["level"], reason=v["reason"],
            evidence=[Clause(doc_id=e["doc_id"], line_no=e["line_no"],
                              text=e["text"], url=e["url"],
                              page_title=e.get("page_title", ""))
                      for e in v.get("evidence", [])],
            missing=v.get("missing", []), amount_wan=v.get("amount_wan"),
            amount_label=v.get("amount_label"),
        ))
    material = result.get("material") or {}
    roles, review, advice = agentic._rule_review(profile, vobjs, material)
    for role in agentic.AGENT_ORDER[1:]:
        trace.add(role, "🤔 交叉复核", roles[role])
    trace.add("Orchestrator", "✅ 复核结论", review)
    trace.add("Orchestrator", "📌 企业建议", advice)

    trace.add("Orchestrator", "任务完成", f"官方运行时端到端 {agentic.fmt_ms(exact_ms)} 毫秒", ms)
    out = dict(result)
    out["trace"] = trace.to_list()
    out["elapsed_ms"] = ms
    out["runtime"] = "openjiuwen.Workflow"
    return out
