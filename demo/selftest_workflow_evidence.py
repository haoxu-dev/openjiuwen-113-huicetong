# -*- coding: utf-8 -*-
"""惠策通 · v21.36 官方 Workflow / LongTermMemory / 可选润色组件证据自检（可失败）。

验证：
1. /api/runtime 默认官方引擎 openjiuwen.Workflow + SDK 0.1.21 + 官方 LongTermMemory 持久化；
2. /api/match 每请求独立官方 Workflow：trace 覆盖 4 个 WorkflowComponent 角色与 Orch/Experience；
3. 官方 LongTermMemory 同画像跨请求命中、不同画像隔离（A/B 可观测，不靠猜测）；
4. /api/assistant/guide 也由官方 Runner 的 AssistantAdvisor 组件执行（离线/模型降级两条路径）；
5. 判定/金额/锚点始终来自确定性内核，模型降级不改变结果、不回显端点。
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import tempfile

_DEMO = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(_DEMO))
for _p in (os.getenv("OPENJIUWEN_SDK_PATH"), str(_DEMO / ".sdk")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

os.environ.setdefault("HUICE_ALLOW_LOCAL_LLM", "1")
os.environ["HUICETONG_MEMORY_DB"] = str(
    pathlib.Path(tempfile.mkdtemp(prefix="huicetong-wf-evidence-")) / "experience")

from fastapi.testclient import TestClient  # noqa: E402
import server as srv  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        PASS.append(name)
    else:
        FAIL.append(name + (" [" + detail[:300] + "]" if detail else ""))


PROFILE = {
    "name": "常州精密机械厂", "industry": "通用设备制造业",
    "employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0,
    "annual_sales_wan": 96.0, "vat_taxpayer": "小规模", "rd_expense_wan": 142.0,
    "is_tech_sme": True, "is_ic_or_machine_tool": False, "ip_formed": False,
    "innovative_sme_certified": None,
}

tc = TestClient(srv.app)

# 1. runtime
rt = tc.get("/api/runtime").json()
mem = rt.get("memory") or {}
check("runtime 默认 openjiuwen.Workflow + SDK 0.1.21",
      rt.get("active") == "openjiuwen.Workflow" and rt.get("sdk_version") == "0.1.21",
      json.dumps(rt, ensure_ascii=False))
check("runtime 官方 LongTermMemory 可用且持久化",
      mem.get("backend") == "openjiuwen.LongTermMemory" and mem.get("available") is True
      and mem.get("persistent") is True, json.dumps(mem, ensure_ascii=False))

# 2. official workflow trace
m1 = tc.post("/api/match", json=PROFILE).json()
trace = m1.get("trace") or []
agents = {t.get("agent") for t in trace if isinstance(t, dict)}
roles = {"PolicyWatcher", "PolicyParser", "PolicyMatcher", "MaterialComposer"}
check("match runtime=openjiuwen.Workflow（非离线回退）",
      m1.get("runtime") == "openjiuwen.Workflow", str(m1.get("runtime")))
check("match trace 覆盖 4 个 WorkflowComponent 角色 + Orchestrator/ExperienceMemory",
      roles.issubset(agents) and "Orchestrator" in agents and "ExperienceMemory" in agents,
      str(sorted(agents)))
check("match trace 行数 >= 40（真实执行轨迹，不是静态一步）",
      len(trace) >= 40, "trace_len=%d" % len(trace))
levels = [v.get("level") for v in m1.get("verdicts", [])]
check("match 五条判定 04/01/00（强匹配 4 / 需确认 1 / 不适用 0）",
      len(levels) == 5 and levels.count("强匹配") == 4
      and levels.count("需确认") == 1 and levels.count("不适用") == 0,
      str(levels))

# 3. memory A/B
o1 = (m1.get("memory") or {}).get("official") or {}
check("首次请求官方记忆后端 = openjiuwen.LongTermMemory 且写入 1 条",
      o1.get("backend") == "openjiuwen.LongTermMemory" and o1.get("available") is True
      and (o1.get("experience") or {}).get("records") == 1,
      json.dumps(o1, ensure_ascii=False)[:240])
m2 = tc.post("/api/match", json=PROFILE).json()
o2 = (m2.get("memory") or {}).get("official") or {}
hints = (o2.get("experience") or {}).get("hints") or []
check("同画像第二次请求命中经验（records=2 且 hints 指向仍缺失字段）",
      (o2.get("experience") or {}).get("records") == 2 and any(
          ("上次判定缺失" in str(h)) and ("innovative_sme_certified" in str(h))
          for h in hints), json.dumps(o2, ensure_ascii=False)[:400])
check("同画像两次判定逐项一致（记忆不改变判定/金额）",
      [v.get("level") for v in m2.get("verdicts", [])] == levels,
      str([v.get("level") for v in m2.get("verdicts", [])]))
m3 = tc.post("/api/match", json={"name": "另一家餐饮企业", "industry": "餐饮业",
                                 "employees": 420}).json()
o3 = (m3.get("memory") or {}).get("official") or {}
check("不同画像经验隔离（records=1 且无上次提示）",
      (o3.get("experience") or {}).get("records") == 1
      and not ((o3.get("experience") or {}).get("hints") or []),
      json.dumps(o3, ensure_ascii=False)[:240])

# 4. guide via official AssistantAdvisor component
g = tc.post("/api/assistant/guide", json={
    "message": "我们是一家机械厂，小规模纳税人，研发费用 10 万",
    "profile": {"industry": "通用设备制造业", "vat_taxpayer": "小规模"},
}).json()
wt = g.get("workflow_trace") or []
check("assistant/guide 离线也由 openjiuwen.Workflow 的 AssistantAdvisor 执行",
      g.get("mode") == "offline" and g.get("model_used") is False
      and g.get("runtime") == "openjiuwen.Workflow"
      and any(t.get("agent") == "AssistantAdvisor" for t in wt),
      json.dumps({k: g.get(k) for k in ("mode", "runtime", "workflow_trace")}, ensure_ascii=False)[:300])
check("assistant/guide 离线不返回判定/金额字段（不越权）",
      "verdicts" not in g and "amount_wan" not in g and "amount" not in g,
      str(sorted(g.keys())))

g_bad = tc.post("/api/assistant/guide", json={
    "message": "我们是一家机械厂，小规模纳税人，研发费用 10 万",
    "profile": {"industry": "通用设备制造业", "vat_taxpayer": "小规模"},
    "llm_base_url": "http://127.0.0.1:9/v1", "llm_model": "m",
}).json()
wt_bad = g_bad.get("workflow_trace") or []
check("assistant/guide 模型不可达：AssistantAdvisor 内降级且不回显端点",
      g_bad.get("mode") == "model" and g_bad.get("degraded") is True
      and g_bad.get("model_used") is False and g_bad.get("runtime") == "openjiuwen.Workflow"
      and any(t.get("agent") == "AssistantAdvisor" for t in wt_bad)
      and "127.0.0.1:9" not in json.dumps(g_bad, ensure_ascii=False),
      json.dumps({k: g_bad.get(k) for k in ("mode", "degraded", "model_used", "runtime")}, ensure_ascii=False)[:300])

g_inv = tc.post("/api/assistant/guide", json={
    "message": "x", "profile": {}, "llm_base_url": "ftp://evil.example/v1", "llm_model": "m"})
check("assistant/guide 非法端点仍 400 INVALID_LLM_BASE_URL",
      g_inv.status_code == 400 and g_inv.json().get("error") == "INVALID_LLM_BASE_URL",
      "%s %s" % (g_inv.status_code, g_inv.text[:160]))

# 5. SDK/Workflow 回退：不得把直接调用伪称官方 Workflow
from unittest.mock import patch as _patch  # noqa: E402

with _patch.object(srv, "_runtime", None):
    gf = tc.post("/api/assistant/guide", json={
        "message": "我们是一家机械厂，小规模纳税人", "profile": {"industry": "通用设备制造业"}}).json()
check("SDK 缺失回退：直接调用，runtime=direct-fallback 且无官方 trace",
      gf.get("mode") == "offline" and gf.get("runtime") == "direct-fallback"
      and gf.get("workflow_trace") == [] and bool(gf.get("recognized")),
      json.dumps({k: gf.get(k) for k in ("mode", "runtime", "workflow_trace")}, ensure_ascii=False)[:240])

class _BoomRuntime:
    async def run_guide(self, *a, **kw):
        raise RuntimeError("simulated official workflow failure")

with _patch.object(srv, "_runtime", _BoomRuntime()):
    gb = tc.post("/api/assistant/guide", json={
        "message": "我们是一家机械厂，小规模纳税人", "profile": {"industry": "通用设备制造业"}}).json()
check("官方 Workflow 异常回退：runtime=direct-fallback，不伪称官方、不泄露异常",
      gb.get("mode") == "offline" and gb.get("runtime") == "direct-fallback"
      and gb.get("workflow_trace") == [] and "simulated" not in json.dumps(gb, ensure_ascii=False),
      json.dumps({k: gb.get(k) for k in ("mode", "runtime", "workflow_trace")}, ensure_ascii=False)[:240])

print("=" * 60)
for i, n in enumerate(PASS, 1):
    print("PASS %02d %s" % (i, n))
for n in FAIL:
    print("FAIL " + n)
print("=" * 60)
print("通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
print("WORKFLOW_EVIDENCE_OK" if not FAIL else "WORKFLOW_EVIDENCE_FAIL")
raise SystemExit(1 if FAIL else 0)
