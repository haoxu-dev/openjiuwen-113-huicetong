# -*- coding: utf-8 -*-
"""Playwright 抽查：前端 parseBrief vs 后端 chat.parse_profile（只读，不重启服务）。

两条路径：
  A) 离线对比：从 web/index.html 提取 parseBrief 源码，在 Playwright 页面上下文里
     对 15 例 text 用例求值，与后端 chat.parse_profile 逐字段对比，记录分歧。
  B) 在线抽查：对运行中的本地服务（默认 127.0.0.1:8849，只读 POST /api/chat）
     抽 3 例超范围问句，记录实际 intent 与是否含边界说明。

输出 JSON 到 stdout（由调用方并入评测报告附注）。
运行：python demo/evaluation/playwright_spotcheck.py [--base-url URL]
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEMO = HERE.parent
REPO = DEMO.parent
sys.path.insert(0, str(DEMO))

FIELDS = ["employees", "assets_wan", "annual_sales_wan", "taxable_income_wan",
          "rd_expense_wan", "vat_taxpayer", "is_tech_sme", "is_ic_or_machine_tool",
          "ip_formed", "innovative_sme_certified", "industry", "name"]

OUT_OF_SCOPE_SAMPLE = [
    "我们想申请高新技术企业认定，能享受什么优惠？",
    "我们公司增值税有留抵税额，怎么办理留抵退税？",
    "今年稳岗返还政策我们企业能申请吗？需要什么材料？",
]


def extract_parse_brief(html: str) -> str:
    """从 index.html 提取 parseBrief 函数源码（含其依赖的 firstNum）。"""
    m = re.search(r"function firstNum\(s, *re\)\{.*?\n  \}", html, re.S)
    first_num = m.group(0) if m else ""
    m2 = re.search(r"function parseBrief\(text\)\{.*?\n  \}", html, re.S)
    if not m2:
        raise RuntimeError("index.html 中未找到 parseBrief")
    return first_num + "\n" + m2.group(0)


def load_text_cases() -> list[dict]:
    rows = []
    for ln in (HERE / "cases_v1.jsonl").read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r["input_type"] == "text":
                rows.append(r)
    return rows


def compare_offline(page, cases: list[dict]) -> dict:
    """A) 离线对比 parseBrief vs parse_profile。"""
    from chat import parse_profile
    html = (REPO / "demo" / "web" / "index.html").read_text(encoding="utf-8")
    src = extract_parse_brief(html)
    page.evaluate("() => { window.__parse = (t) => { " + src +
                  "\n return parseBrief(t); }; }")
    diffs = []
    agree = 0
    total = 0
    for c in cases:
        text = c["text"]
        js = page.evaluate("t => window.__parse(t)", text)
        py, _ = parse_profile(text, {})
        for f in FIELDS:
            total += 1
            want = c["expected"]["fields"].get(f, "__ABSENT__")
            jv = js.get(f, None)
            pv = py.get(f, None)
            # 数值归一：前端可能给 int/float，后端统一 float
            def norm(v):
                if isinstance(v, (int, float)):
                    return float(v)
                return v
            jn, pn = norm(jv), norm(pv)
            if jn == pn:
                agree += 1
            else:
                diffs.append({"case_id": c["case_id"], "field": f,
                             "js": jv, "py": pv,
                             "expected_label": want if want != "__ABSENT__" else "(未列)"})
    return {"fields_compared": total, "agree": agree,
            "agree_rate": round(100.0 * agree / total, 2) if total else None,
            "diffs": diffs}


def probe_live(base_url: str) -> dict:
    """B) 在线抽查运行中服务的 /api/chat 超范围拒答行为（只读）。"""
    import urllib.request
    results = []
    for q in OUT_OF_SCOPE_SAMPLE:
        body = json.dumps({"message": q}).encode("utf-8")
        req = urllib.request.Request(
            base_url.rstrip("/") + "/api/chat", data=body,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                d = json.loads(resp.read().decode("utf-8"))
            ans = d.get("answer", "")
            results.append({
                "question": q,
                "intent": d.get("intent"),
                "mentions_9docs": "9 份" in ans,
                "mentions_5policies": "5 条" in ans,
                "says_cannot_judge": "无法判断" in ans,
                "cards_empty": not d.get("cards"),
            })
        except Exception as e:  # noqa: BLE001
            results.append({"question": q, "error": repr(e)[:120]})
    refused = sum(1 for r in results if r.get("intent") == "out_of_scope")
    return {"probed": len(results), "refused_as_out_of_scope": refused,
            "note": "运行中服务若为改动前启动，可能仍按旧逻辑回答；如实记录",
            "results": results}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default="http://127.0.0.1:8849")
    ap.add_argument("--skip-live", action="store_true")
    args = ap.parse_args()

    from playwright.sync_api import sync_playwright
    cases = load_text_cases()
    out = {"generated_for": "cases_v1.jsonl text 15 例 + 超范围抽查 3 例"}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto("about:blank")
        out["offline_parse_compare"] = compare_offline(page, cases)
        browser.close()
    if not args.skip_live:
        out["live_chat_probe"] = probe_live(args.base_url)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())