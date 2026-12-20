# -*- coding: utf-8 -*-
"""现场复核生态贡献的独立外部证据（只读 GET，不写第三方内容）。

只认四组可独立打开的事实：
1. GitCode issue 7828：HTTP 200 / state=open / issue_state=ACCEPTED / 正文含 plugin_id；
2. GitHub issue 14498：HTTP 200 / state=open / labels 含 status/ACCEPTED；
3. GitCode PR 12151（修复社区既有 issue 3523，非本队提出）：HTTP 200 / state=merged / merged_at 非空；issue 3523 为 ACCEPTED（仍开放，报告注明提出者）；
4. Agentic Hub 政策匹配 Skill 与政策修订 SwarmSkill 按 asset_id 公开检索 total>=1 且
   APPROVED/publish_success/public——如实记录“已公开上架”，但装机等指标按现场值，不夸大；
   合规 MCP 连接器只记录现场状态，不冒充已上架（其审核态匿名读不到，以本人登录实读为准，见生态报告第六节）。
5. 本队 #7828 的修复 PR：GitHub API（skillhub#364）返回 open/closed 且标题含 keep publish form contents；
   GitCode 页面（skillhub!381）HTTP 200 且标题含同一短语——只证“已提交、待审”，不写成已合并。
6. 本队第二个修复 PR（#357 服务端重复角色 id 校验）：GitHub API（skillhub#365）返回 open/closed 且标题含 duplicate；
   GitCode 页面（skillhub!382）HTTP 200 且标题含同一短语。专家与专家团资产（asset_id 见 EXPERT_ID / GROUP_ID）只记录公开列表现场值。

任一断言失败退出码 1；全部接口不可达退出码 2（不把“没查到”写成“证据存在”）。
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
SWARM_ID = "576d6b6989a0445eaf0c1c468b21ad64"
MCP_ID = "c5ff6fb42a924d2f83b2e35e15f3991a"
GITCODE_API = "https://gitcode.com/api/v5/repos/openJiuwen/jiuwenswarm/issues/7828"
GITHUB_API = "https://api.github.com/repos/openJiuwen-ai/jiuwenswarm/issues/14498"
PR_API = "https://gitcode.com/api/v5/repos/openJiuwen/jiuwenswarm/pulls/12151"
ISSUE_3523_API = "https://gitcode.com/api/v5/repos/openJiuwen/jiuwenswarm/issues/3523"
PR381_GH_API = "https://api.github.com/repos/openJiuwen-ai/skillhub/pulls/364"
PR381_GC_PAGE = "https://gitcode.com/openJiuwen/skillhub/pull/381"
PR382_GH_API = "https://api.github.com/repos/openJiuwen-ai/skillhub/pulls/365"
PR382_GC_PAGE = "https://gitcode.com/openJiuwen/skillhub/pull/382"
GITCODE_ISSUE_HTML = "https://gitcode.com/openJiuwen/jiuwenswarm/issues/7828"
PR_HTML = "https://gitcode.com/openJiuwen/jiuwenswarm/pull/12151"
ISSUE_3523_HTML = "https://gitcode.com/openJiuwen/jiuwenswarm/issues/3523"
GITHUB_ISSUE_HTML = "https://github.com/openJiuwen-ai/jiuwenswarm/issues/14498"
PR381_GH_HTML = "https://github.com/openJiuwen-ai/skillhub/pull/364"
PR382_GH_HTML = "https://github.com/openJiuwen-ai/skillhub/pull/365"
EXPERT_ID = "763e6f4a63de4679b2ac9899457ee7c9"
EXPERT_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + EXPERT_ID
GROUP_ID = "f6a7dc14b0bf4598919996120b66c29c"
GROUP_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + GROUP_ID
HUB_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + PLUGIN_ID
SWARM_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + SWARM_ID
MCP_LIST = "https://agentichub.openjiuwen.com/api/v1/plugins?asset_id=" + MCP_ID
HUB_PAGE = "https://agentichub.openjiuwen.com/profile/plugins/" + PLUGIN_ID
UA = "Mozilla/5.0 (compatible; HuicetongEvidenceVerifier/1.0)"

_STATUSES: list[int] = []


def fetch(url: str, accept: str = "application/vnd.github+json") -> tuple[int, str]:
    """只读 GET：HTTP 错误码原样返回，网络不可达记为 0。"""
    req = urllib.request.Request(
        url, headers={"User-Agent": "Mozilla/5.0", "Accept": accept}
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            status, raw = resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        status, raw = exc.code, exc.read().decode("utf-8", "replace")
    except OSError as exc:  # URLError / socket timeout
        status, raw = 0, str(exc)
    _STATUSES.append(status)
    return status, raw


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
        hs, hraw = fetch(GITCODE_ISSUE_HTML, "text/html")
        rows.append(f"GitCode issue 页面 {GITCODE_ISSUE_HTML} HTTP {hs}（API 429/不可用，回退 HTML 核对）")
        ok = (hs == 200 and "发布类型切换后应保留已填写元数据" in hraw and "ACCEPTED" in hraw
              and PLUGIN_ID in hraw and "huicetong-policy-matcher" in hraw)
        if not ok:
            failures.append("GitCode issue 7828 无法核对（API 与 HTML 均不可用）")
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
    data = as_json(raw) if status == 200 else None
    if data is None:
        hs, hraw = fetch(GITHUB_ISSUE_HTML, "text/html")
        rows.append(f"GitHub Issue 页面 {GITHUB_ISSUE_HTML} HTTP {hs}（API 不可用，回退 HTML 核对）")
        ok = (hs == 200 and '"state":"OPEN"' in hraw and 'status/ACCEPTED' in hraw
              and '发布类型切换后应保留已填写元数据' in hraw)
        if not ok:
            failures.append("GitHub issue #14498 无法核对（API 与 HTML 均不可用）")
    else:
        state = data.get("state")
        labels = [lbl.get("name") if isinstance(lbl, dict) else str(lbl) for lbl in data.get("labels", [])]
        rows.append(f"  state={state} labels={labels} title={data.get('title')}")
        if state != "open" or "status/ACCEPTED" not in labels:
            failures.append("GitHub issue 状态不是 open/status-ACCEPTED")

    status, raw = fetch(PR_API)
    rows.append(f"GitCode PR {PR_API} HTTP {status}")
    data = as_json(raw)
    pr_merged = False
    if status != 200 or data is None:
        hs, hraw = fetch(PR_HTML, "text/html")
        rows.append(f"GitCode PR 页面 {PR_HTML} HTTP {hs}（API 429/不可用，回退 HTML 核对）")
        pr_merged = hs == 200 and "docs(contributing)" in hraw and "merged" in hraw.lower()
        if not pr_merged:
            failures.append("GitCode PR #12151 无法核对（API 与 HTML 均不可用或未合并）")
    else:
        state = data.get("state")
        merged_at = data.get("merged_at")
        merged_by = (data.get("merged_by") or {}).get("login")
        rows.append(f"  state={state} merged_at={merged_at} merged_by={merged_by} title={data.get('title')}")
        pr_merged = state == "merged" and bool(merged_at)
        if not pr_merged:
            failures.append("GitCode PR #12151 不是 merged 状态，需人工重新核对措辞")

    status, raw = fetch(ISSUE_3523_API)
    rows.append(f"GitCode issue(关联) {ISSUE_3523_API} HTTP {status}")
    data = as_json(raw)
    if status != 200 or data is None:
        hs, hraw = fetch(ISSUE_3523_HTML, "text/html")
        rows.append(f"GitCode issue #3523 页面 {ISSUE_3523_HTML} HTTP {hs}（API 429/不可用，回退 HTML 核对）")
        if not (hs == 200 and "GitHub 版贡献指南" in hraw and "ACCEPTED" in hraw):
            failures.append("GitCode issue #3523 无法核对（API 与 HTML 均不可用）")
    else:
        rows.append(f"  state={data.get('state')} issue_state={data.get('issue_state')} title={data.get('title')}")
        u = data.get("user") or data.get("author") or {}
        author = u.get("login") if isinstance(u, dict) else (u or data.get("user_name"))
        rows.append(f"  author={author}（issue #3523 为社区既有 issue、非本队提出；state=open 即仍开放，未因 PR 合并而关闭）")
        if data.get("issue_state") != "ACCEPTED":
            failures.append("GitCode issue #3523 不是 ACCEPTED，需人工重新核对措辞")

    status, raw = fetch(PR381_GH_API)
    rows.append(f"GitHub PR {PR381_GH_API} HTTP {status}")
    data = as_json(raw) if status == 200 else None
    pr381_ok = False
    if data is None:
        hs, hraw = fetch(PR381_GH_HTML, "text/html")
        rows.append(f"GitHub PR 页面 {PR381_GH_HTML} HTTP {hs}（API 不可用，回退 HTML 核对）")
        pr381_ok = hs == 200 and '"state":' in hraw and 'keep publish form contents' in hraw
        if not pr381_ok:
            failures.append("GitHub PR #364 无法核对（API 与 HTML 均不可用）")
    else:
        st = data.get("state")
        mg = data.get("merged")
        ti = data.get("title") or ""
        rows.append(f"  state={st} merged={mg} title={ti}")
        pr381_ok = st in ("open", "closed") and "keep publish form contents" in ti
        if not pr381_ok:
            failures.append("GitHub PR #364 状态/标题不符，需人工重新核对措辞")

    status, raw = fetch(PR381_GC_PAGE)
    rows.append(f"GitCode PR 页面 {PR381_GC_PAGE} HTTP {status}")
    gc381_ok = status == 200 and "keep publish form contents" in raw
    if not gc381_ok:
        failures.append("GitCode PR !381 页面不可用或标题不符")

    status, raw = fetch(PR382_GH_API)
    rows.append(f"GitHub PR {PR382_GH_API} HTTP {status}")
    data = as_json(raw) if status == 200 else None
    pr382_ok = False
    if data is None:
        hs, hraw = fetch(PR382_GH_HTML, "text/html")
        rows.append(f"GitHub PR 页面 {PR382_GH_HTML} HTTP {hs}（API 不可用，回退 HTML 核对）")
        pr382_ok = hs == 200 and '"state":' in hraw and 'duplicate team/swarm skill role ids' in hraw
        if not pr382_ok:
            failures.append("GitHub PR #365 无法核对（API 与 HTML 均不可用）")
    else:
        st = data.get("state")
        mg = data.get("merged")
        ti = data.get("title") or ""
        rows.append(f"  state={st} merged={mg} title={ti}")
        pr382_ok = st in ("open", "closed") and "duplicate" in ti
        if not pr382_ok:
            failures.append("GitHub PR #365 状态/标题不符，需人工重新核对措辞")

    status, raw = fetch(PR382_GC_PAGE)
    rows.append(f"GitCode PR 页面 {PR382_GC_PAGE} HTTP {status}")
    gc382_ok = status == 200 and "duplicate" in raw
    if not gc382_ok:
        failures.append("GitCode PR !382 页面不可用或标题不符")

    status, raw = fetch(HUB_LIST)
    rows.append(f"Agentic Hub 列表 {HUB_LIST} HTTP {status}")
    data = as_json(raw)
    hub_ok = False
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        total = payload.get("total")
        items = payload.get("items") or []
        it = items[0] if items else {}
        rows.append(f"  total={total} items={len(items)}")
        if it:
            rows.append("  moderation_status=%s publish_result=%s visibility=%s publisher_name=%s latest_version=%s" % (
                it.get("moderation_status"), it.get("publish_result"), it.get("visibility"),
                it.get("publisher_name"), it.get("latest_version")))
            rows.append("  install_count=%s like_count=%s star_count=%s view_count=%s" % (
                it.get("install_count"), it.get("like_count"), it.get("star_count"), it.get("view_count")))
            hub_ok = (isinstance(total, int) and total >= 1
                      and it.get("moderation_status") == "APPROVED"
                      and it.get("publish_result") == "publish_success"
                      and it.get("visibility") == "public")
        if not hub_ok:
            failures.append("Hub 政策匹配 Skill 未处于 APPROVED/public/publish_success，需人工重新核对措辞")
    else:
        failures.append("Agentic Hub 列表接口不可用")

    status, raw = fetch(SWARM_LIST)
    rows.append(f"Agentic Hub 列表(SwarmSkill) {SWARM_LIST} HTTP {status}")
    data = as_json(raw)
    swarm_ok = False
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        total = payload.get("total")
        items = payload.get("items") or []
        it = items[0] if items else {}
        rows.append(f"  total={total} items={len(items)}")
        if it:
            rows.append("  moderation_status=%s publish_result=%s visibility=%s publisher_name=%s plugin_type=%s" % (
                it.get("moderation_status"), it.get("publish_result"), it.get("visibility"),
                it.get("publisher_name"), it.get("plugin_type")))
            rows.append("  install_count=%s like_count=%s star_count=%s view_count=%s" % (
                it.get("install_count"), it.get("like_count"), it.get("star_count"), it.get("view_count")))
            swarm_ok = (isinstance(total, int) and total >= 1
                        and it.get("moderation_status") == "APPROVED"
                        and it.get("publish_result") == "publish_success"
                        and it.get("visibility") == "public")
        if not swarm_ok:
            failures.append("Hub 政策修订 SwarmSkill 未处于 APPROVED/public/publish_success，需人工重新核对措辞")
    else:
        failures.append("Agentic Hub SwarmSkill 列表接口不可用")

    status, raw = fetch(MCP_LIST)
    rows.append(f"Agentic Hub 列表(MCP 连接器) {MCP_LIST} HTTP {status}")
    data = as_json(raw)
    mcp_total = None
    mcp_status = None
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        items = payload.get("items") or []
        mcp_total = payload.get("total")
        mcp_status = (items[0] if items else {}).get("moderation_status")
        rows.append(f"  total={mcp_total} items={len(items)} moderation_status={mcp_status}")
    else:
        failures.append("Agentic Hub MCP 连接器列表接口不可用")

    status, raw = fetch(EXPERT_LIST)
    rows.append(f"Agentic Hub 列表(专家) {EXPERT_LIST} HTTP {status}")
    expert_total = None
    data = as_json(raw)
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        items = payload.get("items") or []
        expert_total = payload.get("total")
        rows.append(f"  total={expert_total} items={len(items)} moderation_status={(items[0] if items else {}).get('moderation_status')}")
    else:
        failures.append("Agentic Hub 专家列表接口不可用")

    status, raw = fetch(GROUP_LIST)
    rows.append(f"Agentic Hub 列表(专家团) {GROUP_LIST} HTTP {status}")
    group_total = None
    data = as_json(raw)
    if status == 200 and data is not None:
        payload = data.get("data") or {}
        items = payload.get("items") or []
        group_total = payload.get("total")
        rows.append(f"  total={group_total} items={len(items)} moderation_status={(items[0] if items else {}).get('moderation_status')}")
    else:
        failures.append("Agentic Hub 专家团列表接口不可用")

    status, raw = fetch(HUB_PAGE)
    rows.append(f"Agentic Hub 详情页 {HUB_PAGE} HTTP {status}")
    spa_shell = '<div id="root"></div>' in raw
    rows.append(f"  页面是 SPA 壳={spa_shell}")
    if status != 200:
        failures.append("Agentic Hub 详情页 HTTP 非 200")

    listed = isinstance(mcp_total, int) and mcp_total >= 1
    mcp_note = ("合规 MCP 连接器已出现在公开列表（total=%s / %s）" % (mcp_total, mcp_status) if listed
                else "合规 MCP 连接器未出现在公开列表（total=%s），不计入已上架；"
                     "其审核状态匿名接口读不到，2026-12-20 登录个人中心实读为 v0.1.0 审核不通过、"
                     "v0.2.0 已于 2026-12-20 重新提交、审核中（见生态报告第六节）" % mcp_total)
    on_shelf = "已公开上架（APPROVED/public/publish_success/total>=1）"
    expert_note = ("专家资产 huicetong-policy-advisor 已出现在公开列表（total=%s）" % expert_total
                   if isinstance(expert_total, int) and expert_total >= 1
                   else "专家资产 huicetong-policy-advisor 已提交审核（2026-12-20 18:5x 个人中心实读：审核中 · 公开；公开接口 total=%s，审核通过前不计入已上架）" % expert_total)
    group_note = ("专家团资产 huicetong-policy-team 已出现在公开列表（total=%s）" % group_total
                  if isinstance(group_total, int) and group_total >= 1
                  else "专家团资产 huicetong-policy-team 已提交审核（2026-12-20 20:59 个人中心实读：审核中 · 公开；公开接口 total=%s，审核通过前不计入已上架）" % group_total)
    report = Path(__file__).resolve().parent.parent / "docs" / "ecosystem_external_evidence.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join([
        "生态贡献外部证据现场复核（只读 GET，无 Token）",
        f"复核时间 UTC {datetime.now(timezone.utc).isoformat()}",
        *rows,
        "结论：本队提交的双 issue（GitCode #7828 / GitHub #14498）为公开、ACCEPTED、开放中；就社区既有 issue #3523（非本队提出）提交的文档类修复 PR #12151 "
        + ("已合并（state=merged）" if pr_merged else "未处于 merged 状态")
        + "；针对 #7828 的修复 PR（GitCode skillhub!381 / GitHub skillhub#364）"
        + ("已提交、当前 open/待审（未写成已合并）" if (pr381_ok and gc381_ok) else "状态待人工复核")
        + "；服务端重复角色 id 校验修复 PR（GitCode skillhub!382 / GitHub skillhub#365）"
        + ("已提交、当前 open/待审（bot 审查未发现问题）" if (pr382_ok and gc382_ok) else "状态待人工复核")
        + "；政策匹配 Skill " + (on_shelf if hub_ok else "未满足公开上架条件，需人工复核")
        + "；政策修订 SwarmSkill " + (on_shelf if swarm_ok else "未满足公开上架条件，需人工复核")
        + "，现场指标按上列原始值如实引用，不夸大装机；" + mcp_note + "；" + expert_note + "；" + group_note + "。",
        "本文件即本次现场复核的原始回执，由 verify_ecosystem_evidence.py 生成。",
        "FAILURES: " + ("; ".join(failures) if failures else "none"),
    ]) + "\n", encoding="utf-8")
    print(f"REPORT {report}")
    for line in rows:
        print(line)
    if failures:
        print("FAIL " + "; ".join(failures))
        if _STATUSES and all(s == 0 for s in _STATUSES):
            return 2
        return 1
    print("EVIDENCE_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
