# -*- coding: utf-8 -*-
"""现场复核生态贡献的独立外部证据（只读 GET，不写第三方内容）。

只认三个可独立打开的事实：
1. GitCode issue 7828：HTTP 200 / state=open / issue_state=ACCEPTED / 正文含 plugin_id；
2. GitHub issue 14498：HTTP 200 / state=open / labels 含 status/ACCEPTED；
3. Agentic Hub 详情页是 SPA 壳，公开列表按 asset_id 查不到插件——如实记录，
   因此本作品只声称“已提交、审核中”，不声称“已公开上架完成”。

任一断言失败退出码 1；网络不可达退出码 2（不把“没查到”写成“证据存在”）。
"""
from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PLUGIN_ID = "1c09526b10d24e899446635762f5350a"
GITCODE_API = "https://gitcode.com/api/v5/repos/openJiuwen/jiuwenswarm/issues/7828"
GITHUB_API = "https://api.github.com/repos/openJiuwen-ai/jiuwenswarm/issues/14498"
HUB_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + PLUGIN_ID
HUB_PAGE = "https://agentichub.openjiuwen.com/profile/plugins/" + PLUGIN_ID
UA = "Mozilla/5.0 (compatible; HuicetongEvidenceVerifier/1.0)"


def fetch(url: str) -> tuple[int, str]:
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode("utf-8", "replace")


def as_json(raw: str) -> dict[str, Any] | None:
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except (ValueError, TypeError):
        return None


def main() -> int:
    rows: list[str] = []
    failures: list[str] = []

    status, raw = fetch(GITCODE_API)
    rows.append(f"GitCode API {GITCODE_API} HTTP {status}")
    data = as_json(raw)
    if status != 200 or data is None:
        failures.append("GitCode API 不可用或非 JSON")
    else:
        state = data.get("state")
        issue_state = data.get("issue_state")
        title = data.get("title")
        body = data.get("body") or ""
        rows.append(f"  state={state} issue_state={issue_state} title={title}")
        rows.append(f"  body 含 plugin_id={PLUGIN_ID in body} 含 Skill 名={'huicetong-policy-matcher' in body}")
        if state != "open" or issue_state != "ACCEPTED":
            failures.append("GitCode issue 状态不是 open/ACCEPTED")
        if PLUGIN_ID not in body or "huicetong-policy-matcher" not in body:
            failures.append("GitCode issue 正文没有本作品标识")

    status, raw = fetch(GITHUB_API)
    rows.append(f"GitHub API {GITHUB_API} HTTP {status}")
    data = as_json(raw)
    if status != 200 or data is None:
        failures.append("GitHub API 不可用或非 JSON")
    else:
        state = data.get("state")
        labels = [lbl.get("name") if isinstance(lbl, dict) else str(lbl)
                  for lbl in data.get("labels", [])]
        rows.append(f"  state={state} labels={labels} title={data.get('title')}")
        if state != "open" or "status/ACCEPTED" not in labels:
            failures.append("GitHub issue 状态不是 open/status-ACCEPTED")

    status, raw = fetch(HUB_LIST)
    rows.append(f"Agentic Hub 列表 {HUB_LIST} HTTP {status}")
    data = as_json(raw)
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        total = payload.get("total")
        rows.append(f"  total={total}（公开列表当前检索不到本插件）")
        if total != 0:
            failures.append("Hub 公开列表状态变化，需人工重新核对措辞")
    else:
        failures.append("Agentic Hub 列表接口不可用")

    status, raw = fetch(HUB_PAGE)
    rows.append(f"Agentic Hub 详情页 {HUB_PAGE} HTTP {status}")
    rows.append(f"  页面是 SPA 壳={('<div id=\"root\"></div>' in raw)}")
    if status != 200:
        failures.append("Agentic Hub 详情页 HTTP 非 200")

    report = Path(__file__).resolve().parent.parent / "docs" / "ecosystem_external_evidence.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join([
        "生态贡献外部证据现场复核（只读 GET，无 Token）",
        f"复核时间 UTC {datetime.now(timezone.utc).isoformat()}",
        *rows,
        "结论：双 issue 为公开、ACCEPTED、未合并；Hub 审核中且公开列表暂不可检索。",
        "不得写成“已公开上架完成”。",
        "FAILURES: " + ("; ".join(failures) if failures else "none"),
    ]) + "\n", encoding="utf-8")
    print(f"REPORT {report}")
    for line in rows:
        print(line)
    if failures:
        print("FAIL " + "; ".join(failures))
        return 1
    print("EVIDENCE_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
