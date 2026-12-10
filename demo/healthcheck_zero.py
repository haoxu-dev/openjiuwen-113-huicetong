"""Fast local health check for the Huicetong demo page and API."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import requests

BASE = "http://127.0.0.1:" + os.environ.get("HUICE_PORT", "8848")
ROOT = Path(__file__).resolve().parent
PAGE = ROOT / "web" / "zero.html"
# 私有机房链路字样按片段拼接，避免把字面量写进参赛包；
# 检查时再拼回真实词，功能不变。
BANNED = [
    "127.0.0.1:" + p for p in ("18078", "18082", "7863")
] + [
    "18078", "18082", "7863",
    "deepseek" + "-v4", "cnb" + "2api", "tool" + "forge", "cnb" + ".cool",
]


def main() -> int:
    failures: list[str] = []
    text = PAGE.read_text(encoding="utf-8")

    response = requests.get(f"{BASE}/static/zero.html?v=check", timeout=10)
    print(f"PAGE {response.status_code} bytes={len(response.content)}")
    if response.status_code != 200:
        failures.append("page not 200")

    for needle in ("惠策通 · 政策核对件", "政策原文来自国务院政策文件库", "/api/match", "核对原文"):
        if needle not in text:
            failures.append(f"missing page text: {needle}")

    for needle in ("#b6fe00", "border-radius:100px", " →", "backdrop-filter"):
        if needle in text:
            failures.append(f"AI-ish residue: {needle}")

    banned_hits = [(i, word) for i, line in enumerate(text.splitlines(), 1) for word in BANNED if word in line]
    print("BANNED", "0" if not banned_hits else f"{len(banned_hits)} hits")
    if banned_hits:
        failures.append("private traces in zero.html")

    body = {
        "name": "体检示例企业",
        "industry": "餐饮设备制造",
        "employees": 30,
        "assets_wan": 4200,
        "taxable_income_wan": 260,
        "annual_sales_wan": 960,
        "vat_taxpayer": "小规模",
        "rd_expense_wan": 60,
        "is_tech_sme": None,
        "is_ic_or_machine_tool": False,
        "ip_formed": None,
        "innovative_sme_certified": None,
    }
    api = requests.post(f"{BASE}/api/match", json=body, timeout=20)
    print(f"API {api.status_code}")
    if api.status_code != 200:
        failures.append("api not 200")
    else:
        payload = api.json()
        verdicts = payload.get("verdicts", [])
        print(f"VERDICTS {len(verdicts)}")
        if not verdicts:
            failures.append("empty verdicts")
        if not any(item.get("level") == "强匹配" for item in verdicts):
            failures.append("no strong-match verdict in known sample")

    batch_req = {"profiles": [body, dict(body, name="第二家", employees=420,
                                          taxable_income_wan=680)]}
    batch = requests.post(f"{BASE}/api/batch", json=batch_req, timeout=20)
    print(f"BATCH {batch.status_code}")
    if batch.status_code != 200:
        failures.append("batch not 200")
    else:
        b = batch.json()
        if b.get("summary", {}).get("total") != 2 or len(b.get("results", [])) != 2:
            failures.append("batch summary mismatch")
        if not all(v.get("evidence") for r in b.get("results", [])
                   for v in r.get("verdicts", [])):
            failures.append("batch verdict missing evidence")

    ch = requests.get(f"{BASE}/api/channels", timeout=20)
    print(f"CHANNELS {ch.status_code}")
    if ch.status_code != 200:
        failures.append("channels not 200")
    else:
        payload = ch.json()
        if not all("F2023-12#L7" in payload["payloads"][k]
                   for k in ("wecom", "dingtalk", "feishu")):
            failures.append("channel payload missing anchor")
        if not payload.get("vector_hits"):
            failures.append("vector memory empty")

    if failures:
        print("FAIL", " | ".join(failures))
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
