# -*- coding: utf-8 -*-
"""模型辅助隐私最小化自测（纯标准库，本地 mock HTTP 端点，不联网）

用本地回环 mock 端点捕获发往模型的请求体，调用 assistant.model_guide，断言：
  - 请求体不出现企业名称原串、手机号、18 位统一社会信用代码，也不出现 "name" 字段；
  - 出现三个脱敏占位符（企业名/手机号/信用代码），必要非敏感字段（industry/employees）仍在；
  - 模型返回后本地 profile["name"] 仍保留（模型不改变本地画像）；
  - 没有隐私字段泄漏进响应/建议。

运行：python demo/evaluation/selftest_model_privacy.py（cd 仓库根或任意目录均可）
退出码：全部 PASS → 0；任一 FAIL → 1。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent          # demo/evaluation
DEMO = HERE.parent                    # demo
REPO = DEMO.parent                   # 仓库根
sys.path.insert(0, str(DEMO))

os.environ.setdefault("HUICE_ALLOW_LOCAL_LLM", "1")

import assistant  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if not cond and detail:
        name += f" [{detail}]"
    (PASS if cond else FAIL).append(name)


# ---------------------------------------------------------------- 测试数据

COMPANY = "常州阿尔法精密机械有限公司"
PHONE = "13812345678"
# 18 位统一社会信用代码（数字+大写字母，避开 I/O/S/Z/V 等易混字符）
CREDIT = "91320412MA1XJKL9XY"

MSG = (f"我们叫{COMPANY}，电话{PHONE}，统一社会信用代码{CREDIT}，"
       "通用设备制造业，86 人，资产 3120 万，年销售额 96 万，"
       "应纳税所得额 268 万，增值税是小规模纳税人，去年研发费用 142 万且未形成"
       "无形资产，已经认定为科技型中小企业。")

PROFILE = {
    "name": COMPANY, "industry": "通用设备制造业",
    "employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0,
    "annual_sales_wan": 96.0, "vat_taxpayer": "小规模", "rd_expense_wan": 142.0,
    "is_tech_sme": True, "is_ic_or_machine_tool": False, "ip_formed": False,
    "innovative_sme_certified": None,
}

# 捕获的请求体（原始 bytes 解码后的 dict + 原文）
CAPTURED: dict = {}


class _MockHandler(BaseHTTPRequestHandler):
    """本地回环 mock：捕获请求体，返回合法 JSON（recognized/questions/advice 均空，
    避免 grounding 干扰，聚焦隐私断言）。"""

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8") if length else ""
        try:
            CAPTURED["body"] = json.loads(raw)
        except json.JSONDecodeError:
            CAPTURED["body"] = None
        CAPTURED["raw"] = raw
        content = json.dumps({
            "recognized": [], "questions": [], "advice": [], "profile": {},
        }, ensure_ascii=False)
        body = json.dumps({"choices": [{"message": {"role": "assistant",
                                                    "content": content}}]},
                          ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a) -> None:  # noqa: D102
        pass


def _run_mock(msg: str, prof: dict) -> dict:
    CAPTURED.clear()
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

result = _run_mock(MSG, PROFILE)

# 请求体原文（messages 拼成的整段文本，用于子串断言）
raw = CAPTURED.get("raw") or ""
body = CAPTURED.get("body") or {}

# 从结构化请求体取 user content（避免在转义后的原文里做括号配对）
user_content = ""
if isinstance(body, dict):
    for m in body.get("messages", []):
        if m.get("role") == "user":
            user_content = m.get("content") or ""
            break

# ---------------------------------------------------------------- 1. 请求体不含隐私原串
check("请求体已捕获（mock 收到请求）", bool(raw), "raw empty")
check("请求体不出现企业名称原串", COMPANY not in raw,
      "company name leaked in request body")
check("请求体不出现手机号", PHONE not in raw, "phone leaked")
check("请求体不出现 18 位统一社会信用代码", CREDIT not in raw, "credit code leaked")

# ---------------------------------------------------------------- 2. 画像 JSON 不含 name 字段
# 从 user content 里找「当前已知画像：」后的 JSON（此处已是解码后的明文）
profile_json = None
m_idx = user_content.find("当前已知画像：")
if m_idx >= 0:
    seg = user_content[m_idx + len("当前已知画像："):]
    start = seg.find("{")
    if start >= 0:
        depth = 0
        for i in range(start, len(seg)):
            if seg[i] == "{":
                depth += 1
            elif seg[i] == "}":
                depth -= 1
                if depth == 0:
                    profile_json = seg[start:i + 1]
                    break
check("请求体含「当前已知画像：」段", profile_json is not None, "profile json not found")
if profile_json:
    try:
        pj = json.loads(profile_json)
        name_field_ok = "name" not in pj
        unknown_ok = set(pj) <= set(assistant.LLM_PROFILE_FIELDS)
    except json.JSONDecodeError:
        pj = {}
        name_field_ok = unknown_ok = False
    check("画像 JSON 不含 \"name\" 字段", name_field_ok,
          f"keys={list(pj)}")
    check("画像 JSON 字段全在 LLM_PROFILE_FIELDS 白名单内", unknown_ok,
          f"extra={set(pj) - set(assistant.LLM_PROFILE_FIELDS)}")
    # 必要非敏感字段仍在
    check("画像 JSON 保留 industry", pj.get("industry") == "通用设备制造业",
          f"industry={pj.get('industry')!r}")
    check("画像 JSON 保留 employees", pj.get("employees") == 86,
          f"employees={pj.get('employees')!r}")
else:
    check("画像 JSON 保留 industry", False, "no profile json")
    check("画像 JSON 保留 employees", False, "no profile json")

# ---------------------------------------------------------------- 3. 三个脱敏占位符出现
check("请求体出现 [企业名称已隐去]", "[企业名称已隐去]" in raw, "company mask missing")
check("请求体出现 [手机号已隐去]", "[手机号已隐去]" in raw, "phone mask missing")
check("请求体出现 [统一社会信用代码已隐去]", "[统一社会信用代码已隐去]" in raw,
      "credit mask missing")

# ---------------------------------------------------------------- 4. 本地 profile.name 保留
check("model_guide 返回 dict", isinstance(result, dict))
local_name = (result.get("profile") or {}).get("name")
check("模型返回后本地 profile[\"name\"] 仍保留（不被模型改写/丢失）",
      local_name == COMPANY, f"local name={local_name!r}")

# ---------------------------------------------------------------- 5. 模型返回内容无隐私泄漏
# 注意：本地 result 保留企业名是预期（_recognize 确定性识别 + profile.name 本地保留），
# 这里断言的是「发往模型的内容」与「模型回传被采用的建议」不含隐私原串。
check("发往模型的 user 内容不含企业名称原串", COMPANY not in user_content,
      "company leaked to model content")
check("发往模型的 user 内容不含手机号", PHONE not in user_content, "phone leaked to model")
check("发往模型的 user 内容不含统一社会信用代码", CREDIT not in user_content,
      "credit leaked to model")
# 建议文本（模型润色槽位）不泄漏隐私
advice_blob = json.dumps(result.get("advice", []), ensure_ascii=False)
check("建议文本不含隐私原串", COMPANY not in advice_blob and PHONE not in advice_blob
      and CREDIT not in advice_blob, "privacy leaked in advice")

# 2 字泛词（如“公司/科技”）不触发过度替换；2 字真实简称（如“华为”）仍脱敏
m_short = assistant._mask_sensitive("本公司符合小型微利条件", "公司")
check("短泛词不触发企业名过度脱敏", m_short == "本公司符合小型微利条件", m_short)
m_two = assistant._mask_sensitive("华为公司符合小型微利条件", "华为")
check("2字真实简称仍被脱敏（华为）", m_two.startswith("[企业名称已隐去]公司"),
      m_two)

# ---------------------------------------------------------------- 汇总
print(f"PASS: {len(PASS)}  FAIL: {len(FAIL)}")
for n in PASS:
    print(f"  PASS  {n}")
for n in FAIL:
    print(f"  FAIL  {n}")
check_total = len(PASS) + len(FAIL)
if check_total < 6:
    print(f"  FAIL  断言数量不足 6（当前 {check_total}）")
    FAIL.append("断言数量不足 6")
sys.exit(1 if FAIL else 0)