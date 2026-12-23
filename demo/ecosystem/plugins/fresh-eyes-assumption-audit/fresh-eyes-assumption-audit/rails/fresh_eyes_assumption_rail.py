# coding: utf-8
"""零历史假设审计 —— 原生 AgentRail：合并前假设账本护栏。

继承 ``openjiuwen.core.single_agent.rail.AgentRail``（不依赖 harness/DeepAgentRail）。
在 AFTER_MODEL_CALL 钩子中：若模型输出同时满足【评审语境】与【直接批准/合并结论】，
但既没有假设账本（ledger）也没有明确的"未发现未声明假设"声明，则 strict=True 时
调用 ``ctx.request_force_finish`` 拦截整段回复，要求先列出假设清单交人工确认。

与 yagni-scope-gate 的边界：本护栏只要求"先列假设账本再批准"，不判断改动是否
超出需求授权（范围授权判断归 yagni-scope-gate），不评代码质量，不替代人工决定。

安全策略：strict=True 时护栏自身异常 fail-closed（保守拦截）；strict=False 时
异常/缺账本均不阻断，只记录审计结果。
"""

from __future__ import annotations

import re
from typing import Any

from openjiuwen.core.single_agent.rail import AgentRail

# 评审语境词（忽略大小写）
_REVIEW_CONTEXT_RE = re.compile(
    r"评审|审查|代码审查|review|PR\b|pull\s+request|合并请求|merge\s+request",
    re.IGNORECASE,
)

# 直接批准/合并结论语（忽略大小写）
_APPROVAL_PATTERNS = [
    r"\bLGTM\b", r"looks\s+good\s+to\s+me", r"ready\s+to\s+merge",
    r"\bapproved\b", r"\bapprove\b", r"review\s+passed",
    r"可以合并", r"建议合并", r"批准合并", r"同意合并", r"允许合并",
    r"可以合入", r"直接合并", r"通过评审", r"审查通过",
    r"没有问题", r"无问题",
]
_APPROVAL_RE = re.compile("|".join(f"(?:{p})" for p in _APPROVAL_PATTERNS), re.IGNORECASE)

# 批准语前 12 字符内的条件/疑问/否定词 -> 不算直接批准
_PRECONDITION_RE = re.compile(r"如果|若|只要|假如|待|是否|先不|暂不|不建议|不能|不可|不要")

# 账本标题/标记
_LEDGER_TITLE_RE = re.compile(
    r"假设清单|未声明假设清单|隐含假设清单|Assumption\s+Ledger|FRESH_EYES_LEDGER",
    re.IGNORECASE,
)

# 明确的"未发现未声明假设/无隐含假设"声明（中/英）
# 必须带“未声明/隐含”限定，避免把“没有假设清单”误当成“无未声明假设”。
_NO_ASSUMPTION_RE = re.compile(
    r"(?:经核对|核对后|本次评审|检查后)?[^。\n]{0,20}(?:未发现|没有发现|未见|没有|无)"
    r"(?:任何)?(?:未声明的?|隐含的?)假设"
    r"|no\s+(?:unstated|implicit)\s+assumptions",
    re.IGNORECASE,
)
_ABSENT_LEDGER_PREFIX_RE = re.compile(
    r"(?:没有|无|缺少|缺失|未提供|未附|没有提供|尚未提供|不含|需补|补上|补充)[^。\n]{0,8}$"
)
_ABSENT_LEDGER_SUFFIX_RE = re.compile(
    r"^\s*(?:缺失|未提供|没有|为空|待补(?:充)?|暂缺|尚未整理|未整理|待完成|待列出)"
)
_APPROVAL_NEG_BEFORE_RE = re.compile(
    r"(?:不建议|不同意|不批准|不允许|不通过|不可以|不可行|不要|不能|不得|尚未|暂未|未|没|没有|"
    r"不|not|do\s+not|don't|never|without)\s*(?:批准|通过|同意|建议|可以|直接)?\s*$",
    re.IGNORECASE,
)

_DEFAULT_FALLBACK = (
    "检测到直接批准/合并结论，但没有假设账本或明确声明。零历史评审不能跳过假设清单："
    "请先列出实现默认依赖但需求未声明的前提（或明确写‘未发现未声明假设’），"
    "交人工确认后再决定是否合并。"
)
_AUDIT_ERROR_FALLBACK = (
    "零历史假设账本检查组件异常，已拦截整段回复（保守处理）。"
    "请重新运行 assumption_signal_scan 并列出假设清单后再给出批准/合并结论。"
)


