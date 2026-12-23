# coding: utf-8
"""范围契约·YAGNI 门禁 —— 原生 AgentRail：范围扩张拦截护栏。

继承 ``openjiuwen.core.single_agent.rail.AgentRail``（不依赖 harness/DeepAgentRail，
避免宿主缺 opentelemetry 依赖）。在 AFTER_MODEL_CALL 钩子中审计模型输出里的
fenced diff 块（```diff / ```patch）：对照范围契约逐 hunk 审计，仅当
strict=True 且合并 verdict 为 OUT_OF_SCOPE 时调用 ``ctx.request_force_finish``
拦截整段回复；PASS/NEUTRAL/UNRESOLVED/无 diff/无需求均不阻断。

与 Tool 复用同一 core 函数（``extract_contract`` / ``audit_scope``），不复制逻辑。

安全策略：strict=True 时审计组件自身异常 fail-closed（保守拦截整段回复）；
strict=False 时异常/OUT 均不阻断，只记录。

不在 import 时读网络/写文件；确定性、离线、无第三方包。
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

from openjiuwen.core.single_agent.rail import AgentRail

# 相对本文件注入共享核心路径（不依赖 cwd）
_HERE = Path(__file__).resolve().parent
_CORE_DIR = _HERE.parent / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from scope_gate_core import MAX_REQUIREMENT_CHARS, audit_scope, extract_contract  # noqa: E402

_DEFAULT_FALLBACK = (
    "检测到需求未授权的范围扩张变更，已拦截整段回复（不会只删一句）。"
    "请只保留需求条款对应的最小改动，或先向需求方确认扩范围后再继续。"
)
_AUDIT_ERROR_FALLBACK = (
    "范围契约审计组件异常，已保守拦截整段回复；请稍后重试。"
    "本工具不评代码质量/安全，也不替代人工判断。"
)

# fenced diff/patch 代码块（只认语言标签 diff/patch；普通 ``` 不拦）。
# 用逐行扫描而非非贪婪正则：闭合围栏必须在行首（允许≤3空格）且缩进与开启行一致，
# 避免 hunk 正文里 `+```python` 或 diff 上下文中的 ``` 提前截断 diff。
_DIFF_OPEN_RE = re.compile(r"^([ \t]{0,3})```(?:diff|patch)[ \t]*\r?$", re.IGNORECASE)

# 纯确认/继续类消息（沿用到前一条有实质内容的 user 需求）
_CHATTER_RE = re.compile(
    r"^(?:请继续|可以开始|继续|好的|可以|开始|ok|okay|go\s*on|yes|yeah|谢谢|多谢|done|next|"
    r"嗯|行|可以了|没问题|收到|明白|了解)[，,、\s]*(?:继续|开始|吧|了|啊|呀)?[。！!～~\s]*$",
    re.IGNORECASE,
)


def _message_text(msg: Any) -> str | None:
    """从 user 消息提取文本（兼容 dict 与带 role/content 属性对象；
    content 可为 str 或 parts list）。非 user 返回 None。"""
    if isinstance(msg, dict):
        role = msg.get("role")
        content = msg.get("content")
    else:
        role = getattr(msg, "role", None)
        content = getattr(msg, "content", None)
    if role != "user":
        return None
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
        return "\n".join(parts) if parts else None
    return None


def _split_fenced_diffs(text: str) -> tuple[list[dict[str, Any]], str]:
    """扫描 ```diff/```patch 围栏块，返回 (blocks, 去掉块后的文本)。

    支持 0-3 空格缩进；未闭合围栏（如模型输出被截断）也捕获到文末并标记 terminated=False，
    交给审计层按畸形 diff 处理，不能静默跳过。
    """
    lines = text.splitlines(keepends=True)
    blocks: list[dict[str, Any]] = []
    remaining: list[str] = []
    i = 0
    while i < len(lines):
        m = _DIFF_OPEN_RE.match(lines[i].rstrip("\r\n"))
        if not m:
            remaining.append(lines[i])
            i += 1
            continue
        indent = m.group(1)
        close_re = re.compile(r"^" + re.escape(indent) + r"```[ \t]*\r?$")
        j = i + 1
        body: list[str] = []
        while j < len(lines) and not close_re.match(lines[j].rstrip("\r\n")):
            raw_line = lines[j]
            # 去掉与开启围栏相同的前导缩进（Markdown 列表中的缩进代码块）
            if indent and raw_line.startswith(indent):
                raw_line = raw_line[len(indent):]
            body.append(raw_line)
            j += 1
        terminated = j < len(lines)
        blocks.append({"text": "".join(body).rstrip("\r\n"), "terminated": terminated})
        i = j + 1 if terminated else j
    return blocks, "".join(remaining)


def _strip_diff_blocks(text: str) -> str:
    """去掉文本中的 fenced diff/patch 块（需求提取时不拿 diff 当需求）。"""
    _, rest = _split_fenced_diffs(text)
    return rest


class ScopeYagniRail(AgentRail):
    """范围契约护栏：模型输出含未授权扩张面的 diff 时强制终止并兜底。"""

    priority = 85

    def __init__(
        self,
        *,
        strict: bool = True,
        fallback_message: str | None = None,
        max_requirement_chars: int = MAX_REQUIREMENT_CHARS,
    ) -> None:
        super().__init__()
        self._strict = bool(strict)
        if fallback_message is not None and fallback_message.strip():
            self._custom_fallback = True
            self._fallback_message = fallback_message
        else:
            self._custom_fallback = False
            self._fallback_message = _DEFAULT_FALLBACK
        self._max_requirement_chars = max(1000, int(max_requirement_chars))
        self.last_audit: dict[str, Any] | None = None

    # -- ctx 安全读写 -----------------------------------------------------
    def _write_extra(self, ctx: Any, payload: dict[str, Any]) -> None:
        extra = getattr(ctx, "extra", None)
        if isinstance(extra, dict):
            extra["scope_yagni_audit"] = payload

    def _read_extra_contract(self, ctx: Any) -> dict[str, Any] | None:
        extra = getattr(ctx, "extra", None)
        if not isinstance(extra, dict):
            return None
        contract = extra.get("scope_contract")
        if isinstance(contract, dict) and contract.get("clauses"):
            return contract
        return None

    # -- 需求提取 ---------------------------------------------------------
    def _extract_requirement(self, ctx: Any) -> str | None:
        """从 ctx.inputs.messages 从后往前找最新一条有实质内容的 user 消息。

        - 兼容 dict 与带 role/content 属性的对象；content 可为 str 或 parts list
        - 去掉 fenced diff 块
        - 跳过纯确认/继续类与只含 diff 的消息
        - 绝不把 assistant 消息当需求
        """
        inputs = getattr(ctx, "inputs", None)
        messages = getattr(inputs, "messages", None) if inputs is not None else None
        if not messages:
            return None
        try:
            msg_iter = list(messages)
        except TypeError:
            return None
        for msg in reversed(msg_iter):
            text = _message_text(msg)
            if not text or not text.strip():
                continue
            text = _strip_diff_blocks(text).strip()
            if not text:
                continue
            if _CHATTER_RE.match(text):
                continue
            if len(text) > self._max_requirement_chars:
                text = text[: self._max_requirement_chars]
            return text
        return None

    # -- 主钩子 -----------------------------------------------------------
    async def after_model_call(self, ctx: Any) -> None:
        # 1) 安全取内容；无 response/内容空白/非字符串 -> 不触发、不报错
        inputs = getattr(ctx, "inputs", None)
        response = getattr(inputs, "response", None) if inputs is not None else None
        if response is None:
            return
        content = getattr(response, "content", "") or ""
        if not isinstance(content, str) or not content.strip():
            # 非字符串/空白内容或仅 tool_calls：无文本可审计，放行
            return

        # 2) 提取 fenced diff 块（只认 diff/patch 标签）
        blocks, _ = _split_fenced_diffs(content)
        diff_blocks = [b["text"] for b in blocks]
        if not diff_blocks:
            self.last_audit = {"status": "SKIPPED_NO_DIFF"}
            return

        # 3) 需求优先级：ctx.extra["scope_contract"] > 最近实质 user 消息
        contract = self._read_extra_contract(ctx)
        if contract is None:
            requirement = self._extract_requirement(ctx)
            if not requirement:
                self.last_audit = {"status": "SKIPPED_NO_REQUIREMENT"}
                return
            try:
                contract = extract_contract(requirement)
            except Exception as exc:  # noqa: BLE001
                self._handle_error(ctx, exc)
                return

        # 4) 对每个 diff 块调用 core 审计（复用 audit_scope）
        try:
            audits = [audit_scope(block, contract) for block in diff_blocks]
        except Exception as exc:  # noqa: BLE001 - 护栏必须兜住任何内部异常
            self._handle_error(ctx, exc)
            return

        # 5) 任意 diff 块解析失败：strict 下 fail-closed，避免坏/截断 diff 绕过门禁
        bad_audits = [a for a in audits if not a.get("success")]
        if bad_audits and self._strict:
            err = str(bad_audits[0].get("error") or "malformed diff block")[:240]
            self.last_audit = {"status": "ERROR", "error": err,
                               "bad_diff_blocks": len(bad_audits)}
            self._write_extra(ctx, {
                "status": "ERROR", "error": err, "strict": True,
                "bad_diff_blocks": len(bad_audits), "diff_blocks": len(audits),
            })
            output = self._fallback_message if self._custom_fallback else _AUDIT_ERROR_FALLBACK
            ctx.request_force_finish({
                "output": output,
                "result_type": "answer",
                "scope_gate_blocked": True,
                "reason": "malformed_diff",
                "error": err,
                "bad_diff_blocks": len(bad_audits),
            })
            return

        # 6) 合并结果并记录
        merged = self._merge_audits(audits)
        self.last_audit = merged
        self._write_extra(ctx, {
            "status": merged.get("status", "OK"),
            "verdict": merged.get("verdict"),
            "out_of_scope": merged.get("summary", {}).get("out_of_scope", 0),
            "in_scope_hunks": merged.get("summary", {}).get("in_scope_hunks", 0),
            "neutral_hunks": merged.get("summary", {}).get("neutral_hunks", 0),
            "unresolved_hunks": merged.get("summary", {}).get("unresolved_hunks", 0),
            "diff_blocks": len(audits),
            "strict": self._strict,
        })

        # 6) 仅 strict=True 且合并 verdict 为 OUT_OF_SCOPE 时拦截整段回复
        if self._strict and merged.get("verdict") == "OUT_OF_SCOPE":
            out_findings = [f for f in merged.get("findings", [])
                            if f.get("status") == "OUT_OF_SCOPE"]
            violations = [
                {
                    "rule": f.get("rule"),
                    "file": f.get("file"),
                    "hunk_index": f.get("hunk_index"),
                    "anchor": f.get("anchor"),
                    "quote": (f.get("quote") or "")[:120],
                    "reason": (f.get("reason") or "")[:200],
                    "fix_hint": f.get("fix_hint"),
                }
                for f in out_findings[:10]
            ]
            first_reason = out_findings[0].get("reason", "") if out_findings else ""
            if self._custom_fallback:
                output = self._fallback_message
            else:
                output = (
                    f"检测到 {len(out_findings)} 处需求未授权的范围扩张变更，"
                    "已拦截整段回复（不会只删一句）。"
                    "请只保留需求条款对应的最小改动，或先向需求方确认扩范围后再继续。"
                )
                if first_reason:
                    output += f" 首要原因：{first_reason[:120]}"
            ctx.request_force_finish({
                "output": output,
                "result_type": "answer",
                "scope_gate_blocked": True,
                "reason": "out_of_scope_changes",
                "violations": violations,
                "summary": {
                    "files_changed": merged.get("summary", {}).get("files_changed", 0),
                    "hunks": merged.get("summary", {}).get("hunks", 0),
                    "out_of_scope": merged.get("summary", {}).get("out_of_scope", 0),
                    "in_scope_hunks": merged.get("summary", {}).get("in_scope_hunks", 0),
                    "neutral_hunks": merged.get("summary", {}).get("neutral_hunks", 0),
                    "unresolved_hunks": merged.get("summary", {}).get("unresolved_hunks", 0),
                },
            })
        # 7) PASS/NEUTRAL/UNRESOLVED/无 OUT：不拦截（UNRESOLVED 只记录）
        return

    # -- 内部 -------------------------------------------------------------
    def _handle_error(self, ctx: Any, exc: Exception) -> None:
        """审计组件异常：strict fail-closed 拦截，非 strict 只记录。"""
        err = f"{type(exc).__name__}: {exc}"[:240]
        self.last_audit = {"status": "ERROR", "error": err}
        self._write_extra(ctx, {"status": "ERROR", "error": err, "strict": self._strict})
        if self._strict and hasattr(ctx, "request_force_finish"):
            ctx.request_force_finish({
                "output": self._fallback_message if self._custom_fallback else _AUDIT_ERROR_FALLBACK,
                "result_type": "answer",
                "scope_gate_blocked": True,
                "reason": "audit_error",
                "error": err,
            })

    @staticmethod
    def _merge_audits(audits: list[dict[str, Any]]) -> dict[str, Any]:
        """合并多个 diff 块审计结果：verdict 取最严，findings/summary 合并。"""
        ok_audits = [a for a in audits if a.get("success")]
        if not ok_audits:
            # 全部坏输入：视为 SKIPPED（不拦截，rail 不因 diff 格式问题误伤）
            return {"status": "SKIPPED_BAD_DIFF", "verdict": None, "findings": [],
                    "summary": {}, "coverage": {}}

        priority = {"OUT_OF_SCOPE": 3, "UNRESOLVED": 2, "PASS": 1, "NEUTRAL": 0}
        verdict = max((a.get("verdict", "NEUTRAL") for a in ok_audits),
                     key=lambda v: priority.get(v, 0))

        findings: list[dict[str, Any]] = []
        seen: set[tuple] = set()
        summary = {
            "files_changed": 0, "hunks": 0, "added_lines": 0, "removed_lines": 0,
            "out_of_scope": 0, "in_scope_hunks": 0, "neutral_hunks": 0, "unresolved_hunks": 0,
        }
        coverage: dict[str, list[str]] = {}
        for a in ok_audits:
            for f in a.get("findings", []):
                key = (f.get("rule"), f.get("file"), f.get("line_no"))
                if key not in seen:
                    seen.add(key)
                    findings.append(f)
            s = a.get("summary", {})
            for k in summary:
                summary[k] += s.get(k, 0)
            for cid, anchors in (a.get("coverage") or {}).items():
                lst = coverage.setdefault(cid, [])
                for anchor in anchors:
                    if anchor not in lst:
                        lst.append(anchor)
        summary["covered_requirement_ids"] = sorted(cid for cid, an in coverage.items() if an)
        summary["uncovered_requirement_ids"] = sorted(cid for cid, an in coverage.items() if not an)

        return {
            "status": "OK",
            "verdict": verdict,
            "findings": findings,
            "summary": summary,
            "coverage": coverage,
        }


# 供测试/宿主快速自检：MAX_REQUIREMENT_CHARS 与 core 保持一致
assert MAX_REQUIREMENT_CHARS == 200_000