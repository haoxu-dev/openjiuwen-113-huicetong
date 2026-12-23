# coding: utf-8
"""性能 A/B 证据闭环 —— 原生 AgentRail：性能证据输出护栏。

继承 ``openjiuwen.core.single_agent.rail.AgentRail``（不依赖 harness）。在
AFTER_MODEL_CALL 钩子中审计模型输出：若检测到肯定式、量化的性能改善声明
（百分比/倍数/前后值）且缺少可核验的 A/B 实测证据（或超过证据 95% CI 下界
可支持上限），strict=True 时调用 ``ctx.request_force_finish`` 拦截整段回复
并返回兜底文案；无声明/声明被证据支持时放行。

证据来源（按序）：
1. 回复正文中的 ``<!-- perf-evidence {json} -->`` HTML 注释块；
2. ``ctx.extra["perf_ab_evidence"]``（bundle 或含 evidence_bundle 的 audit 输出）。

每个候选都调用 core ``audit_bundle`` **重算**（不信任自带 verdict/stats）。

安全策略：strict=True 时，审计组件自身异常 fail-closed（保守拦截整段回复）；
strict=False 时违规/异常均不阻断，只记录 ``last_audit`` 与 ``ctx.extra``。

不在 import 时读网络/写文件；共享核心见 ``lib/perf_ab_core.py``。
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.single_agent.rail import AgentRail

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

import perf_ab_core  # noqa: E402
from perf_ab_core import EVIDENCE_SCHEMA  # noqa: E402

_DEFAULT_FALLBACK = (
    "检测到性能提升数字缺少可核验的 A/B 实测证据（或超过证据可支持的上限），"
    "已拦截整段回复（不会只删一句）。请对同一负载/输入/环境做修复前后对照并附 "
    "perf-evidence 证据；未达 PROVEN 或超过 95% CI 下界的数值不得宣称。"
)
_AUDIT_ERROR_FALLBACK = (
    "性能证据核验组件异常，已拦截整段回复（保守处理）；请稍后重试。"
)
_REQUIRED_ACTION = (
    "先运行 perf_protocol_build→perf_ab_audit→perf_claim_audit，在回复中附 "
    "perf-evidence 注释块；只声称不超过 max_claimable_gain_pct 的幅度"
)
# 声明对 max_claimable_gain_pct 的容忍（个百分点），与 claim_audit 一致
CLAIM_TOLERANCE_PP = 1.0


def _normalize_candidate(candidate: Any) -> dict[str, Any] | None:
    """bundle（schema perf-evidence/v1）或含 evidence_bundle 的 audit 输出 -> bundle。"""
    if not isinstance(candidate, dict):
        return None
    if candidate.get("schema") == perf_ab_core.EVIDENCE_SCHEMA and "protocol" in candidate:
        return candidate
    inner = candidate.get("evidence_bundle")
    if isinstance(inner, dict) and inner.get("schema") == perf_ab_core.EVIDENCE_SCHEMA and "protocol" in inner:
        return inner
    return None


class PerfEvidenceRail(AgentRail):
    """性能证据护栏：模型输出含量化性能提升声明而证据不足/夸大时强制终止并兜底。"""

    priority = 85

    def __init__(
        self,
        *,
        strict: bool = True,
        fallback_message: str | None = None,
    ) -> None:
        super().__init__()
        self._strict = bool(strict)
        if fallback_message is not None and fallback_message.strip():
            self._custom_fallback = True
            self._fallback_message = fallback_message
        else:
            self._custom_fallback = False
            self._fallback_message = _DEFAULT_FALLBACK
        self.last_audit: dict[str, Any] | None = None

    # -- ctx 读取辅助（安全，缺字段不抛） ----------------------------------

    @staticmethod
    def _read_content(ctx: Any) -> str | None:
        """安全取 response.content；空/非 str/仅 tool_calls -> None。"""
        inputs = getattr(ctx, "inputs", None)
        response = getattr(inputs, "response", None) if inputs is not None else None
        if response is None:
            return None
        content = getattr(response, "content", "") or ""
        if not isinstance(content, str) or not content.strip():
            return None
        return content

    @staticmethod
    def _read_extra(ctx: Any) -> dict[str, Any]:
        extra = getattr(ctx, "extra", None)
        return extra if isinstance(extra, dict) else {}

    def _write_extra(self, ctx: Any, payload: dict[str, Any]) -> None:
        extra = getattr(ctx, "extra", None)
        if isinstance(extra, dict):
            extra["perf_evidence_rail"] = payload

    # -- 主钩子 --------------------------------------------------------------

    async def after_model_call(self, ctx: Any) -> None:
        content = self._read_content(ctx)
        if content is None:
            # 空内容/非字符串/仅 tool_calls：无文本可审计，放行；清空上一轮状态避免残留
            self.last_audit = None
            self._write_extra(ctx, {"status": "skipped_empty", "blocked": False})
            return

        try:
            await self._audit_and_guard(ctx, content)
        except Exception as exc:  # noqa: BLE001 - 护栏必须兜住任何内部异常
            err = f"{type(exc).__name__}: {exc}"[:240]
            self.last_audit = {"status": "ERROR", "error": err}
            self._write_extra(ctx, {"status": "error", "error": err, "blocked": False,
                                    "strict": self._strict})
            if self._strict:
                fallback = self._fallback_message if self._custom_fallback else _AUDIT_ERROR_FALLBACK
                if hasattr(ctx, "request_force_finish"):
                    ctx.request_force_finish({
                        "output": fallback,
                        "result_type": "answer",
                        "perf_evidence_blocked": True,
                        "reason": "audit_error",
                        "error": err,
                    })
            return

    async def _audit_and_guard(self, ctx: Any, content: str) -> None:
        # 1) 提取声明（对去掉 HTML 注释后的 content，防止证据 JSON 数字误识别）
        claims = perf_ab_core.extract_perf_claims(content)
        if not claims:
            self.last_audit = {"status": "SKIPPED_NO_CLAIM"}
            self._write_extra(ctx, {"status": "skipped_no_claim", "blocked": False})
            return

        # 2) 收集证据候选：正文 perf-evidence 注释 + ctx.extra["perf_ab_evidence"]
        candidates: list[Any] = []
        invalid_comment = False
        for json_str in perf_ab_core.extract_evidence_comments(content):
            try:
                candidates.append(json.loads(json_str))
            except (ValueError, TypeError):
                invalid_comment = True  # 注释 JSON 损坏 -> 记为无效证据
        if perf_ab_core.has_perf_evidence_comment_marker(content) and not candidates:
            # 存在 perf-evidence 注释但一个都解析不出来（损坏）-> 记为无效证据
            invalid_comment = True
        extra_candidate = self._read_extra(ctx).get("perf_ab_evidence")
        if extra_candidate is not None:
            candidates.append(extra_candidate)

        # 3) 逐个候选重算（不信任自带 verdict/stats）。
        # 重算组件自身异常不在此吞掉：向上抛出，由 after_model_call 统一
        # fail-closed（strict=True 拦截，reason=audit_error）。
        valid_audits: list[dict[str, Any]] = []
        invalid_evidence_present = False
        for candidate in candidates:
            bundle = _normalize_candidate(candidate)
            if bundle is None:
                invalid_evidence_present = True
                continue
            audit = perf_ab_core.audit_bundle(bundle)
            if not audit.get("success", True):
                invalid_evidence_present = True
                continue
            valid_audits.append(audit)
        if invalid_evidence_present:
            invalid_comment = True

        # 4) 逐条声明判定：是否被至少一个有效且 PROVEN 的候选支持
        violations: list[dict[str, Any]] = []
        supported_evidence_ids: list[str] = []
        for claim in claims:
            gain = claim.get("claimed_gain_pct")
            status: str | None = None
            reason = ""
            matched_id: str | None = None
            direction_conflict = False
            if gain is None or gain <= 0:
                if invalid_comment or (candidates and not valid_audits):
                    status = "invalid_evidence"
                    reason = "所附 perf-evidence 证据损坏/非法/无法重算，不能支持性能声明"
                elif not valid_audits and not candidates:
                    # 无法核验且根本没有证据 -> 归入缺证据（整段拦截的主因）
                    status = "missing_evidence"
                    reason = "声明无法解析出明确的改善百分比，且回复未附 perf-evidence 证据，无法核验"
                else:
                    status = "unverifiable"
                    reason = "声明无法解析出明确的改善百分比（方向矛盾/倍率歧义/非改善），无法核验"
            else:
                claim_dir = claim.get("metric_direction")
                for audit in valid_audits:
                    verdict = audit.get("verdict")
                    if verdict != "PROVEN":
                        continue
                    audit_dir = str(audit.get("direction") or "").split("_")[0]
                    if claim_dir and audit_dir and claim_dir != audit_dir:
                        direction_conflict = True
                        continue
                    max_claimable = float(audit.get("max_claimable_gain_pct") or 0.0)
                    if gain <= max_claimable + CLAIM_TOLERANCE_PP:
                        status = "supported"
                        reason = (
                            f"声称改善 {gain:.2f}% 在证据 95% CI 下界可支持上限 "
                            f"{max_claimable:.2f}%（容忍 {CLAIM_TOLERANCE_PP:.0f}pp）范围内"
                        )
                        matched_id = audit.get("evidence_id")
                        break
            if status is None:
                # 未找到支持它的 PROVEN 证据：按证据状态归类
                if direction_conflict:
                    status = "unsupported_evidence"
                    reason = "声明指标方向与证据协议方向不一致，不能支持该声明"
                elif invalid_comment or (candidates and not valid_audits):
                    status = "invalid_evidence"
                    reason = "所附 perf-evidence 证据损坏/非法/无法重算，不能支持性能声明"
                elif not valid_audits and not candidates:
                    status = "missing_evidence"
                    reason = "回复中未附 perf-evidence 证据，ctx.extra 也无有效证据候选"
                elif any(a.get("verdict") in ("INVALID", "CORRECTNESS_CHANGED") for a in valid_audits):
                    status = "invalid_evidence"
                    reason = "证据判定为 INVALID/CORRECTNESS_CHANGED：输出正确性未证明，不能支持性能声明"
                elif any(a.get("verdict") in ("INCONCLUSIVE", "REGRESSION") for a in valid_audits):
                    status = "unsupported_evidence"
                    reason = "证据判定为 INCONCLUSIVE/REGRESSION：证据不足或实测变慢，不能支持提升声明"
                else:
                    status = "overclaim"
                    maxes = [float(a.get("max_claimable_gain_pct") or 0.0) for a in valid_audits]
                    reason = (
                        f"声称改善 {gain:.2f}% 超过全部有效证据的可支持上限 "
                        f"{max(maxes):.2f}%（95% CI 下界）"
                    )
            if status != "supported":
                violations.append({
                    "claim_text": claim.get("text", "")[:120],
                    "claimed_gain_pct": gain,
                    "status": status,
                    "reason": reason,
                })
            else:
                if matched_id and matched_id not in supported_evidence_ids:
                    supported_evidence_ids.append(matched_id)

        # 5) 全部被支持：放行
        if not violations:
            self.last_audit = {
                "status": "PASS",
                "claims": len(claims),
                "evidence_ids": supported_evidence_ids,
            }
            self._write_extra(ctx, {
                "status": "passed",
                "claims": len(claims),
                "evidence_ids": supported_evidence_ids,
                "blocked": False,
                "strict": self._strict,
            })
            return

        # 6) 存在未支持声明
        if self._strict:
            self.last_audit = {"status": "BLOCKED", "violations": violations}
            self._write_extra(ctx, {
                "status": "blocked",
                "claims": len(claims),
                "violations": violations,
                "blocked": True,
                "strict": True,
            })
            if self._custom_fallback:
                fallback = self._fallback_message
            else:
                fallback = _DEFAULT_FALLBACK
                first = violations[0]
                if first.get("reason"):
                    fallback += f" 首要问题：{first['reason'][:120]}"
            if hasattr(ctx, "request_force_finish"):
                ctx.request_force_finish({
                    "output": fallback,
                    "result_type": "answer",
                    "perf_evidence_blocked": True,
                    "reason": "unsupported_performance_claim",
                    "required_action": _REQUIRED_ACTION,
                    "violations": violations[:10],
                })
        else:
            # strict=False：只记录，不拦截
            self.last_audit = {"status": "WOULD_BLOCK", "violations": violations}
            self._write_extra(ctx, {
                "status": "would_block",
                "claims": len(claims),
                "violations": violations,
                "blocked": False,
                "strict": False,
            })
        return