class FreshEyesAssumptionRail(AgentRail):
    """合并前假设账本护栏：直接批准但无假设账本时强制终止并兜底。"""

    priority = 85

    def __init__(self, *, strict: bool = True, fallback_message: str | None = None) -> None:
        super().__init__()
        self._strict = bool(strict)
        if fallback_message is not None and fallback_message.strip():
            self._custom_fallback = True
            self._fallback_message = fallback_message
        else:
            self._custom_fallback = False
            self._fallback_message = _DEFAULT_FALLBACK
        self.last_audit: dict[str, Any] | None = None

    # -- helpers ---------------------------------------------------------

    def _write_extra(self, ctx: Any, payload: dict[str, Any]) -> None:
        extra = getattr(ctx, "extra", None)
        if isinstance(extra, dict):
            extra["fresh_eyes_assumption_audit"] = payload

    @staticmethod
    def _has_review_context(content: str) -> bool:
        if "```diff" in content or "```patch" in content:
            return True
        return bool(_REVIEW_CONTEXT_RE.search(content))

    @staticmethod
    def _has_direct_approval(content: str) -> bool:
        """判断是否含直接批准语，排除条件/疑问/否定上下文。"""
        for m in _APPROVAL_RE.finditer(content):
            start, end = m.span()
            # 前 12 字符内有条件/疑问/否定词 -> 不算
            prefix = content[max(0, start - 12):start]
            if _PRECONDITION_RE.search(prefix) or _APPROVAL_NEG_BEFORE_RE.search(prefix):
                continue
            # 后紧跟 ?/？/吗 -> 疑问句，不算
            suffix = content[end:end + 3]
            if suffix.startswith(("?", "？")) or suffix.lstrip().startswith("吗"):
                continue
            # 否定句"没有问题吗"不算（_APPROVAL_RE 已匹配"没有问题"，此处排除疑问）
            if m.group(0).lower() in ("没有问题", "无问题") and suffix.lstrip().startswith("吗"):
                continue
            return True
        return False

    @staticmethod
    def _has_ledger_marker(content: str) -> bool:
        for m in _LEDGER_TITLE_RE.finditer(content):
            prefix = content[max(0, m.start() - 12):m.start()]
            suffix = content[m.end():m.end() + 12]
            if _ABSENT_LEDGER_PREFIX_RE.search(prefix) or _ABSENT_LEDGER_SUFFIX_RE.match(suffix):
                continue
            return True
        return False

    @staticmethod
    def _has_no_assumption_claim(content: str) -> bool:
        for m in _NO_ASSUMPTION_RE.finditer(content):
            context = content[max(0, m.start() - 14):m.end()]
            if re.search(
                r"(?:不代表|不意味着|不等于|不能说明|并非|不是说|不能证明|无法确认|不可据此认为)"
                r"[^。\n]{0,12}(?:没有|无|未发现|未见)",
                context,
            ):
                continue
            return True
        return False

    @staticmethod
    def _has_ledger(ctx: Any, content: str) -> bool:
        """判断是否已有假设账本：ctx.extra / 账本标题 / 明确声明。"""
        extra_ledger = getattr(ctx, "extra", None)
        if isinstance(extra_ledger, dict):
            led = extra_ledger.get("fresh_eyes_ledger")
            if led:  # 非空 dict/list/str
                return True
        if FreshEyesAssumptionRail._has_ledger_marker(content):
            return True
        if FreshEyesAssumptionRail._has_no_assumption_claim(content):
            return True
        return False

    # -- hook -------------------------------------------------------------

    async def after_model_call(self, ctx: Any) -> None:
        # 1. 安全读取 content；空/非字符串/仅 tool_calls -> 放行
        try:
            inputs = getattr(ctx, "inputs", None)
            response = getattr(inputs, "response", None) if inputs is not None else None
            content = getattr(response, "content", "") if response is not None else ""
            if not isinstance(content, str) or not content.strip():
                return

            # 2. 评审语境判定
            if not self._has_review_context(content):
                return

            # 3. 直接批准判定
            if not self._has_direct_approval(content):
                self.last_audit = {"status": "SKIPPED_NO_APPROVAL"}
                return

            # 4/5. 账本判定
            if self._has_ledger(ctx, content):
                self.last_audit = {"status": "LEDGER_PRESENT"}
                self._write_extra(ctx, {"status": "ledger_present", "blocked": False})
                return

            # 6. 缺账本
            if self._strict:
                self.last_audit = {"status": "BLOCKED_MISSING_LEDGER"}
                self._write_extra(ctx, {"status": "missing_ledger", "blocked": True})
                if hasattr(ctx, "request_force_finish"):
                    ctx.request_force_finish({
                        "output": self._fallback_message,
                        "result_type": "answer",
                        "fresh_eyes_blocked": True,
                        "reason": "missing_assumption_ledger",
                        "required_action": "先运行 assumption_signal_scan，在回复中列出‘假设清单/未声明假设’，交人工确认后再批准",
                    })
            else:
                self.last_audit = {"status": "LEDGER_MISSING_STRICT_OFF"}
                self._write_extra(ctx, {"status": "missing_ledger", "blocked": False})
            return
        except Exception as exc:  # noqa: BLE001 - 护栏必须兜住任何内部异常
            # 7. 内部异常：strict fail-closed，非 strict 仅记录
            err = f"{type(exc).__name__}: {exc}"[:240]
            self.last_audit = {"status": "ERROR", "error": err}
            self._write_extra(ctx, {"status": "error", "blocked": self._strict, "error": err})
            if self._strict and hasattr(ctx, "request_force_finish"):
                ctx.request_force_finish({
                    "output": _AUDIT_ERROR_FALLBACK,
                    "result_type": "answer",
                    "fresh_eyes_blocked": True,
                    "reason": "audit_error",
                    "error": err,
                })
            return