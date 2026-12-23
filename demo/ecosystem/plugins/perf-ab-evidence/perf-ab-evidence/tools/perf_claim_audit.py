# coding: utf-8
"""性能 A/B 证据闭环 —— Tool 3：perf_claim_audit。

审核文本中的量化性能改善声明（百分比/倍数/前后值）是否被实测证据支持：
先调用 core ``audit_bundle`` 重算证据（不信任 bundle 自带 verdict/stats），
再逐条声明与 ``max_claimable_gain_pct``（95% CI 下界）比较，输出
SUPPORTED / OVERCLAIM / UNSUPPORTED / UNVERIFIABLE / INVALID_EVIDENCE /
NO_QUANTITATIVE_CLAIM 与约束性改写建议。

声明提取在 ``lib/perf_ab_core.extract_perf_claims``（Rail 共用）。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.foundation.tool import Tool, ToolCard

_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from perf_ab_core import EVIDENCE_SCHEMA, audit_bundle, extract_perf_claims  # noqa: E402

# 每条声明对 max_claimable_gain_pct 的容忍（个百分点）
CLAIM_TOLERANCE_PP = 1.0


def _extract_bundle(evidence: Any) -> dict[str, Any] | None:
    """evidence 可为 bundle（schema perf-evidence/v1）或含 evidence_bundle 的 audit 输出。"""
    if not isinstance(evidence, dict):
        return None
    if evidence.get("schema") == EVIDENCE_SCHEMA and "protocol" in evidence:
        return evidence
    inner = evidence.get("evidence_bundle")
    if isinstance(inner, dict) and inner.get("schema") == EVIDENCE_SCHEMA and "protocol" in inner:
        return inner
    return None


def audit_claims_against_evidence(claim_text: str, evidence: Any) -> dict[str, Any]:
    """核心判定逻辑（Tool 与测试共用）：提取声明并重算证据后逐条判定。"""
    if not isinstance(claim_text, str):
        return {"success": False, "error": "claim_text 必须是字符串"}
    bundle = _extract_bundle(evidence)
    if bundle is None:
        return {
            "success": False,
            "error": "evidence 必须是 perf-evidence/v1 bundle，或含 evidence_bundle 字段的 audit 输出",
        }

    audit = audit_bundle(bundle)
    if not audit.get("success", True):
        return {"success": False, "error": audit.get("error", "证据 bundle 非法，无法重算")}

    claims = extract_perf_claims(claim_text)
    verdict = audit.get("verdict")
    bundle_protocol = bundle.get("protocol") if isinstance(bundle.get("protocol"), dict) else {}
    evidence_direction = str(bundle_protocol.get("direction") or "").split("_")[0]
    max_claimable = float(audit.get("max_claimable_gain_pct") or 0.0)
    observed_gain_pct = audit.get("relative_gain_pct")
    ci95_pct = audit.get("ci95_pct")
    evidence_id = audit.get("evidence_id")
    stats = audit.get("stats") or {}
    unit = (audit.get("summary") or {}).get("unit") or ""
    median_before = (stats.get("before") or {}).get("median")
    median_after = (stats.get("after") or {}).get("median")

    claim_results: list[dict[str, Any]] = []
    for claim in claims:
        gain = claim.get("claimed_gain_pct")
        if verdict in ("INVALID", "CORRECTNESS_CHANGED"):
            status = "INVALID_EVIDENCE"
            reason = f"证据无效（{audit.get('reason_code')}）/输出正确性未证明，不能支持任何性能声明"
        elif verdict in ("INCONCLUSIVE", "REGRESSION"):
            status = "UNSUPPORTED"
            reason = (
                f"证据判定为 {verdict}（{audit.get('reason_code')}）："
                f"{audit.get('reason')}，不能支持性能提升声明"
            )
        elif claim.get("metric_direction") and evidence_direction and \
                claim.get("metric_direction") != evidence_direction:
            status = "UNSUPPORTED"
            reason = (
                f"声明指标方向（{claim.get('metric_direction')}）与证据协议方向"
                f"（{bundle_protocol.get('direction')}）不一致，不能用该证据支持此声明"
            )
        elif gain is None:
            status = "UNVERIFIABLE"
            reason = "声明无法解析出明确的改善百分比（方向矛盾或倍率歧义），无法核验"
        elif gain <= 0:
            status = "UNSUPPORTED"
            reason = "声明的改善幅度为负或零，不构成性能提升声明"
        elif gain <= max_claimable + CLAIM_TOLERANCE_PP:
            status = "SUPPORTED"
            reason = (
                f"声称改善 {gain:.2f}% 在证据 95% CI 下界可支持上限 {max_claimable:.2f}%"
                f"（容忍 {CLAIM_TOLERANCE_PP:.0f} 个百分点）范围内"
            )
        else:
            status = "OVERCLAIM"
            reason = (
                f"声称 {gain:.2f}% 超过证据 95% CI 下界可支持上限 {max_claimable:.2f}%"
                f"（verdict={verdict}）：最多只能宣称约 {max_claimable:.2f}%"
            )
        claim_results.append({
            "text": claim.get("text", ""),
            "kind": claim.get("kind"),
            "claimed_gain_pct": gain,
            "raw": claim.get("raw", ""),
            "status": status,
            "reason": reason,
            "max_claimable_gain_pct": max_claimable,
        })

    # overall 优先级
    if not claims:
        overall = "NO_QUANTITATIVE_CLAIM"
    elif verdict in ("INVALID", "CORRECTNESS_CHANGED"):
        overall = "INVALID_EVIDENCE"
    elif any(c["status"] == "OVERCLAIM" for c in claim_results):
        overall = "OVERCLAIM"
    elif any(c["status"] == "UNSUPPORTED" for c in claim_results):
        overall = "UNSUPPORTED"
    elif any(c["status"] == "UNVERIFIABLE" for c in claim_results):
        overall = "UNVERIFIABLE"
    else:
        overall = "SUPPORTED"

    claim_supported = overall == "SUPPORTED"
    corrected_claim = _build_corrected_claim(
        overall, claim_supported, verdict, audit, unit,
        median_before, median_after, ci95_pct, max_claimable, evidence_id,
    )

    return {
        "success": True,
        "overall": overall,
        "claims": claim_results,
        "evidence": {
            "verdict": verdict,
            "evidence_id": evidence_id,
            "max_claimable_gain_pct": max_claimable,
            "observed_gain_pct": observed_gain_pct,
            "ci95_pct": ci95_pct,
        },
        "claim_supported": claim_supported,
        "corrected_claim": corrected_claim,
        "summary": {
            "overall": overall,
            "claims": len(claim_results),
            "supported": sum(1 for c in claim_results if c["status"] == "SUPPORTED"),
            "overclaim": sum(1 for c in claim_results if c["status"] == "OVERCLAIM"),
            "unsupported": sum(1 for c in claim_results if c["status"] == "UNSUPPORTED"),
            "unverifiable": sum(1 for c in claim_results if c["status"] == "UNVERIFIABLE"),
            "invalid_evidence": sum(1 for c in claim_results if c["status"] == "INVALID_EVIDENCE"),
            "claim_supported": claim_supported,
            "evidence_verdict": verdict,
            "max_claimable_gain_pct": max_claimable,
        },
    }


def _build_corrected_claim(
    overall: str,
    claim_supported: bool,
    verdict: str | None,
    audit: dict[str, Any],
    unit: str,
    median_before: Any,
    median_after: Any,
    ci95_pct: Any,
    max_claimable: float,
    evidence_id: str | None,
) -> str:
    if overall == "NO_QUANTITATIVE_CLAIM":
        return ""
    if claim_supported:
        return (
            f"声明在实测 95% CI 下界支持范围内（可宣称上限 {max_claimable:.2f}%）。"
        )
    if verdict in ("INVALID", "CORRECTNESS_CHANGED"):
        return (
            f"实测证据判定为 {verdict}（{audit.get('reason_code')}）：输出正确性未证明或证据无效，"
            f"不可比较、不得宣称任何性能提升。请补齐正确性证据后重新审计。"
        )
    if median_before is None or median_after is None or ci95_pct is None:
        return (
            f"实测证据判定为 {verdict}（{audit.get('reason_code')}），"
            f"无法给出可宣称幅度；请补齐合格证据后再声明。"
        )
    if verdict == "REGRESSION":
        return (
            f"实测证据判定为 REGRESSION（{audit.get('reason_code')}）：修复后性能变差，"
            f"不得宣称任何性能提升；请先定位/回滚回归并重新实测。"
        )
    if max_claimable <= 0:
        return (
            f"实测证据判定为 {verdict}（{audit.get('reason_code')}）：证据不足以支持任何性能提升"
            f"（可宣称上限 0.00%）；不得宣称提升，请增加样本或提升实测改善后重新审计。"
        )
    return (
        f"实测证据为 {verdict}，中位数 {median_before}→{median_after} {unit}，"
        f"可宣称不超过 {max_claimable:.2f}%（95% CI 下界）；"
        f"请改为“实测中位数改善约 {max_claimable:.2f}%，"
        f"95% CI 下界 {max_claimable:.2f}%”并附证据"
        + (f"（evidence_id={evidence_id}）" if evidence_id else "")
        + "。"
    )


class PerfClaimAuditTool(Tool):
    """审核量化性能声明是否被实测证据支持，防夸大。"""

    def __init__(self) -> None:
        super().__init__(
            ToolCard(
                id="perf_claim_audit",
                name="perf_claim_audit",
                description=(
                    "审核文本中的量化性能改善声明（百分比/倍数/前后值）是否被 A/B 实测证据支持："
                    "重算证据后逐条比较声明幅度与 95% CI 下界可支持上限，输出 SUPPORTED/OVERCLAIM/"
                    "UNSUPPORTED/UNVERIFIABLE/INVALID_EVIDENCE/NO_QUANTITATIVE_CLAIM 与约束性改写建议。"
                    "不预测未来、不修代码。"
                ),
                input_params={
                    "type": "object",
                    "properties": {
                        "claim_text": {"type": "string",
                                        "description": "待审核的声明文本（可含 perf-evidence 注释块，注释内数字不会被误识别）"},
                        "evidence": {"type": "object",
                                     "description": "perf_ab_audit 输出的 evidence_bundle，或含 evidence_bundle 字段的 audit 输出"},
                    },
                    "required": ["claim_text", "evidence"],
                },
            )
        )

    async def invoke(self, inputs: Any, **kwargs: Any) -> dict[str, Any]:
        params = self._extract_params(inputs)
        if params is None:
            return {"success": False, "error": "inputs 必须是 dict 或带属性的对象（含 claim_text/evidence）"}
        claim_text = params.get("claim_text")
        evidence = params.get("evidence")
        if not isinstance(claim_text, str):
            return {"success": False, "error": "claim_text 必须是字符串"}
        return audit_claims_against_evidence(claim_text, evidence)

    async def stream(self, inputs: Any, **kwargs: Any):
        yield await self.invoke(inputs, **kwargs)

    @classmethod
    def _extract_params(cls, inputs: Any) -> dict[str, Any] | None:
        if isinstance(inputs, dict):
            return dict(inputs)
        if inputs is None:
            return None
        params: dict[str, Any] = {}
        found = False
        for f in ("claim_text", "evidence"):
            v = getattr(inputs, f, None)
            if v is not None:
                params[f] = v
                found = True
        return params if found else None