# coding: utf-8
"""惠策通·政策证据护栏 —— 原生 AgentRail：政策证据输出护栏。

继承 ``openjiuwen.core.single_agent.rail.AgentRail``（不依赖 harness/DeepAgentRail，
避免宿主缺 opentelemetry 依赖）。在 AFTER_MODEL_CALL 钩子中审计模型输出：
若检测到未通过政策原文核验的 FAIL 表述且 strict=True，调用
``ctx.request_force_finish`` 拦截整段回复并返回兜底文案；PASS/NEEDS_REVIEW/无政策主张不阻断。

安全策略：strict=True 时，审计组件自身异常（如快照读不到/内部错误）也 **fail-closed**
（保守拦截整段回复）；strict=False 时异常/FAIL 均不阻断，只记录审计结果。

不在 import 时读网络/写文件；默认加载包内 data/policy_snapshot.json（与 Tool 2 共用
lib/policy_evidence_core.py）。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.single_agent.rail import AgentRail

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from policy_evidence_core import audit_claim_text  # noqa: E402

_DEFAULT_FALLBACK = (
    "检测到未通过政策原文核验的表述，已拦截整段回复（不会只删一句）；"
    "以下内容未通过核验，请按提示修正后重试，并核对 gov.cn 原文。"
    "不要声称官方认定/保证通过；本工具不编造新政策结论，也不替代主管机关认定。"
)
_AUDIT_ERROR_FALLBACK = (
    "政策证据核验组件异常，已拦截整段回复（保守处理）；请稍后重试并核对 gov.cn 原文，"
    "不要据此作结论。"
)


class PolicyEvidenceRail(AgentRail):
    """政策证据护栏：模型输出含伪造/越界/过度承诺表述时强制终止并兜底。"""

    priority = 85

    def __init__(
        self,
        *,
        strict: bool = True,
        max_claims: int = 100,
        corpus_path: str | Path | None = None,
        fallback_message: str | None = None,
    ) -> None:
        super().__init__()
        self._strict = bool(strict)
        self._max_claims = int(max_claims)
        self._corpus_path = corpus_path
        if fallback_message is not None and fallback_message.strip():
            self._custom_fallback = True
            self._fallback_message = fallback_message
        else:
            self._custom_fallback = False
            self._fallback_message = _DEFAULT_FALLBACK
        self.last_audit: dict[str, Any] | None = None

    @staticmethod
    def _content_text(content: Any) -> str:
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            parts: list[str] = []
            for part in content:
                if isinstance(part, str):
                    parts.append(part)
                elif isinstance(part, dict):
                    t = part.get("text") or part.get("content")
                    if isinstance(t, str):
                        parts.append(t)
                else:
                    t = getattr(part, "text", None)
                    if isinstance(t, str):
                        parts.append(t)
            return "\n".join(parts)
        return ""

    def _write_extra(self, ctx: Any, payload: dict[str, Any]) -> None:
        extra = getattr(ctx, "extra", None)
        if isinstance(extra, dict):
            extra["policy_evidence_audit"] = payload

    async def after_model_call(self, ctx: Any) -> None:
        # 安全读取 ctx.inputs.response；无 response/content 或仅 tool_calls -> 放行
        inputs = getattr(ctx, "inputs", None)
        response = getattr(inputs, "response", None) if inputs is not None else None
        if response is None:
            return
        content = self._content_text(getattr(response, "content", "") or "")
        if not content.strip():
            # 空白内容或仅 tool_calls：无文本可审计，放行
            return

        # 审计模型输出；strict=True 时审计组件异常 fail-closed（保守拦截整段回复）
        try:
            audit = audit_claim_text(
                content,
                strict=self._strict,
                corpus_path=self._corpus_path,
                max_claims=self._max_claims,
            )
        except Exception as exc:  # noqa: BLE001 - 护栏必须兜住任何内部异常
            err = f"{type(exc).__name__}: {exc}"[:240]
            self.last_audit = {
                "summary": {"overall": "ERROR", "claims": 0, "passed": 0,
                            "failed": 0, "unresolved": 0, "blocked": 0},
                "error": err,
            }
            self._write_extra(ctx, {"overall": "ERROR", "error": err, "strict": self._strict})
            if self._strict and hasattr(ctx, "request_force_finish"):
                ctx.request_force_finish({
                    "output": self._fallback_message if self._custom_fallback else _AUDIT_ERROR_FALLBACK,
                    "result_type": "answer",
                    "policy_evidence_blocked": True,
                    "reason": "audit_error",
                    "error": err,
                })
            return

        self.last_audit = audit
        summary = audit.get("summary", {})

        # 把精简结果写入 ctx.extra（跨 rail 通信）
        self._write_extra(ctx, {
            "overall": summary.get("overall"),
            "passed": summary.get("passed", 0),
            "failed": summary.get("failed", 0),
            "unresolved": summary.get("unresolved", 0),
            "blocked": summary.get("blocked", 0),
            "strict": self._strict,
        })

        # strict 且有 FAIL，或存在未审计的截断句（fail-closed）时拦截整段回复
        claims_list = audit.get("claims", []) or []
        has_truncated = any(c.get("claim_type") == "truncated" for c in claims_list)
        if self._strict and (summary.get("failed", 0) > 0 or has_truncated):
            violations = [
                {
                    "claim_id": c.get("claim_id"),
                    "sentence": c.get("sentence", "")[:120],
                    "reason": c.get("reason", "")[:200],
                    "fix_hint": c.get("fix_hint"),
                }
                for c in claims_list
                if c.get("status") == "FAIL" or c.get("claim_type") == "truncated"
            ][:10]
            first_reason = next(
                (c.get("reason", "") for c in claims_list
                 if c.get("status") == "FAIL" or c.get("claim_type") == "truncated"),
                "",
            )
            if self._custom_fallback:
                fallback = self._fallback_message
            elif has_truncated and not summary.get("failed", 0):
                fallback = (
                    "检测到回复句子数超过单次核验上限（max_claims），存在未审计内容，"
                    "已拦截整段回复（保守处理）；请分段提交后重新核验。"
                )
            else:
                fallback = (
                    f"检测到 {summary.get('failed', 0)} 处未通过政策原文核验的表述，"
                    "已拦截整段回复（不会只删一句）；以下内容未通过核验，请按提示修正后重试，"
                    "并核对 gov.cn 原文。不要声称官方认定/保证通过。"
                )
                if first_reason:
                    fallback += f" 首要问题：{first_reason[:120]}"
            if hasattr(ctx, "request_force_finish"):
                ctx.request_force_finish({
                    "output": fallback,
                    "result_type": "answer",
                    "policy_evidence_blocked": True,
                    "reason": "truncated_claims" if (has_truncated and not summary.get("failed", 0)) else "evidence_fail",
                    "violations": violations,
                })
            else:
                self.last_audit = {**audit, "status": "BLOCKED_NO_CONTEX_HOOK"}
        # 无 FAIL 且无截断（含 PASS / NEEDS_REVIEW / 无政策主张）：不阻断，仅记录
        return
