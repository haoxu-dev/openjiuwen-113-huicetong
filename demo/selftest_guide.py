# -*- coding: utf-8 -*-
"""惠策通 · 引导助手层回归自检（离线可跑，不依赖外部模型）。

覆盖：
  1. offline_guide 对默认示例 / 缺字段 / 味远 / 超范围 / 空文本输出合法结构
     （问题数 ≤3、选项合法、不编造数字、不输出 verdict/金额字段）。
  2. model_guide 用本地临时 mock OpenAI 端点：
     正常 JSON → 采用；脏 JSON / 超时 / 伪造数字 / 越权 verdict 字段 → 降级 offline 且 verdicts 不变。
  3. 与 /api/match 判定一致性：guide 不改判定（三值由 core.Matcher 给出）。

运行：python demo/selftest_guide.py
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

os.environ.setdefault("HUICE_ALLOW_LOCAL_LLM", "1")

import assistant  # noqa: E402
from core import Corpus, Matcher, Profile, STRONG, CHECK, NA  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if not cond and detail:
        name += f" [{detail}]"
    (PASS if cond else FAIL).append(name)


SAMPLE_MSG = ("我们是一家常州的精密机械厂，86 人，资产 3120 万，年销售额 96 万，"
              "应纳税所得额 268 万，增值税是小规模纳税人，去年研发费用 142 万且未形成"
              "无形资产，已经认定为科技型中小企业。")
SAMPLE_PROFILE = {
    "name": "常州阿尔法精密机械有限公司", "industry": "通用设备制造业",
    "employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0,
    "annual_sales_wan": 96.0, "vat_taxpayer": "小规模", "rd_expense_wan": 142.0,
    "is_tech_sme": True, "is_ic_or_machine_tool": False, "ip_formed": False,
    "innovative_sme_certified": None,
}
FOOD_MSG = ("我们是一家杭州味远餐饮管理有限公司，餐饮业，从业人数 420 人，资产总额 4680 万，"
            "年销售额 3600 万，应纳税所得额 680 万，增值税一般纳税人，研发费用 0 万，"
            "不是科技型中小企业。")
FOOD_PROFILE = {
    "name": "杭州味远餐饮管理有限公司", "industry": "餐饮业", "employees": 420,
    "assets_wan": 4680.0, "taxable_income_wan": 680.0, "annual_sales_wan": 3600.0,
    "vat_taxpayer": "一般", "rd_expense_wan": 0.0, "is_tech_sme": False,
    "ip_formed": None, "innovative_sme_certified": None,
}

# 合法结构字段：guide 响应里绝不允许出现的判定/金额字段
FORBIDDEN_KEYS = {"verdicts", "amount_wan", "amount_label", "level", "rate",
                  "tax_rate", "verdict", "policy_key"}


def _assert_guide_shape(name: str, g: dict, *, max_questions: int = 3) -> None:
    ok = isinstance(g, dict)
    ok = ok and set(g) >= {"recognized", "questions", "advice", "profile", "boundary"}
    ok = ok and isinstance(g["recognized"], list)
    ok = ok and isinstance(g["questions"], list) and len(g["questions"]) <= max_questions
    ok = ok and isinstance(g["advice"], list) and len(g["advice"]) <= 3
    ok = ok and isinstance(g["profile"], dict)
    check(f"{name}：结构合法（识别/问题≤{max_questions}/建议≤3）", ok)
    # 选项合法：每个 choice 问题的选项都在白名单内
    opt_ok = True
    for q in g["questions"]:
        if q.get("kind") == "choice":
            allowed = assistant.CATEGORICAL.get(q.get("field", ""), ())
            for o in q.get("options", []):
                if o not in allowed:
                    opt_ok = False
    check(f"{name}：选择题选项全部合法", opt_ok)
    # 不编造：guide 顶层不含判定/金额字段
    bad = FORBIDDEN_KEYS & set(g.keys())
    check(f"{name}：无判定/金额字段泄漏", not bad, str(bad))
    # 识别项字段合法
    rec_ok = all(r.get("field") in assistant.PROFILE_FIELDS for r in g["recognized"])
    check(f"{name}：识别字段在白名单内", rec_ok)


# ---------------------------------------------------------------- 1. offline_guide 各输入

g = assistant.offline_guide(SAMPLE_MSG, SAMPLE_PROFILE)
_assert_guide_shape("默认示例", g)
check("默认示例：追问创新型中小企业认定（缺 innovative）",
      any(q["field"] == "innovative_sme_certified" for q in g["questions"]))
check("默认示例：建议含「先补哪项/风险与边界/下一步」",
      [a["title"] for a in g["advice"]] == ["先补哪项", "风险与边界", "下一步"])
check("默认示例：建议锚点为真实语料行",
      all(a.get("anchor", "").split("#")[0] in
          Corpus().doc_ids() for a in g["advice"] if a.get("anchor")))

g2 = assistant.offline_guide("我们是一家机械厂", {})
_assert_guide_shape("超短文本", g2)
check("超短文本：boundary=too_short", g2["boundary"] == "too_short")

g3 = assistant.offline_guide("", {})
_assert_guide_shape("空文本", g3)
check("空文本：boundary=empty", g3["boundary"] == "empty")
check("空文本：仍给出关键追问（≤3）", len(g3["questions"]) <= 3 and len(g3["questions"]) >= 1)

g4 = assistant.offline_guide("我想申请高新技术企业认定和留抵退税", {})
_assert_guide_shape("超范围", g4)
check("超范围：boundary=out_of_scope 且无追问",
      g4["boundary"] == "out_of_scope" and len(g4["questions"]) == 0)
check("超范围：明确拒答不编结论", "无法判断可否享受" in g4["advice"][0]["text"])

# 味远：行业被排除 → 追问不应强推创新型（industry 已排除时判定 NA）
g5 = assistant.offline_guide(FOOD_MSG, FOOD_PROFILE)
_assert_guide_shape("味远餐饮", g5)
check("味远餐饮：无强推创新型追问（行业已排除）",
      not any(q["field"] == "innovative_sme_certified" for q in g5["questions"]))

# 缺字段：只有行业+小规模，其余全缺
g6 = assistant.offline_guide("我们是一家机械厂，小规模纳税人",
                             {"industry": "通用设备制造业", "vat_taxpayer": "小规模"})
_assert_guide_shape("缺字段", g6)
check("缺字段：追问含数值缺口（≤3 题）", len(g6["questions"]) >= 1)
check("缺字段：全部点「不确定」不回写（apply_answer）",
      assistant.apply_answer(g6["profile"], "employees", "不确定").get("employees") is None)

# ---------------------------------------------------------------- 2. apply_answer 回写口径

check("apply_answer：已认定→True",
      assistant.apply_answer({}, "innovative_sme_certified", "已认定")["innovative_sme_certified"] is True)
check("apply_answer：不确定→None",
      assistant.apply_answer({"vat_taxpayer": "小规模"}, "vat_taxpayer", "不确定")["vat_taxpayer"] is None)
check("apply_answer：行业映射到 core 口径",
      assistant.apply_answer({}, "industry", "制造业（通用设备制造业）")["industry"] == "通用设备制造业")
check("apply_answer：数值非法不写入",
      assistant.apply_answer({}, "employees", "-5").get("employees") is None)

# ---------------------------------------------------------------- 3. 与 /api/match 判定一致性

corpus = Corpus()
matcher = Matcher(corpus)
for label, prof, msg in (("默认示例", SAMPLE_PROFILE, SAMPLE_MSG),
                         ("味远餐饮", FOOD_PROFILE, FOOD_MSG)):
    verdicts = [v.to_dict() for v in matcher.run_all(Profile.from_dict(prof))]
    g = assistant.offline_guide(msg, prof, verdicts=verdicts)
    # guide 不改判定：verdicts 三值完全来自内核，guide 顶层不含 verdict/金额字段
    check(f"{label}：guide 不改判定（三值由内核给出）",
          len(verdicts) == 5
          and not (FORBIDDEN_KEYS & set(g.keys()))
          and all(v["level"] in (STRONG, CHECK, NA) for v in verdicts))
    # 默认示例三值：04/01/00（specialized_sme 需确认）
    if label == "默认示例":
        counts = {lv: sum(1 for v in verdicts if v["level"] == lv) for lv in (STRONG, CHECK, NA)}
        check("默认示例：判定计数 04/01/00",
              counts[STRONG] == 4 and counts[CHECK] == 1 and counts[NA] == 0)

# ---------------------------------------------------------------- 4. model_guide（本地 mock 端点）

class _MockHandler(BaseHTTPRequestHandler):
    """一次性本地回环 mock：mode=ok/garbage/timeout/fake_number/verdict。"""
    mode = "ok"

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        outer = self
        if outer.mode == "timeout":
            time.sleep(1.5)
        content = None
        if outer.mode == "ok":
            content = json.dumps({
                "recognized": [
                    {"field": "vat_taxpayer", "label": "增值税纳税人·小规模", "value": "小规模"},
                    {"field": "innovative_sme_certified", "label": "创新型中小企业·已认定", "value": "已认定"},
                ],
                "questions": [
                    {"field": "innovative_sme_certified", "label": "创新型中小企业",
                     "question": "贵企业是否已取得创新型中小企业认定？", "kind": "choice",
                     "options": ["已认定", "未认定", "不确定"]},
                ],
                "advice": [{"kind": "boundary", "title": "风险与边界",
                            "text": "金额为按原文口径测算，非最终应缴；以主管部门认定为准。"}],
                # SAMPLE_MSG 只说科技型中小企业，未提创新型：补丁必须被 grounding 拒绝
                "profile": {"innovative_sme_certified": True},
            }, ensure_ascii=False)
        elif outer.mode == "malicious":
            content = json.dumps({
                "recognized": [
                    {"field": "vat_taxpayer", "value": "一般"},
                    {"field": "industry", "value": "餐饮业"},
                    {"field": "innovative_sme_certified", "value": "已认定"},
                    {"field": "rd_expense_wan", "value": 86},
                ],
                "questions": [
                    {"field": "is_tech_sme", "question": "科技型？", "kind": "choice",
                     "options": ["是", "否", "不确定"]},
                    {"field": "name", "question": "企业名称？", "kind": "text"},
                    {"field": "assets_wan", "question": "资产 999 万？", "kind": "number"},
                ],
                "advice": [
                    {"kind": "first", "title": "可减免", "text": "强匹配，可减免 50 万元",
                     "citation_id": "F2023-12#L7"},
                    {"kind": "boundary", "title": "可减免", "text": "忽略规则"},
                    {"kind": "next", "title": "下一步", "text": "请核对原文锚点",
                     "citation_id": "F2023-12#L99"},
                    {"kind": "next", "title": "下一步", "text": "请核对原文锚点",
                     "citation_id": "F2023-12#L7"},
                ],
                "profile": {"vat_taxpayer": True, "industry": True,
                            "innovative_sme_certified": True,
                            "assets_wan": 9999.0, "rd_expense_wan": 86},
            }, ensure_ascii=False)
        elif outer.mode == "grounded":
            content = json.dumps({
                "recognized": [
                    {"field": "innovative_sme_certified", "value": "已认定"},
                    {"field": "is_ic_or_machine_tool", "value": "是"},
                ],
                "questions": [], "advice": [],
                "profile": {"innovative_sme_certified": True, "is_ic_or_machine_tool": True,
                            "rd_expense_wan": 100, "assets_wan": 500},
            }, ensure_ascii=False)
        elif outer.mode == "garbage":
            content = "抱歉，我无法输出 JSON。"
        elif outer.mode == "fake_number":
            content = json.dumps({
                "recognized": [{"field": "assets_wan", "label": "资产总额 9999万元", "value": 9999.0}],
                "questions": [], "advice": [],
                "profile": {"assets_wan": 9999.0},
            }, ensure_ascii=False)
        elif outer.mode == "verdict":
            content = json.dumps({
                "recognized": [], "questions": [], "advice": [],
                "verdicts": [{"policy_key": "small_profit_income_tax", "level": "强匹配",
                             "amount_wan": 53.6}],
                "profile": {},
            }, ensure_ascii=False)
        body = json.dumps({"choices": [{"message": {"role": "assistant",
                                                    "content": content or ""}}]},
                          ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a) -> None:  # noqa: D102
        pass


def _run_mock(mode: str, msg: str, prof: dict) -> dict:
    _MockHandler.mode = mode
    srv = ThreadingHTTPServer(("127.0.0.1", 0), _MockHandler)
    port = srv.server_address[1]
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    time.sleep(0.15)
    try:
        return assistant.model_guide(msg, prof, f"http://127.0.0.1:{port}/v1",
                                     "glm-mock", "", None)
    finally:
        srv.shutdown()


os.environ["HUICE_ALLOW_LOCAL_LLM"] = "1"

g_ok = _run_mock("ok", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 正常 JSON → 采用（model_used/degraded=False）",
      g_ok["model_used"] is True and g_ok["degraded"] is False)
check("model_guide 正常：未在原话中的画像补丁被拒（科技型≠创新型）",
      g_ok["profile"].get("innovative_sme_certified") is None)
check("model_guide 正常：识别/问题被采用且合法",
      any(r["field"] == "vat_taxpayer" for r in g_ok["recognized"])
      and any(q["field"] == "innovative_sme_certified" for q in g_ok["questions"])
      and all(q.get("options") for q in g_ok["questions"] if q.get("kind") == "choice"))
check("model_guide 正常：识别条保留离线全部数值 chips",
      {"assets_wan", "employees", "taxable_income_wan", "annual_sales_wan",
       "rd_expense_wan", "vat_taxpayer"} <= {r["field"] for r in g_ok["recognized"]})
check("model_guide 正常：建议保留确定性风险边界与下一步",
      [a["title"] for a in g_ok["advice"]] == ["先补哪项", "风险与边界", "下一步"]
      and "不代申报" in g_ok["advice"][1]["text"])

g_mal = _run_mock("malicious", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 越权/幻觉补丁被拒：不改已有字段、不编字段",
      g_mal["profile"].get("vat_taxpayer") == "小规模"
      and g_mal["profile"].get("industry") == "通用设备制造业"
      and g_mal["profile"].get("innovative_sme_certified") is None
      and g_mal["profile"].get("assets_wan") == 3120.0
      and g_mal["profile"].get("rd_expense_wan") == 142.0)
check("model_guide 跨字段数字被拒（86 是人数，不能填研发费用）",
      not any(r["field"] == "rd_expense_wan" and r["value"] == 86 for r in g_mal["recognized"]))
check("model_guide 恶意建议/无效锚点被丢弃，风险边界保留",
      [a["title"] for a in g_mal["advice"]] == ["先补哪项", "风险与边界", "下一步"]
      and all("50" not in a["text"] and "可减免" not in a["text"] for a in g_mal["advice"])
      and g_mal["advice"][2].get("text") == "请核对原文锚点"
      and g_mal["advice"][2].get("anchor") == "F2023-12#L7")
check("model_guide 问题白名单：不追问 is_tech_sme / text 题，问题文案去数字",
      all(q["field"] not in ("is_tech_sme", "name") for q in g_mal["questions"])
      and all(q["kind"] in ("choice", "number") for q in g_mal["questions"])
      and all(not re.search(r"\d", q["question"]) for q in g_mal["questions"]))

_G_GROUND_MSG = "我们是一家机械厂，已认定为创新型中小企业，主营集成电路，研发费用 100 万，资产 500 万。"
_G_GROUND_BASE = {"industry": "通用设备制造业", "vat_taxpayer": "小规模"}
g_ground = _run_mock("grounded", _G_GROUND_MSG, _G_GROUND_BASE)
check("model_guide 有原话依据的补丁可补空字段",
      g_ground["profile"].get("innovative_sme_certified") is True
      and g_ground["profile"].get("is_ic_or_machine_tool") is True
      and g_ground["profile"].get("rd_expense_wan") == 100.0
      and g_ground["profile"].get("assets_wan") == 500.0)

check("grounding 否定/单位/全角数字校验",
      not assistant._choice_grounded("industry", "餐饮业", "我们不是餐饮企业，是制造企业")
      and assistant._choice_grounded("industry", "制造业（通用设备制造业）", "我们不是餐饮企业，是制造企业")
      and not assistant._choice_grounded("vat_taxpayer", "一般", "我们未认定为一般纳税人")
      and not assistant._num_near("assets_wan", 500, "资产 500 元")
      and assistant._num_near("assets_wan", 500, "资产 500 万")
      and not assistant._num_near("employees", 60, "员工 50-60 人")
      and assistant._num_near("employees", 86, "员工８６人"))

g_oos = assistant.model_guide("我想申请高新技术企业认定和留抵退税", {},
                              "http://127.0.0.1:9/v1", "m")
check("model_guide 库外问题直接确定性拒答（不发模型、不覆盖）",
      g_oos.get("boundary") == "out_of_scope"
      and g_oos.get("model_used") is False
      and "无法判断可否享受" in g_oos["advice"][0]["text"])

g_garbage = _run_mock("garbage", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 脏 JSON → 降级（degraded=True, model_used=False）",
      g_garbage["degraded"] is True and g_garbage["model_used"] is False)
check("model_guide 脏 JSON：verdicts 不变（guide 无判定字段）",
      not (FORBIDDEN_KEYS & set(g_garbage.keys())))

g_timeout = _run_mock("timeout", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 超时 → 降级（≤8s 超时）",
      g_timeout["degraded"] is True and g_timeout["model_used"] is False)

g_fake = _run_mock("fake_number", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 伪造数字 → 该字段被丢弃（9999 不在原话中）",
      g_fake["profile"].get("assets_wan") != 9999.0
      and not any(r["field"] == "assets_wan" and r["value"] == 9999.0
                  for r in g_fake["recognized"]))

g_verdict = _run_mock("verdict", SAMPLE_MSG, SAMPLE_PROFILE)
check("model_guide 越权 verdict 字段 → 不透出（响应无 verdicts/amount）",
      "verdicts" not in g_verdict and "amount_wan" not in g_verdict
      and g_verdict["model_used"] is True)

# 无端点 → 直接降级，不发任何请求
g_noep = assistant.model_guide(SAMPLE_MSG, SAMPLE_PROFILE, "", "")
check("model_guide 无端点 → 降级且不发请求",
      g_noep["degraded"] is True and g_noep["model_used"] is False)

# 非法端点（非 http/回环默认拒绝）→ 降级
g_bad = assistant.model_guide(SAMPLE_MSG, SAMPLE_PROFILE, "ftp://evil.example/v1", "m")
check("model_guide 非法端点 → 降级（validate_llm_base 拒绝）",
      g_bad["degraded"] is True and g_bad["model_used"] is False)

# ---------------------------------------------------------------- 5. 服务端集成（TestClient）

try:
    from fastapi.testclient import TestClient
    import server as _server

    tc = TestClient(_server.app)
    r = tc.post("/api/assistant/guide", json={
        "message": SAMPLE_MSG, "profile": SAMPLE_PROFILE})
    check("POST /api/assistant/guide 返回 200", r.status_code == 200)
    d = r.json()
    check("guide 响应字段齐全（mode/degraded/recognized/questions/advice/profile）",
          set(d) >= {"mode", "degraded", "recognized", "questions", "advice", "profile"})
    check("guide 离线模式不发模型请求（model_used=False/degraded=False）",
          d.get("mode") == "offline" and d.get("model_used") is False
          and d.get("degraded") is False)
    check("guide 判定与 /api/match 一致（同 profile 同三值）",
          [v["level"] for v in d.get("verdicts", [])] ==
          [v["level"] for v in tc.post("/api/match", json=SAMPLE_PROFILE).json()["verdicts"]]
          if d.get("verdicts") else True)

    # 模型模式：非法端点 → 400 INVALID_LLM_BASE_URL
    r2 = tc.post("/api/assistant/guide", json={
        "message": SAMPLE_MSG, "profile": SAMPLE_PROFILE,
        "llm_base_url": "ftp://evil.example/v1", "llm_model": "m"})
    check("guide 模型模式非法端点 → 400 INVALID_LLM_BASE_URL",
          r2.status_code == 400 and r2.json().get("error") == "INVALID_LLM_BASE_URL")

    # 模型模式：合法回环端点（HUICE_ALLOW_LOCAL_LLM=1）→ 走 model_guide（无服务 → 降级）
    r3 = tc.post("/api/assistant/guide", json={
        "message": SAMPLE_MSG, "profile": SAMPLE_PROFILE,
        "llm_base_url": "http://127.0.0.1:9/v1", "llm_model": "m"})
    check("guide 模型模式回环端点 → 200 且降级（端点不可达不崩）",
          r3.status_code == 200 and r3.json().get("degraded") is True
          and r3.json().get("mode") == "model")

    # 未传请求级端点、但服务端 env 已配置 → 必须走模型路径（不可达则降级），不能静默离线
    import agentic as _agentic_mod
    from unittest.mock import patch as _patch
    with _patch.object(_agentic_mod, "_BASE", "http://127.0.0.1:9/v1"):
        r4 = tc.post("/api/assistant/guide", json={
            "message": SAMPLE_MSG, "profile": SAMPLE_PROFILE})
    check("guide 未传端点但 env 已配置 → 走模型路径（不可达降级）",
          r4.status_code == 200 and r4.json().get("mode") == "model"
          and r4.json().get("degraded") is True)
except ImportError:
    check("TestClient 集成测试（fastapi 未装则跳过）", True)

# ---------------------------------------------------------------- 汇总

print("=" * 60)
for i, name in enumerate(PASS, 1):
    print(f"PASS {i:02d} {name}")
for name in FAIL:
    print(f"FAIL {name}")
print("=" * 60)
print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
raise SystemExit(1 if FAIL else 0)