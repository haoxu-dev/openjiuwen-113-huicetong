# coding: utf-8
"""零历史假设审计 —— 共享纯逻辑核心（不依赖 openjiuwen / 宿主运行时）。

职责：
- 规范文本处理（BOM/CRLF）、pack 构造与 canonical hash；
- unified diff 解析（多文件、多 hunk、0-based 锚点）；
- 10 类静态信号检测器（numeric_limit / concurrency / caching / persistence /
  resource_budget / config_default / error_fallback / security_privacy /
  api_compatibility / dependency_version）；
- 需求（requirement+constraints）证据定位与 STATED 抑制、CONTRADICTED、UNRESOLVED 判定；
- 中文账本 ledger_md 与零历史简报 zero_history_brief 渲染。

本文件只做纯函数计算：不读网络、不读会话历史、不写文件、不依赖 SDK。
输出是"候选信号"，不是语义证明；不判断范围授权（归 yagni-scope-gate），
不评质量/安全/合并结论。
"""

from __future__ import annotations

import ast
import hashlib
import json
import math
import re
from typing import Any, Iterable

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

PACK_SCHEMA = "fresh-eyes-pack/v1"

PACK_VERSION = "1.0.1"

REQUIRED_FIELD_LIMITS = {
    "requirement": 200_000,
    "diff": 500_000,
    "constraints": 100_000,
}

EXCLUDED_SOURCES = [
    "conversation_history",
    "readme",
    "prior_conclusions",
    "session_memory",
    "other_repository_docs",
]

USED_INPUTS = ["requirement", "diff", "constraints"]

CATEGORY_ORDER = [
    "config_default",
    "numeric_limit",
    "concurrency",
    "caching",
    "persistence",
    "resource_budget",
    "error_fallback",
    "security_privacy",
    "api_compatibility",
    "dependency_version",
]

CATEGORY_LABELS = {
    "numeric_limit": "数值边界/超时/重试/阈值",
    "concurrency": "并发/锁/同步假设",
    "caching": "缓存/记忆化假设",
    "persistence": "持久化/落盘假设",
    "resource_budget": "并行/批量/分页/缓冲预算假设",
    "config_default": "环境变量/配置默认值假设",
    "error_fallback": "吞异常/降级返回假设",
    "security_privacy": "权限/鉴权/脱敏/加密假设",
    "api_compatibility": "公开接口/签名兼容假设",
    "dependency_version": "已有依赖版本边界假设",
}

# ---------------------------------------------------------------------------
# 基础规范化工具
# ---------------------------------------------------------------------------


def normalize_text(text: str) -> str:
    """去 BOM、CRLF/CR 规范为 LF。"""
    if text.startswith("\ufeff"):
        text = text[1:]
    return text.replace("\r\n", "\n").replace("\r", "\n")


def canonical_json(obj: Any) -> str:
    """排序键、紧凑分隔符、ensure_ascii=False 的 canonical JSON 序列化。"""
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def compute_pack_hash(materials: dict[str, str]) -> str:
    """canonical JSON(schema+materials) 的 sha256 hex；同输入同 hash。"""
    payload = {"schema": PACK_SCHEMA, "materials": materials}
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def strip_diff_fence(diff_text: str) -> str:
    """若整段被单个 ```diff 围栏包裹，剥掉围栏；否则原样返回。"""
    text = diff_text.strip()
    m = re.fullmatch(r"```(?:diff|patch|unified-diff)?[ \t]*\n(.*?)\n?```", text, re.DOTALL)
    if m:
        return m.group(1).replace("\r\n", "\n").replace("\r", "\n")
    return diff_text


def _is_test_path(path: str) -> bool:
    """任一 segment 为 tests/test 或文件名匹配测试命名约定即视为测试路径。"""
    if not path:
        return False
    parts = re.split(r"[\\/]", path.strip())
    for seg in parts:
        if seg.lower() in ("tests", "test"):
            return True
    name = parts[-1] if parts else ""
    patterns = [
        r"^conftest\.py$",
        r"^test_.*\.py$",
        r".*_test\.(?:py|go|rb|rs|js|ts)$",
        r".*\.spec\..*$",
        r".*\.test\..*$",
        r"^(?:Test.*|.*Test)\.java$",
    ]
    for pat in patterns:
        if re.search(pat, name, re.IGNORECASE):
            return True
    return False


_C_FAMILY_RE = re.compile(r"\.(?:c|h|cc|cpp|cxx|hpp|hh|m|mm|cu)$", re.IGNORECASE)


def _in_strings(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(a <= pos < b for a, b in spans)


def _string_spans(line: str) -> list[tuple[int, int]]:
    """返回单行字符串字面量内容区间（不含引号）。

    用于跳过字符串内容里的伪代码/伪数字，同时保留字符串之外的调用（如 os.getenv("K")/open("f","w")）。
    """
    spans: list[tuple[int, int]] = []
    i = 0
    quote: str | None = None
    start = 0
    escaped = False
    while i < len(line):
        ch = line[i]
        if quote:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == quote:
                if i > start + 1:
                    spans.append((start + 1, i))
                quote = None
        elif ch in ("'", '"'):
            # 跳过三引号整行（已由调用方识别）；普通引号记录内容区间
            quote = ch
            start = i
        i += 1
    return spans


def _code_regex_hit(pattern: str, text: str, spans: list[tuple[int, int]],
                    flags: int = 0) -> bool:
    for m in re.finditer(pattern, text, flags):
        if not _in_strings(m.start(), spans):
            return True
    return False


def _code_substring_hit(token: str, text: str, spans: list[tuple[int, int]]) -> bool:
    start = 0
    while True:
        idx = text.find(token, start)
        if idx < 0:
            return False
        if not _in_strings(idx, spans):
            return True
        start = idx + 1


def _mask_code_strings(text: str) -> str:
    """把字符串内容替换为空格（保留引号与长度），用于避免字符串里的伪语句被检测器命中。"""
    spans = _string_spans(text)
    if not spans:
        return text
    chars = list(text)
    for a, b in spans:
        for i in range(a, b):
            chars[i] = " "
    return "".join(chars)


def _is_pure_comment_line(line: str, file_path: str = "") -> bool:
    """纯整行注释（#、//、/*、*、<!--、SQL -- 注释）。

    Python/JS 等文件的 `# if ...` 是普通注释；仅 C/C++ 文件里 `#include/#if` 等预处理指令不算注释。
    """
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith("--") and (len(stripped) == 2 or stripped[2].isspace()):
        return True
    if stripped.startswith("#"):
        if file_path and not _C_FAMILY_RE.search(file_path):
            return True
        return not re.match(
            r"#\s*(?:include|define|if|ifdef|ifndef|pragma|error|undef|elif|else|endif|version)\b",
            stripped,
        )
    if stripped.startswith("*"):
        return len(stripped) == 1 or stripped[1].isspace() or stripped[1] == "/"
    return stripped.startswith(("//", "/*", "<!--"))


def _strip_inline_comment(line: str, file_path: str = "") -> str:
    """去掉代码行尾的 # 或 // 注释（Python 的 // 是整除，不当作注释）。"""
    s = line.strip()
    if s.startswith(("#", "//", "/*", "<!--")):
        return line
    allow_slash = not (file_path and file_path.lower().endswith((".py", ".pyw")))
    quote: str | None = None
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and quote:
            escaped = True
            continue
        if quote:
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if ch == "#":
            return line[:i].rstrip()
        if allow_slash and ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
            return line[:i].rstrip()
        if allow_slash and ch == "/" and i + 1 < len(line) and line[i + 1] == "*":
            return line[:i].rstrip()
    return line


_GIT_ESCAPE_MAP = {"n": 10, "t": 9, "r": 13, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "v": 11}


def _decode_git_quoted_path(p: str) -> str:
    """解码 git core.quotePath 的 C 风格路径引号/八进制 UTF-8 转义。"""
    if len(p) < 2 or p[0] != '"' or p[-1] != '"':
        return p
    inner = p[1:-1]
    out = bytearray()
    i = 0
    while i < len(inner):
        ch = inner[i]
        if ch == "\\" and i + 1 < len(inner):
            octal = inner[i + 1:i + 4]
            if re.fullmatch(r"[0-7]{3}", octal):
                out.append(int(octal, 8))
                i += 4
                continue
            nxt = inner[i + 1]
            if nxt in _GIT_ESCAPE_MAP:
                out.append(_GIT_ESCAPE_MAP[nxt])
            else:
                out.extend(nxt.encode("utf-8"))
            i += 2
            continue
        out.extend(ch.encode("utf-8"))
        i += 1
    return out.decode("utf-8", "replace")


def _strip_path_prefix(path: str) -> str:
    """去掉 a/ b/ 等 diff 前缀（仅当第一段是已知前缀时）；去引号/转义/tab 时间戳。"""
    p = path.strip()
    if p.startswith('"'):
        i, escaped = 1, False
        while i < len(p):
            ch = p[i]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                break
            i += 1
        if i < len(p) and p[i] == '"':
            p = p[:i + 1]
        p = _decode_git_quoted_path(p)
    elif "\t" in p:
        p = p.split("\t", 1)[0].strip()
    parts = p.split("/", 1)
    if len(parts) == 2 and parts[0] in ("a", "b", "i", "w", "o"):
        return parts[1]
    return p


def _looks_like_file_header_pair(line: str, nxt: str, after: str | None = None) -> bool:
    """判断相邻两行是否像 `--- a/...` / `+++ b/...` 文件头对，且下一行像 hunk/新 diff。

    after 用于区分 hunk 正文里恰好删 `-- a/x`、增 `++ b/x` 的代码行：
    这种正文行后面不会紧跟 `@@` 或 `diff `。
    """
    p1 = line[4:].strip() if line.startswith("--- ") else ""
    p2 = nxt[4:].strip() if nxt.startswith("+++ ") else ""
    if not p1 or not p2:
        return False
    if after is not None and not after.startswith(("@@", "diff ")):
        return False
    def _is_path(p: str) -> bool:
        q = p.split("\t", 1)[0].strip()
        return q == "/dev/null" or q.startswith(("a/", "b/", '"a/', '"b/'))
    return _is_path(p1) and _is_path(p2)


# ---------------------------------------------------------------------------
# 数值表达式安全求值（AST，不 eval 任意代码）
# ---------------------------------------------------------------------------

_BIN_OP_MAP = {
    ast.Add: lambda a, b: a + b,
    ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b,
    ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b,
    ast.Pow: lambda a, b: a ** b,
    ast.Mod: lambda a, b: a % b,
}


def safe_eval_numeric(expr: str) -> float | None:
    """安全计算简单数值表达式：数字字面量 + - * / // ** % 与括号、一元正负。

    不做 eval；限制长度/节点数/幂指数，防递归或超大整数；不可计算返回 None。
    """
    s = expr.strip()
    if not s or len(s) > 400:
        return None
    try:
        tree = ast.parse(s, mode="eval")
    except (SyntaxError, ValueError, MemoryError, RecursionError):
        return None
    try:
        if sum(1 for _ in ast.walk(tree)) > 120:
            return None
    except (MemoryError, RecursionError):
        return None

    def _eval(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return node.value
            raise ValueError("non-numeric constant")
        if isinstance(node, ast.UnaryOp):
            if isinstance(node.op, ast.USub):
                return -_eval(node.operand)
            if isinstance(node.op, ast.UAdd):
                return _eval(node.operand)
            raise ValueError("unary op")
        if isinstance(node, ast.BinOp):
            if isinstance(node.op, ast.Pow):
                left = _eval(node.left)
                right = _eval(node.right)
                if abs(right) > 100 or (abs(left) > 10 ** 6 and abs(right) > 10):
                    raise ValueError("exponent too large")
                return left ** right
            fn = _BIN_OP_MAP.get(type(node.op))
            if fn is None:
                raise ValueError("binary op")
            return fn(_eval(node.left), _eval(node.right))
        raise ValueError("unsupported node")

    try:
        value = _eval(tree)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return value
        return None
    except (ValueError, ZeroDivisionError, OverflowError, TypeError, MemoryError, RecursionError):
        return None


def _norm_size(value: float, unit: str) -> float | None:
    """把大小数值按单位规范化为字节数（GiB=1024^3，GB=1000^3 等）。"""
    unit = unit.lower()
    factors = {
        "b": 1.0, "字节": 1.0,
        "kb": 1000.0, "千字节": 1000.0,
        "kib": 1024.0,
        "mb": 1000.0 ** 2, "兆字节": 1000.0 ** 2,
        "mib": 1024.0 ** 2,
        "gb": 1000.0 ** 3, "gigabyte": 1000.0 ** 3,
        "gib": 1024.0 ** 3,
        "tb": 1000.0 ** 4,
        "tib": 1024.0 ** 4,
    }
    if unit in factors:
        return value * factors[unit]
    return None


def _norm_time(value: float, unit: str) -> float | None:
    """把时间数值规范化为秒。"""
    unit = unit.lower()
    factors = {
        "ms": 0.001, "毫秒": 0.001, "millisecond": 0.001, "milliseconds": 0.001,
        "s": 1.0, "sec": 1.0, "second": 1.0, "seconds": 1.0, "秒": 1.0,
        "m": 60.0, "min": 60.0, "minute": 60.0, "minutes": 60.0, "分钟": 60.0,
        "h": 3600.0, "hr": 3600.0, "hour": 3600.0, "hours": 3600.0, "小时": 3600.0,
        "d": 86400.0, "day": 86400.0, "days": 86400.0, "天": 86400.0,
    }
    if unit in factors:
        return value * factors[unit]
    return None


# ---------------------------------------------------------------------------
# 需求侧证据检索（requirement + constraints 的 0-based 行）
# ---------------------------------------------------------------------------


def _spec_lines(spec_text: str) -> list[str]:
    return normalize_text(spec_text).split("\n")


def _iter_spec_sentences(spec_text: str):
    """按标点/逗号切句，产出 (line_no, 整行, 句子)。避免同一行另一句的数字/概念串味。"""
    for idx, line in enumerate(_spec_lines(spec_text)):
        for sentence in re.split(r"[。；;！？!?，,]", line):
            if sentence.strip():
                yield idx, line, sentence


def _term_in_text(term: str, text_lower: str) -> bool:
    """关键词匹配：纯 ASCII 标识符按词边界（block 不算 lock、author 不算 auth）；中文按子串。"""
    t = str(term or "").lower()
    if not t:
        return False
    if re.fullmatch(r"[a-z0-9_.\-]+", t):
        return re.search(r"(?<![a-z0-9_])" + re.escape(t) + r"(?![a-z0-9_])", text_lower) is not None
    return t in text_lower


def _find_spec_evidence(spec_text: str, keywords: Iterable[str]) -> dict[str, Any] | None:
    """在需求文本中按 0-based 行号找包含任一触发词的最早一行，返回原文片段。"""
    lines = _spec_lines(spec_text)
    lowered = [l.lower() for l in lines]
    kws = [k.lower() for k in keywords if k]
    for idx, line in enumerate(lowered):
        for kw in kws:
            if kw and _term_in_text(kw, line):
                return {"line_no": idx, "quote": lines[idx].strip()[:200]}
    return None


def _find_spec_numeric(spec_text: str, concept_kw: list[str], target_value: float) -> bool:
    """检查需求中是否存在与目标数值一致（含单位换算）且提及概念的声明。"""
    num_re = re.compile(
        r"(\d+(?:\.\d+)?)\s*(GiB|GB|MiB|MB|KiB|KB|TiB|TB|ms|毫秒|milliseconds?|seconds?|sec|s|秒|"
        r"minutes?|min|分钟|m|hours?|hr|h|小时|days?|天|B|次)?",
        re.IGNORECASE,
    )
    for _idx, _line, sentence in _iter_spec_sentences(spec_text):
        low = sentence.lower()
        if not any(_term_in_text(k, low) for k in concept_kw):
            continue
        for m in num_re.finditer(sentence):
            val = float(m.group(1))
            unit = m.group(2) or ""
            candidates: list[float | None] = []
            if unit:
                candidates.append(_norm_size(val, unit))
                candidates.append(_norm_time(val, unit))
                if all(c is None for c in candidates):
                    candidates.append(val)  # 单位不可换算时退回裸数字
            else:
                candidates.append(val)  # 无单位：按裸数字比较
            for c in candidates:
                if c is not None and math.isclose(c, target_value, rel_tol=1e-9):
                    return True
    return False


def _contains_any(text: str, keywords: Iterable[str]) -> bool:
    low = text.lower()
    return any(_term_in_text(k, low) for k in keywords if k)


# 需求侧的否定/禁止说法（用于识别“不需要缓存/无需加锁/不要写文件”等
# 反向前提，避免因为句子含核心词（如“缓存”）被误判为 STATED 而漏报冲突）。
_NEG_WORD_RE = re.compile(
    r"(?:不需要|无需|不用|不得|不能|不可|不要|禁止|禁用|拒绝|取消|关闭|避免|"
    r"不要求|不必须|不必|"
    r"不做|不启用|不开启|不使用|不引入|不添加|不读取|不读|不写入|不写|"
    r"不保存|不落盘|不持久化|不分页|不限流|不限制|不设置|不支持|不含|"
    r"不缓存|不加锁|不涉及|不修改|不改变|不删除|无缓存|无锁|"
    r"不得使用|不要使用|不需|"
    r"\b(?:do\s+not|does\s+not|did\s+not|don't|doesn't|must\s+not|should\s+not|"
    r"shall\s+not|will\s+not|won't|cannot|can't|no|not|never|without|"
    r"disable|disables|disabled|disallow|forbid|forbids|avoid|prevents?)\b)",
    re.IGNORECASE,
)
_CLAUSE_STOP_RE = re.compile(
    r"[。；;，,\.!\?！？\n]|同时|并且|而且|但是|但|而|以及|\band\b|\bbut\b|\bthen\b",
    re.IGNORECASE,
)


def _has_negated_requirement(spec_text: str, terms: Iterable[str]) -> bool:
    """需求中否定词后、同一子句内（遇到标点即停）出现任一核心词 -> 禁止/不需要该前提。

    同时支持中文（不需要/禁止/不分页…）与英文（do not/never/without/disable…）。
    限制在子句内可避免“不要改接口，新增缓存”把后一句的缓存误判成被否定。
    """
    low = (spec_text or "").lower()
    terms_l = [t.lower() for t in terms if t]
    if not terms_l:
        return False
    for m in _NEG_WORD_RE.finditer(low):
        start_pos = m.start()
        tail = low[start_pos:start_pos + 64]
        rel = m.end() - start_pos
        stop = _CLAUSE_STOP_RE.search(tail, rel)
        window = tail[:stop.start()] if stop else tail[: rel + 32]
        if any(_term_in_text(t, window) for t in terms_l):
            return True
    return False


# ---------------------------------------------------------------------------
# 需求侧各概念关键词表（STATED / CONTRADICTED 判定用）
# ---------------------------------------------------------------------------

_LIMIT_NO_VALUE = ["无上限", "不限制大小", "不设上限", "unlimited", "no limit",
                    "不限制", "没有上限", "不限大小", "不做大小限制", "无大小限制",
                    "不需要限制", "无需限制", "不要限制", "不设限制", "不需限制"]
_LOCK_STATED = ["加锁", "用锁", "使用锁", "互斥锁", "锁住", "并发安全", "线程安全", "原子", "semaphore", "mutex", "atomic", "lock"]
_LOCK_CONTRADICTED = ["不需要锁", "无需并发控制", "单线程", "不要加锁", "不使用锁"]
_CACHE_STATED = ["缓存", "memoiz", "记忆化", "lru_cache", "cache"]
_CACHE_CONTRADICTED = ["禁用缓存", "不得缓存", "不使用缓存", "不要缓存", "disable cache", "no cache"]
_PERSIST_STATED = ["保存", "导出", "写入", "持久化", "存储", "落盘", "数据库", "数据库记录"]
_PERSIST_CONTRADICTED = ["不写文件", "不落盘", "不保存", "不持久化", "不写数据库",
                          "不要写文件", "不要落盘", "不要保存", "不要持久化", "不写入文件",
                          "禁止写文件", "禁止落盘"]
_BUDGET_STATED = ["分页", "页码", "批量", "缓冲", "并发数", "限速", "分页大小", "页大小", "batch", "chunk", "buffer", "worker"]
_BUDGET_CONTRADICTED = ["不分页", "一次性返回全部", "全量读取", "单线程", "无并发", "不限制并发", "不做限流"]
_CONFIG_STATED = ["环境变量", "配置", "默认值", "通过配置读取",
                  "环境变量配置", "config", "configuration", "environment variable",
                  "environment variables", "env var", "env vars"]
_CONFIG_CONTRADICTED = ["无需配置", "不读取环境变量", "不使用配置", "不要配置项",
                         "不要读环境变量", "不要读取环境变量", "不读环境变量", "不读取配置",
                         "不要读取配置", "不使用环境变量", "无需环境变量", "不需要配置",
                         "不要读配置", "不读配置", "不要用配置", "禁止读取配置"]
_FALLBACK_STATED = ["降级", "兜底", "回退", "返回默认", "忽略异常并继续", "跳过失败", "fallback"]
_FALLBACK_CONTRADICTED = ["失败必须报错", "不得吞异常", "不能吞异常", "不要捕获", "必须抛出", "向上抛出",
                           "propagate error", "raise error", "异常不要吞掉", "不要吞异常",
                           "不要吞掉异常", "不得吞掉异常", "不能吞掉异常"]
_SEC_STATED = ["权限", "鉴权", "认证", "授权", "管理员", "登录", "隐私", "脱敏", "敏感", "加密", "security", "privacy", "auth", "permission"]
_SEC_CONTRADICTED = ["公开访问", "无需鉴权", "不需要权限", "不脱敏", "不需要加密",
                      "不需要鉴权", "无需权限", "不需要权限校验", "无需权限校验",
                      "不需要登录", "无需登录", "不需要认证", "无需认证"]
_COMPAT_STATED_CHANGE = ["保持兼容", "向后兼容", "不改变接口", "不修改接口", "不得修改接口",
                         "禁止修改接口", "不改变公开接口", "不得修改公开接口签名",
                         "保留旧接口", "不要删除旧接口", "不删旧接口", "保留旧版", "不得删除",
                         "不破坏兼容", "backward compatible", "no breaking", "must not delete",
                         "keep the old interface"]
# 强声明词：出现即视为声明了接口变化（无需与函数名共现）。
# 注意：只收“肯定地改变接口”的表述；否定兼容句（不改变接口/不得删除等）归 _COMPAT_STATED_CHANGE。
_API_CHANGE_STRONG = ["改签名", "新增参数", "修改接口", "重命名", "删除旧接口", "签名",
                      "加参数", "增加参数", "添加参数", "参数改为", "接口改为", "改接口",
                      "函数签名", "方法签名", "signature"]
# 弱动词：必须与函数名在同一行共现（且该行不是否定兼容句）才算声明
_API_CHANGE_WEAK_VERBS = ["修改", "改变", "变更", "新增", "增加", "添加", "删除", "移除", "去掉", "调整"]

# 口语化“给 <name> 加/增/添 <extra> 参数”句式（用于 STATED 判定，要求提及函数名）
_API_ADD_PARAM_RE = re.compile(r"(?:给|为|对)\s*\w+\s*(?:加|增|添|新增|增加|添加)[^。\n]{0,20}参数")


# ---------------------------------------------------------------------------
# unified diff 解析
# ---------------------------------------------------------------------------


def parse_unified_diff(diff_text: str) -> list[dict[str, Any]]:
    """解析 unified diff 为文件级结构。

    返回 [{"file": str, "old_path": str|None, "new_path": str|None, "hunks": [hunk...]}]。
    hunk = {"header": str, "old_start": int, "new_start": int, "lines": [
        {"kind": "add"|"del"|"ctx", "old_no": int|None, "new_no": int|None, "text": str}]}
    行号 0-based：新增行按新侧行号，删除行按旧侧行号。
    """
    text = normalize_text(strip_diff_fence(diff_text))
    if not text.strip():
        return []
    lines = text.split("\n")

    files: list[dict[str, Any]] = []
    cur_file: dict[str, Any] | None = None
    cur_hunk: dict[str, Any] | None = None
    old_line = new_line = 0
    rem_old = rem_new = 0
    old_path = new_path = None

    hunk_re = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(.*)$")

    def _close_hunk() -> None:
        nonlocal cur_hunk
        if cur_hunk is not None and cur_file is not None:
            cur_file["hunks"].append(cur_hunk)
        cur_hunk = None

    def _flush_file() -> None:
        nonlocal cur_file
        if cur_file is not None and (cur_file["hunks"] or cur_file["old_path"] or cur_file["new_path"]):
            files.append(cur_file)
        cur_file = None

    for idx, raw in enumerate(lines):
        # 1) 优先消费仍在预算内的 hunk 正文行。删除 SQL 注释 `-- ...` 的 diff 行
        #    是 `--- ...`、新增 `++ ...` 是 `+++ ...`，不能被提前误判成文件头；
        #    但若预算未清零就遇到明确的 `--- a/...`+`+++ b/...` 文件头，
        #    说明 hunk 声明行数不足/截断，应报错而非把文件头吞成正文。
        if cur_hunk is not None:
            if rem_old <= 0 and rem_new <= 0:
                _close_hunk()
            else:
                if (
                    raw.startswith("--- ")
                    and idx + 1 < len(lines)
                    and _looks_like_file_header_pair(
                        raw, lines[idx + 1], lines[idx + 2] if idx + 2 < len(lines) else None
                    )
                ):
                    raise ValueError(
                        f"malformed unified diff: file header encountered before hunk counts exhausted at line {idx + 1}"
                    )
                if raw.startswith("\\ No newline at end of file"):
                    continue
                if raw.startswith("+") and rem_new > 0:
                    cur_hunk["lines"].append(
                        {"kind": "add", "old_no": None, "new_no": new_line, "text": raw[1:]}
                    )
                    new_line += 1
                    rem_new -= 1
                    if rem_old <= 0 and rem_new <= 0:
                        _close_hunk()
                    continue
                if raw.startswith("-") and rem_old > 0:
                    cur_hunk["lines"].append(
                        {"kind": "del", "old_no": old_line, "new_no": None, "text": raw[1:]}
                    )
                    old_line += 1
                    rem_old -= 1
                    if rem_old <= 0 and rem_new <= 0:
                        _close_hunk()
                    continue
                if (raw.startswith(" ") or raw == "") and (rem_old > 0 or rem_new > 0):
                    body = raw[1:] if raw.startswith(" ") else ""
                    cur_hunk["lines"].append(
                        {"kind": "ctx", "old_no": old_line, "new_no": new_line, "text": body}
                    )
                    old_line += 1
                    new_line += 1
                    if rem_old > 0:
                        rem_old -= 1
                    if rem_new > 0:
                        rem_new -= 1
                    if rem_old <= 0 and rem_new <= 0:
                        _close_hunk()
                    continue
                # 非正文或预算不匹配：结束当前 hunk，继续按头/元数据处理该行
                _close_hunk()

        # 2) 文件头 / hunk 头 / 元信息
        m = hunk_re.match(raw)
        if m:
            _close_hunk()
            if cur_file is None:
                cur_file = {"file": (old_path or new_path or "<unknown>"), "old_path": old_path,
                             "new_path": new_path, "hunks": []}
            old_start = int(m.group(1))
            new_start = int(m.group(3))
            old_line = old_start - 1  # 0-based 起点
            new_line = new_start - 1
            rem_old = int(m.group(2)) if m.group(2) else 1
            rem_new = int(m.group(4)) if m.group(4) else 1
            cur_hunk = {"header": raw, "old_start": old_start, "new_start": new_start, "lines": []}
            continue

        if raw.startswith("--- "):
            _close_hunk()
            # 新文件段开始：若已有未 flush 的文件（含 hunk 或仅路径头），先 flush
            if cur_file is not None:
                _flush_file()
            p = raw[4:].strip()
            old_path = _strip_path_prefix(p) if (p and p != "/dev/null") else None
            new_path = None  # 新文件段的 +++ 会设置
            continue

        if raw.startswith("+++ "):
            _close_hunk()
            p = raw[4:].strip()
            new_path = _strip_path_prefix(p) if (p and p != "/dev/null") else None
            if cur_file is None:
                cur_file = {"file": (new_path or old_path or "<unknown>"), "old_path": old_path,
                             "new_path": new_path, "hunks": []}
            else:
                cur_file["new_path"] = new_path
                cur_file["file"] = new_path or cur_file["file"]
            continue

        if raw.startswith("diff --git") or raw.startswith("diff -"):
            _close_hunk()
            _flush_file()
            old_path = new_path = None
            continue
        if raw.startswith(("+", "-")):
            # 不属于任何活跃 hunk、也不是 `---`/`+++` 文件头的 +/- 行 = 畸形 diff
            raise ValueError(
                f"malformed unified diff: hunk body line outside hunk at line {idx + 1}: {raw[:100]}"
            )
        # 其它行（空行、git 元信息等）忽略
    _close_hunk()
    _flush_file()
    return files


def has_any_hunk(files: list[dict[str, Any]]) -> bool:
    return any(f["hunks"] for f in files)


# ---------------------------------------------------------------------------
# 检测器公共：按优先级归类
# ---------------------------------------------------------------------------

_PRIORITY_ORDER = [
    "config_default",
    "numeric_limit",
    "concurrency",
    "caching",
    "persistence",
    "resource_budget",
    "error_fallback",
    "security_privacy",
    "api_compatibility",
    "dependency_version",
]


def _pick_priority(categories: list[str]) -> str | None:
    """同一 (file,line_no) 只报一个类别，按优先级取最先。"""
    for cat in _PRIORITY_ORDER:
        if cat in categories:
            return cat
    return None


# ---------------------------------------------------------------------------
# 检测器 1: numeric_limit
# ---------------------------------------------------------------------------

_NUM_CONST_NAME_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
_NUM_CONST_TOKENS = frozenset({
    "MAX", "MIN", "LIMIT", "TIMEOUT", "RETRY", "RETRIES", "TTL", "THRESHOLD",
    "BUDGET", "DEPTH", "LIFETIME", "CAPACITY", "SIZE", "PAGE", "CHUNK",
    "BATCH", "BUFFER", "QUEUE", "WORKER", "CONNECTION",
})


def _is_numeric_const_name(name: str) -> bool:
    """常量名必须含完整下划线词段（MAX_/SIZE 等），避免 MAXIMIZE/MINOR/DEPTHEST 误报。"""
    if not name or not _NUM_CONST_NAME_RE.match(name):
        return False
    return any(tok in _NUM_CONST_TOKENS for tok in name.split("_"))
_RESOURCE_NAME_HINTS = ("page", "chunk", "batch", "buffer", "queue", "worker", "connection")
_KWARG_NAME_PATTERN = (
    r"(?:[a-z_]*timeout[a-z_]*|[a-z_]*retries?|[a-z_]*retry_count|"
    r"[a-z_]*limit|[a-z_]*ttl|[a-z_]*threshold)"
)
_KWARG_NUM_RE = re.compile(
    r"\b(" + _KWARG_NAME_PATTERN + r")\s*=\s*(\d+(?:\.\d+)?"
    r"(?:\s*(?:\*\*|//|[+\-*/%])\s*\d+(?:\.\d+)?)*)",
    re.IGNORECASE,
)
_SLEEP_NUM_RE = re.compile(r"\btime\.sleep\s*\(\s*(\d+(?:\.\d+)?)\s*\)")
_NUM_VALUE_RE = re.compile(r"=\s*(\d+(?:\.\d+)?(?:\s*[*+\-/%]\s*\d+(?:\.\d+)?)*(?:\s*\*\*\s*\d+)?)\s*(?:#.*)?$")
_UNIT_AFTER_NUM_RE = re.compile(
    r"\b(\d+(?:\.\d+)?)\s*(GiB|GB|MiB|MB|KiB|KB|TiB|TB|ms|毫秒|milliseconds?|seconds?|sec|s|秒|"
    r"min|分钟|m|hours?|hr|h|days?|天|次)\b",
    re.IGNORECASE,
)

_DEP_FILE_RE = re.compile(
    r"(?:^|/)(?:requirements(?:/[^/]+)?[^/]*\.txt|[^/]*requirements[^/]*\.txt|"
    r"pyproject\.toml|package\.json|go\.mod|Cargo\.toml)$",
    re.IGNORECASE,
)


def _detect_numeric_limit(line_text: str, file_path: str) -> list[dict[str, Any]]:
    """返回 [{category, value, concept_kw, unit_kind, assumption}] 或 []。"""
    results: list[dict[str, Any]] = []
    text = line_text.strip()

    # 命名常量赋值：MAX_UPLOAD_SIZE = 2 * 1024 ** 3
    m = re.match(r"^([A-Z][A-Z0-9_]*)\s*(?::\s*int\s*)?=\s*(.+)$", text)
    if m:
        name, expr = m.group(1), m.group(2).strip().rstrip("#").strip()
        if _is_numeric_const_name(name) and not _is_resource_budget_name(name):
            val = safe_eval_numeric(expr)
            if val is not None:
                unit_kind, unit_label = _infer_unit_from_expr(expr)
                results.append({
                    "category": "numeric_limit",
                    "value": val,
                    "concept": name,
                    "unit_kind": unit_kind,
                    "assumption": f"{name} 被设为 {_fmt_value(val, unit_kind, unit_label)}（常量 {name}）",
                })
                return results
            else:
                # 不可算但明显是边界声明
                if _is_numeric_const_name(name):
                    results.append({
                        "category": "numeric_limit",
                        "value": None,
                        "concept": name,
                        "unit_kind": None,
                        "assumption": f"{name} 声明了未求值的边界值（表达式 {expr[:60]}）",
                    })
                return results

    # kwargs: timeout=30 / max_retries=5 / limit=100 / ttl=300 / threshold=10
    spans = _string_spans(text)
    for m in _KWARG_NUM_RE.finditer(text):
        if _in_strings(m.start(), spans):
            continue
        tail = text[m.end():m.end() + 14]
        if re.match(
            r"\s*(?:ms|毫秒|milliseconds?|seconds?|sec|s|秒|minutes?|min|分钟|m|hours?|hr|h)\b",
            tail, re.IGNORECASE,
        ):
            # 数值后紧跟带单位字面量（如 timeout_ms=500 ms）：交给单位字面量分支处理
            continue
        kw, expr = m.group(1), m.group(2)
        eval_val = safe_eval_numeric(expr)
        if eval_val is None:
            continue
        num = float(eval_val)
        kw_low = kw.lower()
        if kw_low.endswith("_ms") or "millisecond" in kw_low:
            num = num / 1000.0
        results.append({
            "category": "numeric_limit",
            "value": num,
            "concept": kw,
            "unit_kind": "time" if "timeout" in kw_low or "ttl" in kw_low else "count",
            "assumption": f"{kw} 被设为 {num:g}",
        })
    # time.sleep(n)
    for m in _SLEEP_NUM_RE.finditer(text):
        if _in_strings(m.start(), spans):
            continue
        num = float(m.group(1))
        results.append({
            "category": "numeric_limit",
            "value": num,
            "concept": "sleep",
            "unit_kind": "time",
            "assumption": f"time.sleep 等待 {num:g}（单位未声明）",
        })
    # 带单位字面量：2 GiB / 500 ms / 3 次 等
    for m in _UNIT_AFTER_NUM_RE.finditer(text):
        if _in_strings(m.start(), spans):
            continue
        raw_val, unit = float(m.group(1)), m.group(2)
        u = unit.lower()
        if u in ("gib", "gb", "mib", "mb", "kib", "kb", "tib", "tb", "b"):
            kind = "size"
            norm_val = _norm_size(raw_val, u)
            display = _fmt_value(norm_val, "size", "bytes") if norm_val is not None else f"{raw_val:g} {unit}"
        elif u in ("ms", "毫秒", "millisecond", "milliseconds", "s", "秒", "sec", "second", "seconds",
                   "m", "min", "minute", "minutes", "分钟", "h", "hr", "hour", "hours",
                   "天", "day", "days"):
            kind = "time"
            norm_val = _norm_time(raw_val, u)
            display = f"{raw_val:g} {unit}"
        else:
            kind = "count"
            norm_val = raw_val
            display = f"{raw_val:g} {unit}"
        if norm_val is None:
            norm_val = raw_val
        if kind == "size":
            concept = "size"
        elif kind == "time":
            concept = "time"
        else:
            concept = display
        results.append({
            "category": "numeric_limit",
            "value": norm_val,
            "concept": concept,
            "unit_kind": kind,
            "assumption": f"出现带单位数值 {display}",
        })
    return results


def _is_resource_budget_name(name: str) -> bool:
    low = name.lower()
    tokens = set(re.split(r"[_\-]+", low))
    # CONNECTION_TIMEOUT / CACHE_TTL 等是时间边界，归 numeric_limit 而非资源预算
    if tokens & {"timeout", "ttl", "retry", "retries", "lifetime"}:
        return False
    return any(h in low for h in _RESOURCE_NAME_HINTS)


def _infer_unit_from_expr(expr: str) -> tuple[str | None, str]:
    """从表达式里猜单位：2 * 1024**3 视为 size(bytes)；30 视为裸数字。"""
    if "1024" in expr and ("**" in expr or "*" in expr):
        return "size", "bytes"
    return None, ""


def _fmt_value(val: float, unit_kind: str | None, unit_label: str) -> str:
    if unit_kind == "time" and unit_label in ("秒", "s"):
        return f"{val:g} 秒"
    if unit_kind == "count":
        return f"{val:g}"
    if unit_label == "bytes" and unit_kind == "size":
        for threshold, label in ((1024 ** 4, "TiB"), (1000 ** 4, "TB"),
                                 (1024 ** 3, "GiB"), (1000 ** 3, "GB"),
                                 (1024 ** 2, "MiB"), (1000 ** 2, "MB"),
                                 (1024, "KiB"), (1000, "KB")):
            if val >= threshold and val % threshold == 0:
                return f"{int(val // threshold)} {label}"
        return f"{val:g} bytes"
    if unit_label:
        return f"{val:g} {unit_label}"
    return f"{val:g}"


# ---------------------------------------------------------------------------
# 检测器 6: config_default（优先于 numeric_limit）
# ---------------------------------------------------------------------------

_GETENV_RE = re.compile(
    r"""(?:os\.getenv|os\.environ\.get|os\.environ\[)\s*\(?\s*["']([A-Za-z0-9_]+)["']""",
)
_CONFIG_GET_RE = re.compile(r"""(?:config\.get|settings\.get)\s*\(\s*["']([\w.\-]+)["']""")
_DEFAULT_ARG_RE = re.compile(
    r"""(?:config\.get|settings\.get|os\.getenv|os\.environ\.get)\s*\(\s*["'](?P<key>[^"']+)["']\s*,\s*"""
    r"""(?P<default>"(?:[^"\\]|\\.)*"|'(?:[^'\\]|\\.)*'|-?\d+(?:\.\d+)?|True|False|None)\s*\)"""
)


def _clean_default_token(tok: str) -> str:
    t = tok.strip()
    if len(t) >= 2 and t[0] == t[-1] and t[0] in ("'", '"'):
        return t[1:-1]
    return t


def _detect_config_default(line_text: str, file_path: str = "") -> list[dict[str, Any]]:
    text = _strip_inline_comment(line_text, file_path).strip()
    spans = _string_spans(text)
    keys: list[str] = []
    defaults: dict[str, str] = {}
    for m in _GETENV_RE.finditer(text):
        if _in_strings(m.start(), spans):
            continue
        k = m.group(1)
        if k not in keys:
            keys.append(k)
    for m in _CONFIG_GET_RE.finditer(text):
        if _in_strings(m.start(), spans):
            continue
        k = m.group(1)
        if k not in keys:
            keys.append(k)
    if not keys:
        return []
    for dm in _DEFAULT_ARG_RE.finditer(text):
        if _in_strings(dm.start(), spans):
            continue
        defaults[dm.group("key")] = _clean_default_token(dm.group("default"))
    first_default = defaults.get(keys[0])
    if defaults:
        default_part = "，" + "，".join(f"{k} 默认值 {v!r}" for k, v in defaults.items())
    else:
        default_part = ""
    return [{"category": "config_default", "keys": keys, "default": first_default,
             "defaults": defaults,
             "assumption": f"从配置/环境变量读取 {'、'.join(keys)}" + default_part}]


# ---------------------------------------------------------------------------
# 检测器 2/3/4/5/7/8: 关键词类
# ---------------------------------------------------------------------------

_CONCURRENCY_PATTERNS = [
    r"threading\.(Lock|RLock|Semaphore|BoundedSemaphore|Condition)\s*\(",
    r"asyncio\.(Lock|Semaphore|Queue|gather|create_task)\s*\(",
    r"multiprocessing\.",
    r"concurrent\.futures",
    r"queue\.Queue\s*\(",
    r"SELECT\s+.*\s+FOR\s+UPDATE",
    r"\bsynchronized\b",
]
_CACHING_PATTERNS = [
    r"\blru_cache\b", r"\bfunctools\.cache\b", r"@functools\.cache\b",
    r"@cache\b", r"@cached\b", r"cached_property",
    r"cachetools", r"\bredis\b", r"\bmemcached\b",
    r"cache\s*=\s*\{\}", r"\bCache\s*\(",
    # 明确缓存构造/访问：_cache.get(...)、cache["k"]=...、self.cache.xxx
    r"\w*[Cc]ache\w*\s*\.\s*(get|set|put|delete|pop)\s*\(",
    r"\w*[Cc]ache\w*\s*\[\s*[^\]]+\s*\]\s*=",
    r"self\.cache\b",
]
_PERSISTENCE_PATTERNS = [
    r"\bsqlite3\b", r"\bpsycopg", r"\bpymysql\b",
    r"CREATE\s+TABLE|ALTER\s+TABLE|INSERT\s+INTO|DELETE\s+FROM|UPDATE\s+\w+\s+SET",
    r"session\.add\s*\(", r"\.commit\s*\(",
    r"json\.dump\s*\(", r"pickle\.dump\s*\(", r"\.to_csv\s*\(",
    r"open\s*\(.*[,]\s*['\"][wa]b?['\"]", r"\.write_text\s*\(",
]
_BUDGET_KWARG_RE = re.compile(
    r"\b(batch_size|page_size|chunk_size|buffer_size|queue_size|max_workers|max_connections|max_concurrency|rate_limit|rps_limit|qps_limit|throttle)\s*=\s*(\d+(?:\.\d+)?)")
_BUDGET_CONST_RE = re.compile(
    r"(PAGE_SIZE|BATCH_SIZE|CHUNK_SIZE|BUFFER_SIZE|QUEUE_SIZE|MAX_WORKERS|MAX_CONNECTIONS|"
    r"MAX_CONCURRENCY|RATE_LIMIT|RPS_LIMIT|QPS_LIMIT|THROTTLE|QUEUE_LIMIT|BUFFER_LIMIT|"
    r"PAGE_LIMIT|CHUNK_LIMIT|CONNECTION_LIMIT|MAX_PAGE_SIZE|MAX_BATCH_SIZE|MAX_QUEUE_SIZE)"
)
_BUDGET_WORDS = ["rate_limit", "rps_limit", "qps_limit", "throttle"]
_ERROR_FALLBACK_PATTERNS = [
    r"\bfallback\b", r"\breturn\s+default\b", r"忽略错误",
]
_FALLBACK_RETURN_RE = re.compile(r"return\s+(None|\[\]|\{\}|False)\s*$")
_SEC_PATTERNS = [
    r"permission_required", r"login_required", r"requires_auth", r"\bauthenticate\b",
    r"\bauthorize\b", r"check_permission", r"\bis_admin\b", r"current_user",
    r"@csrf", r"\bencrypt\s*\(", r"\bdecrypt\s*\(", r"hashlib\.", r"\bbcrypt\b",
    r"\bredact\s*\(", r"\bmask_\w+\s*\(", r"\bsanitize\s*\(",
    r"\bpassword\b", r"\bsecret\b", r"\bapi_key\b",
]


def _detect_keyword_categories(line_text: str) -> list[str]:
    """返回该行命中的类别列表（不含优先级归并）；跳过字符串字面量内部文本。"""
    cats: list[str] = []
    text = line_text
    spans = _string_spans(text)
    if any(_code_regex_hit(p, text, spans) for p in _CONCURRENCY_PATTERNS):
        cats.append("concurrency")
    if any(_code_regex_hit(p, text, spans, re.IGNORECASE) for p in _CACHING_PATTERNS):
        cats.append("caching")
    if any(_code_regex_hit(p, text, spans, re.IGNORECASE) for p in _PERSISTENCE_PATTERNS):
        cats.append("persistence")
    if _code_regex_hit(_BUDGET_KWARG_RE.pattern, text, spans) or \
       _code_regex_hit(_BUDGET_CONST_RE.pattern, text, spans) or \
       any(_code_substring_hit(w, text, spans) for w in _BUDGET_WORDS):
        cats.append("resource_budget")
    if any(_code_regex_hit(p, text, spans, re.IGNORECASE) for p in _ERROR_FALLBACK_PATTERNS) or \
       _code_substring_hit("忽略错误", text, spans):
        cats.append("error_fallback")
    if any(_code_regex_hit(p, text, spans, re.IGNORECASE) for p in _SEC_PATTERNS):
        cats.append("security_privacy")
    return cats


def _detect_error_fallback_context(hunk_lines: list[dict[str, Any]], idx: int) -> bool:
    """新增 except 行后紧跟新增 pass/return None/[]/{}/False/continue -> error_fallback。"""
    cur = hunk_lines[idx]
    if cur["kind"] != "add":
        return False
    if not re.search(r"\bexcept\b", cur["text"]):
        return False
    # 同行 except ...: pass 也认
    if re.search(r"except[^:]*:\s*(pass|continue)\s*$", cur["text"]):
        return True
    # 后续新增行找吞异常动作
    for nxt in hunk_lines[idx + 1: idx + 8]:
        if nxt["kind"] != "add":
            continue
        t = nxt["text"].strip()
        if re.fullmatch(r"(pass|continue)\b.*", t) or _FALLBACK_RETURN_RE.search(t):
            return True
        # 允许跳过日志/打印/注释等中间行后再找吞异常动作；其它代码行才停止
        if re.match(r"^(?:#|//|(?:log|logger|logging)\.|print\s*\()", t):
            continue
        break
    return False


# ---------------------------------------------------------------------------
# 检测器 9: api_compatibility（hunk 级）
# ---------------------------------------------------------------------------

_DEF_RE = re.compile(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(([^)]*)", re.DOTALL)
_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z_]\w*)\s*[( :]")


def _collect_defs_from_side(hunk_lines: list[dict[str, Any]], side: str) -> dict[str, tuple[str, str, dict]]:
    """按旧/新侧重建公开 def 的完整签名（跨行 def 的续行参数也纳入）。"""
    allowed = ("ctx", "add") if side == "new" else ("ctx", "del")
    seq = [ln for ln in hunk_lines if ln["kind"] in allowed]
    defs: dict[str, tuple[str, str, dict]] = {}
    i = 0
    while i < len(seq):
        ln = seq[i]
        text = ln["text"]
        m = _DEF_RE.match(text)
        if m and not m.group(1).startswith("_"):
            name = m.group(1)
            sig_lines = [text.strip()]
            depth = text.count("(") - text.count(")")
            j = i + 1
            while depth > 0 and j < len(seq) and j <= i + 30:
                nxt = seq[j]["text"]
                if _DEF_RE.match(nxt) and not nxt.startswith((" ", "\t")):
                    break
                sig_lines.append(nxt.strip())
                depth += nxt.count("(") - nxt.count(")")
                j += 1
            sig = re.sub(r"\s+", "", " ".join(sig_lines))
            defs[name] = (sig, text, ln)
            i = j
            continue
        i += 1
    return defs


def _detect_api_compatibility(hunk_lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """同一 hunk 内对比公开 def/ class 的签名变化或删除。"""
    out: list[dict[str, Any]] = []
    del_defs = _collect_defs_from_side(hunk_lines, "old")
    add_defs = _collect_defs_from_side(hunk_lines, "new")
    del_classes: dict[str, dict] = {}
    add_classes: set[str] = set()
    for ln in hunk_lines:
        if ln["kind"] == "del":
            cm = _CLASS_RE.match(ln["text"])
            if cm and not cm.group(1).startswith("_"):
                del_classes[cm.group(1)] = ln
        elif ln["kind"] == "add":
            cm = _CLASS_RE.match(ln["text"])
            if cm and not cm.group(1).startswith("_"):
                add_classes.add(cm.group(1))

    for name, (old_sig, old_text, old_ln) in del_defs.items():
        if name in add_defs:
            new_sig, new_text, new_ln = add_defs[name]
            if old_sig != new_sig:
                out.append({
                    "category": "api_compatibility",
                    "api_name": name,
                    "change": "signature_changed",
                    "old_sig": old_sig,
                    "new_sig": new_sig,
                    "anchor_text": new_text,
                    "anchor_kind": "add",
                    "anchor_line": new_ln,
                    "assumption": f"修改了公开函数 {name} 的签名（兼容性前提）",
                })
        else:
            out.append({
                "category": "api_compatibility",
                "api_name": name,
                "change": "deleted",
                "old_sig": old_sig,
                "anchor_text": old_text,
                "anchor_kind": "del",
                "anchor_line": old_ln,
                "assumption": f"删除了公开接口 {name}",
            })
    for name, text in del_classes.items():
        if name not in add_defs and name not in add_classes and not any(c["api_name"] == name for c in out):
            out.append({
                "category": "api_compatibility",
                "api_name": name,
                "change": "class_deleted",
                "old_sig": "",
                "anchor_text": text,
                "anchor_kind": "del",
                "anchor_line": del_classes[name],
                "assumption": f"删除了公开类 {name}",
            })
    return out


# ---------------------------------------------------------------------------
# 检测器 10: dependency_version（仅清单文件中同名包版本变化）
# ---------------------------------------------------------------------------

_REQ_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*(==|>=|<=|~=|!=|>|<)\s*([A-Za-z0-9_.\-+*]+)")
_DEP_META_KEYS = frozenset({
    "name", "version", "description", "scripts", "main", "module", "types",
    "license", "author", "private", "type", "engines", "workspaces", "edition",
    "publish", "repository", "homepage", "keywords", "files",
})


_NPM_SEMVER_RE = re.compile(r"^\s*(?:[~^<>]=?|=)?\s*v?\d+(?:\.\d+){0,2}(?:[-+][\w.\-]+)?\s*$|^\s*(?:\*|latest|next)\s*$")


def _dep_entry_from_line(file_path: str, text: str) -> tuple[str, str] | None:
    """从依赖清单行解析 (包名, 版本约束)；支持 requirements/package.json/go.mod/Cargo.toml/pyproject。"""
    stripped = text.strip()
    if not stripped or stripped.startswith(("#", "//")):
        return None
    low = file_path.lower()
    if low.endswith("package.json"):
        m = re.match(r'^"([^"]+)"\s*:\s*"([^"]+)"', stripped)
        if m and m.group(1) not in _DEP_META_KEYS and _NPM_SEMVER_RE.match(m.group(2)):
            return m.group(1), m.group(2)
        return None
    if low.endswith("go.mod"):
        m = re.match(r"^(?:require\s+)?([A-Za-z0-9_.\-/]+)\s+(v[0-9][^\s]*)", stripped)
        return (m.group(1), m.group(2)) if m else None
    if low.endswith("cargo.toml"):
        inline = re.match(
            r'^([A-Za-z0-9_\-]+)\s*=\s*\{[^}]*\bversion\s*=\s*"([^"]+)"', stripped)
        if inline and inline.group(1) not in _DEP_META_KEYS:
            return inline.group(1), inline.group(2)
        m = re.match(r'^([A-Za-z0-9_\-]+)\s*=\s*"([^"]+)"', stripped)
        if m and m.group(1) not in _DEP_META_KEYS:
            return m.group(1), m.group(2)
        return None
    if low.endswith("pyproject.toml"):
        m = re.match(
            r"""^["']([A-Za-z0-9_.\-]+)(?:\[[^\]]*\])?\s*([<>=!~^][^"']*)["']\s*,?$""",
            stripped,
        )
        if m:
            return m.group(1), m.group(2).strip()
        m = re.match(r'^([A-Za-z0-9_.\-]+)\s*=\s*["\']([^"\']+)["\']', stripped)
        if m and m.group(1) not in _DEP_META_KEYS:
            return m.group(1), m.group(2)
        return None
    if stripped.startswith("-"):
        return None
    m = _REQ_LINE_RE.match(stripped)
    if m:
        return m.group(1), f"{m.group(2)}{m.group(3)}"
    return None


def _detect_dependency_version(file_path: str, hunk_lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not _DEP_FILE_RE.search(file_path):
        return []
    out: list[dict[str, Any]] = []
    del_pkgs: dict[str, tuple[str, dict]] = {}
    add_pkgs: dict[str, tuple[str, dict]] = {}
    cargo_section: str | None = None
    is_cargo = file_path.lower().endswith("cargo.toml")
    for ln in hunk_lines:
        text = ln["text"].strip()
        if is_cargo and text.startswith("[") and text.endswith("]"):
            cargo_section = text[1:-1].strip()
            continue
        entry = None
        if is_cargo and cargo_section:
            sec = cargo_section
            if sec.startswith("dependencies.") or ".dependencies." in sec:
                pkg = sec.rsplit("dependencies.", 1)[-1].strip()
                vm = re.match(r'^version\s*=\s*"([^"]+)"', text)
                if pkg and vm:
                    entry = (pkg, vm.group(1))
        if entry is None:
            entry = _dep_entry_from_line(file_path, ln["text"])
        if not entry:
            continue
        if ln["kind"] == "del":
            del_pkgs[entry[0]] = (entry[1], ln)
        elif ln["kind"] == "add":
            add_pkgs[entry[0]] = (entry[1], ln)
    for pkg, (old_constraint, old_ln) in del_pkgs.items():
        if pkg in add_pkgs:
            new_constraint, new_ln = add_pkgs[pkg]
            if old_constraint != new_constraint:
                out.append({
                    "category": "dependency_version",
                    "pkg": pkg,
                    "old_constraint": old_constraint,
                    "new_constraint": new_constraint,
                    "anchor_line": new_ln,
                    "assumption": f"依赖 {pkg} 的版本约束从 {old_constraint} 改为 {new_constraint}（版本边界前提）",
                })
    return out


# ---------------------------------------------------------------------------
# 主扫描：scan_assumptions(pack)
# ---------------------------------------------------------------------------


def scan_assumptions(pack: dict[str, Any]) -> dict[str, Any]:
    """对 fresh-eyes pack 执行 10 类静态信号扫描，产出候选账本。

    输入为 build_pack 产物（materials 含 requirement/diff/constraints）。
    """
    materials = pack.get("materials", {})
    requirement = str(materials.get("requirement", ""))
    constraints = str(materials.get("constraints", ""))
    diff_text = str(materials.get("diff", ""))
    spec_text = requirement + "\n" + constraints

    try:
        files = parse_unified_diff(diff_text)
    except ValueError as exc:
        return {"success": False, "error": str(exc)[:300]}
    if not has_any_hunk(files):
        return {"success": False, "error": "无法从 diff 中解析到任何 hunk（@@ 头缺失或格式非法）"}

    candidates: list[dict[str, Any]] = []
    scan_notes: list[str] = []
    stated_suppressed = 0
    occupied: set[tuple[str, str, int]] = set()  # (file, side, line_no) 已被真正产出的候选占用
    hunk_level_candidates: list[dict[str, Any]] = []

    # 全 diff 维度的公开符号增删集合：跨 hunk/跨文件的“移动/重命名重排”不算删除
    global_added_defs: set[str] = set()
    global_added_classes: set[str] = set()
    for f in files:
        for hunk in f["hunks"]:
            for ln in hunk["lines"]:
                if ln["kind"] == "add":
                    dm = _DEF_RE.match(ln["text"])
                    if dm and not dm.group(1).startswith("_"):
                        global_added_defs.add(dm.group(1))
                    cm = _CLASS_RE.match(ln["text"])
                    if cm and not cm.group(1).startswith("_"):
                        global_added_classes.add(cm.group(1))

    for f in files:
        file_path = f["file"] or ""
        if _is_test_path(file_path):
            scan_notes.append(f"跳过测试路径：{file_path}")
            continue
        # hunk 级：api_compatibility / dependency_version 先收集
        for h_idx, hunk in enumerate(f["hunks"]):
            for api in _detect_api_compatibility(hunk["lines"]):
                if api.get("change") == "deleted" and api.get("api_name") in global_added_defs:
                    continue
                if api.get("change") == "class_deleted" and api.get("api_name") in global_added_classes:
                    continue
                hunk_level_candidates.append({**api, "file": file_path, "hunk_index": h_idx})
            for dep in _detect_dependency_version(file_path, hunk["lines"]):
                hunk_level_candidates.append({**dep, "file": file_path, "hunk_index": h_idx})

        # 行级检测
        for h_idx, hunk in enumerate(f["hunks"]):
            lines = hunk["lines"]
            in_doc_quote: str | None = None
            for idx, ln in enumerate(lines):
                if ln["kind"] != "add":
                    continue
                raw_text = ln["text"]
                stripped_raw = raw_text.strip()
                if in_doc_quote is not None:
                    if in_doc_quote in raw_text:
                        in_doc_quote = None
                    continue
                if stripped_raw.startswith(('"""', "'''")):
                    q = stripped_raw[:3]
                    if raw_text.count(q) == 1:
                        in_doc_quote = q
                    continue
                raw_code = _strip_inline_comment(raw_text, file_path)
                if _is_pure_comment_line(raw_code, file_path) or not raw_code.strip():
                    continue
                line_no = ln["new_no"]
                if line_no is None:
                    continue

                hit_categories: list[str] = []
                meta: dict[str, Any] = {}

                # config_default 优先
                cfg_hits = _detect_config_default(raw_code, file_path)
                if cfg_hits:
                    hit_categories.append("config_default")
                    meta["config"] = cfg_hits[0]

                # numeric_limit：仅当非 config_default 优先行时评估
                if "config_default" not in hit_categories:
                    num_hits = _detect_numeric_limit(raw_code, file_path)
                    if num_hits:
                        hit_categories.append("numeric_limit")
                        meta["numeric"] = num_hits[0]

                # 关键词类（不使用行尾注释内容）
                kw_cats = _detect_keyword_categories(raw_code)
                hit_categories.extend(c for c in kw_cats if c not in hit_categories)

                # error_fallback 上下文（except 后紧跟吞异常动作）
                if _detect_error_fallback_context(lines, idx):
                    if "error_fallback" not in hit_categories:
                        hit_categories.append("error_fallback")

                if not hit_categories:
                    continue
                chosen = _pick_priority(hit_categories)
                if chosen is None:
                    continue
                line_key = (file_path, "new", line_no)
                if line_key in occupied:
                    continue

                cand = _build_candidate(
                    chosen, meta, raw_text, file_path, h_idx, line_no,
                    spec_text, requirement,
                )
                if cand is None:
                    continue
                if cand["spec_status"] == "STATED":
                    stated_suppressed += 1
                    scan_notes.append(
                        f"STATED 抑制：{cand['anchor']} [{cand['category']}] {cand['assumption']}"
                    )
                    continue
                # 仅真正产出候选时占用锚点；STATED 抑制行不阻塞同位置的其它信号
                occupied.add(line_key)
                candidates.append(cand)

    # hunk 级候选追加（跳过已被行级占用的 line）
    hunk_level_candidates.sort(key=lambda c: (c["file"], c["hunk_index"]))
    for hc in hunk_level_candidates:
        ln = hc.get("anchor_line")
        anchor_kind = hc.get("anchor_kind", "add")
        if anchor_kind == "add":
            line_no = ln["new_no"] if ln else None
            side = "new"
            quote = (ln or {}).get("text", "")
        else:
            line_no = ln["old_no"] if ln else None
            side = "old"
            quote = ((ln or {}).get("text", "").lstrip("-")).strip()
        line_key = (hc["file"], side, line_no)
        if line_no is None or line_key in occupied:
            continue
        if anchor_kind == "add" and _is_pure_comment_line(quote, hc["file"]):
            continue
        cand = _build_hunk_candidate(hc, quote, hc["file"], hc["hunk_index"], side, line_no, spec_text)
        if cand is None:
            continue
        if cand["spec_status"] == "STATED":
            stated_suppressed += 1
            scan_notes.append(f"STATED 抑制：{cand['anchor']} [{cand['category']}] {cand['assumption']}")
            continue
        occupied.add(line_key)
        candidates.append(cand)

    candidates.sort(key=lambda c: c["id"])
    # 重编号保证 A1..An 连续
    for i, c in enumerate(candidates, start=1):
        c["id"] = f"A{i}"

    open_questions = [c["question_to_author"] for c in candidates]
    summary = _build_summary(candidates, stated_suppressed)
    ledger_md = render_ledger_md(candidates, summary, scan_notes)

    return {
        "success": True,
        "candidates": candidates,
        "open_questions": open_questions,
        "summary": summary,
        "ledger_md": ledger_md,
        "scan_notes": scan_notes,
        "pack_id": pack.get("pack_hash") or pack.get("pack_id"),
    }


def _build_candidate(category: str, meta: dict, raw_text: str, file_path: str,
                     h_idx: int, line_no: int, spec_text: str, requirement: str) -> dict | None:
    quote = raw_text.strip()
    if category == "config_default":
        info = meta.get("config", {})
        keys = info.get("keys", [])
        defaults = info.get("defaults", {})
        # token-concepts：key 拆词
        tokens: list[str] = []
        for k in keys:
            tokens.extend(re.split(r"[_\-\.]+", k.lower()))
        stated_kws = [k for k in keys] + tokens + _CONFIG_STATED
        ev = _find_spec_evidence(spec_text, stated_kws)
        mentions_config = _contains_any(spec_text, _CONFIG_STATED)
        mentions_key = bool(_find_spec_evidence(spec_text, keys + tokens))
        if _contains_any(spec_text, _CONFIG_CONTRADICTED) or _has_negated_requirement(
            spec_text, ["环境变量", "默认值", "config", "env", "读取配置", "使用配置"] + keys + tokens
        ):
            status = "CONTRADICTED"
            ev = ev or _find_spec_evidence(spec_text, _CONFIG_CONTRADICTED) or _find_spec_evidence(
                spec_text, ["环境变量", "配置", "默认值"] + keys + tokens)
            why = "需求明确说不读取环境变量/不使用配置，但实现依赖配置读取前提"
            q = f"需求声明『{_spec_snippet(spec_text)}』，为何仍从 {keys[0]} 读取配置？该默认值来源是否仍需确认？"
        elif mentions_config and mentions_key:
            # 需求既提到配置/环境变量概念，也提到该 key（或其 token）-> STATED
            status = "STATED"
            why = "需求已声明配置/环境变量前提"
            q = ""
        else:
            status = "UNSTATED"
            why = "实现默认从环境变量/配置读取，但需求未声明该配置前提"
            if defaults:
                default_desc = "，".join(f"{k} 默认值 {v!r}" for k, v in defaults.items())
                q = f"{keys[0] if keys else '该配置项'} 的配置来源与 {default_desc} 是否在需求预期内？未配置该环境变量时的行为是否可接受？"
            else:
                q = f"{keys[0] if keys else '该配置项'} 的配置来源是否在需求预期内？未配置该环境变量时的行为是否可接受？"
        return {
            "id": "", "category": "config_default",
            "assumption": info.get("assumption", f"从配置读取 {keys[0]}"),
            "rule": "config_default",
            "file": file_path, "hunk_index": h_idx, "side": "new", "line_no": line_no,
            "anchor": f"{file_path}#L{line_no}", "diff_quote": quote,
            "spec_status": status, "spec_evidence": ev if status in ("STATED", "CONTRADICTED") else None,
            "severity": "medium", "question_to_author": q, "why_candidate": why,
        }

    if category == "numeric_limit":
        info = meta.get("numeric", {})
        val = info.get("value")
        concept = info.get("concept", "")
        unit_kind = info.get("unit_kind")
        status, ev, why, q = _judge_numeric(concept, val, unit_kind, spec_text)
        if status is None:
            return None  # 不可算且非明显边界 -> 不报
        return {
            "id": "", "category": "numeric_limit",
            "assumption": info.get("assumption", f"数值边界 {concept}"),
            "rule": "numeric_limit",
            "file": file_path, "hunk_index": h_idx, "side": "new", "line_no": line_no,
            "anchor": f"{file_path}#L{line_no}", "diff_quote": quote,
            "spec_status": status, "spec_evidence": ev,
            "severity": "high" if status == "CONTRADICTED" else "medium",
            "question_to_author": q, "why_candidate": why,
        }

    if category == "concurrency":
        status, ev = _judge_binary_concept(spec_text, _LOCK_STATED, _LOCK_CONTRADICTED,
                                           ["锁", "Lock", "互斥", "并发", "并发控制"])
        if status == "STATED":
            why = "需求已声明锁/并发安全前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求明确不需要锁/并发控制，但实现引入了锁/并发原语"
            q = f"需求声明不引入并发控制，此处 {quote[:60]} 的锁/并发原语是否为多余引入？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认引入锁/并发控制，需求未声明并发安全前提（仅泛泛提及并发不算已声明）"
            q = f"此处使用锁/并发原语（{quote[:60]}）的并发安全前提是需求要求的吗？线程模型是否如实现假设？"
        return _mk_candidate("concurrency", status, ev, why, q, quote, file_path, h_idx, line_no,
                             "实现引入并发/锁原语，需求未声明相应前提" if status == "UNSTATED" else why,
                             "medium" if status == "UNSTATED" else "high")

    if category == "caching":
        status, ev = _judge_binary_concept(spec_text, _CACHE_STATED, _CACHE_CONTRADICTED, ["缓存", "cache"])
        if status == "STATED":
            why = "需求已声明缓存前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求明确禁用/不使用缓存，但实现引入缓存"
            q = f"需求声明不使用缓存，此处 {quote[:60]} 的缓存是否应移除？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认引入缓存/记忆化，需求未声明缓存及一致性前提"
            q = f"此处缓存（{quote[:60]}）的命中/失效策略是否在需求预期内？缓存过期与数据一致性要求是什么？"
        return _mk_candidate("caching", status, ev, why, q, quote, file_path, h_idx, line_no, why,
                             "medium" if status == "UNSTATED" else "high")

    if category == "persistence":
        status, ev = _judge_binary_concept(spec_text, _PERSIST_STATED, _PERSIST_CONTRADICTED,
                                           ["保存", "持久化", "存储", "数据库", "文件", "落盘", "写入", "数据"])
        if status == "STATED":
            why = "需求已声明持久化/保存前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求明确不写文件/不持久化，但实现引入了写操作"
            q = f"需求声明不持久化，此处 {quote[:60]} 的写操作是否应移除？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认引入持久化/写入，需求未声明落盘前提"
            q = f"此处持久化操作（{quote[:60]}）是否在需求预期内？写入失败/重试语义是否需要明确？"
        return _mk_candidate("persistence", status, ev, why, q, quote, file_path, h_idx, line_no, why,
                             "medium" if status == "UNSTATED" else "high")

    if category == "resource_budget":
        status, ev = _judge_binary_concept(spec_text, _BUDGET_STATED, _BUDGET_CONTRADICTED,
                                           ["分页", "批量", "缓冲", "并发", "限速", "限流", "页码"])
        if status == "STATED":
            why = "需求已声明分页/批量/预算前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求明确不分页/无并发/不限流，但实现设置了预算限制"
            q = f"需求声明不做此限制，此处 {quote[:60]} 的预算参数是否应移除？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认设置批量/分页/缓冲预算，需求未声明该预算值及依据"
            q = f"此处预算参数（{quote[:60]}）的取值依据是什么？超限行为（截断/报错/降级）是否已定义？"
        return _mk_candidate("resource_budget", status, ev, why, q, quote, file_path, h_idx, line_no, why,
                             "medium" if status == "UNSTATED" else "high")

    if category == "error_fallback":
        status, ev = _judge_binary_concept(spec_text, _FALLBACK_STATED, _FALLBACK_CONTRADICTED,
                                           ["降级", "兜底", "报错", "异常"])
        if status == "STATED":
            why = "需求已声明降级/兜底前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求明确失败必须报错/不得吞异常，但实现吞异常或返回默认值"
            q = f"需求声明失败必须报错，此处 {quote[:60]} 是否应改为向上抛出？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认吞异常/返回默认值，需求未声明降级策略（泛泛『处理错误』不算已声明）"
            q = f"此处异常被 {quote[:40]} 处理，失败时的可观测性与重试语义是否需要明确？"
        return _mk_candidate("error_fallback", status, ev, why, q, quote, file_path, h_idx, line_no, why,
                             "medium" if status == "UNSTATED" else "high")

    if category == "security_privacy":
        status, ev = _judge_binary_concept(spec_text, _SEC_STATED, _SEC_CONTRADICTED,
                                           ["权限", "鉴权", "登录", "管理员", "加密", "脱敏"])
        if status == "STATED":
            why = "需求已声明权限/安全前提"
            q = ""
        elif status == "CONTRADICTED":
            why = "需求声明公开访问/无需鉴权，但实现加了权限或加密限制"
            q = f"需求声明公开访问，此处 {quote[:60]} 的限制是否应移除？请确认。"
        else:
            status = "UNSTATED"
            why = "实现默认引入权限/鉴权/加密前提，需求未声明访问控制要求"
            q = f"此处 {quote[:40]} 的权限/安全控制是需求本意吗？默认拒绝还是默认放行？"
        return _mk_candidate("security_privacy", status, ev, why, q, quote, file_path, h_idx, line_no, why,
                             "medium" if status == "UNSTATED" else "high")

    return None


def _mk_candidate(category: str, status: str, ev: dict | None, why: str, q: str,
                  quote: str, file_path: str, h_idx: int, line_no: int,
                  assumption: str, severity: str) -> dict:
    return {
        "id": "", "category": category,
        "assumption": assumption,
        "rule": category,
        "file": file_path, "hunk_index": h_idx, "side": "new", "line_no": line_no,
        "anchor": f"{file_path}#L{line_no}", "diff_quote": quote.strip(),
        "spec_status": status, "spec_evidence": ev if status in ("STATED", "CONTRADICTED") else None,
        "severity": severity, "question_to_author": q, "why_candidate": why,
    }


def _find_spec_evidence_for_concept(spec_text: str, trigger_kws: list[str],
                                    concept_kw: list[str]) -> dict | None:
    """找同一子句里同时出现 trigger 前提与 concept 关键词的行。

    避免“不限制返回条数。请求超时设为 30 秒。”把另一句的“不限制”误套到 timeout 上。
    """
    for idx, line in enumerate(_spec_lines(spec_text)):
        for sentence in re.split(r"[。；;！？!?，,]", line):
            low = sentence.lower()
            if _contains_any(low, trigger_kws) and any(_term_in_text(k, low) for k in concept_kw):
                return {"line_no": idx, "quote": line.strip()[:200]}
    return None


def _judge_numeric(concept: str, val: float | None, unit_kind: str | None,
                   spec_text: str) -> tuple[str | None, dict | None, str, str]:
    """返回 (status|None, evidence, why, question)。status None 表示不报。"""
    concept_kw = _concept_keywords(concept)
    no_limit_ev = _find_spec_evidence_for_concept(spec_text, _LIMIT_NO_VALUE, concept_kw)
    if val is None:
        # 不可算但明显是边界声明 -> UNRESOLVED
        return ("UNRESOLVED", None,
                "实现声明了边界但表达式不可静态求值，无法判断是否与需求一致",
                f"{concept} 的边界值无法静态确认，请作者说明该值的含义与需求出处。")

    # 单位规范化后的目标值
    target = val
    if unit_kind == "size":
        target = val  # 已按 bytes 求值（2*1024**3）
    if unit_kind == "time" and concept in ("timeout", "ttl"):
        target = val  # 无单位按数字比；需求带单位时由 _find_spec_numeric 处理

    # CONTRADICTED: 需求说无上限但代码设上限
    if no_limit_ev and val > 0 and (unit_kind == "size" or _concept_mentions_limit(concept)):
        return ("CONTRADICTED", no_limit_ev,
                "需求明确『无上限/不限制』，但实现设置了数值上限",
                f"需求声明不限制大小，此处 {concept}={val:g} 的上限是否与需求冲突？")

    # 需求同概念：数值一致 -> STATED；不一致 -> CONTRADICTED；提到但无数值 -> UNSTATED
    ev_same = _find_spec_evidence(spec_text, concept_kw)
    if _find_spec_numeric(spec_text, concept_kw, target):
        ev = _find_spec_evidence(spec_text, concept_kw)
        return ("STATED", ev, "需求已声明同一概念与数值", "")
    if ev_same is not None:
        # 有概念词但无数值匹配
        if _spec_has_other_value(spec_text, concept_kw, target):
            ev = _find_spec_numeric_line(spec_text, concept_kw)
            return ("CONTRADICTED", ev,
                    "需求声明了同一概念但数值与实现不一致",
                    f"需求中的 {concept} 数值与实现的 {val:g} 不一致，以哪个为准？")
        return ("UNSTATED", None,
                "需求提到该概念但未给数值，实现自行设定了边界",
                f"{concept}={val:g} 的取值依据是什么？需求未给出该数值。")
    return ("UNSTATED", None,
            "需求未提及该概念，实现默认设定了数值边界",
            f"{concept}={val:g} 是否为需求预期内的边界？需求未声明。")


def _concept_keywords(concept: str) -> list[str]:
    """把概念名（如 max_retries / MAX_UPLOAD_SIZE / timeout）拆成需求侧检索词。

    规则：按 _ 拆 token，逐 token 映射；复合概念（max_retries）同时保留子概念词
    （retry -> 重试/retry），避免被 max 一词吞掉。
    """
    low = concept.lower()
    kws: list[str] = []
    # 单位词
    for unit, words in (("gib", ["GiB"]), ("gb", ["GB"]), ("mib", ["MiB"]), ("mb", ["MB"]),
                        ("kib", ["KiB"]), ("kb", ["KB"]), ("tib", ["TiB"]), ("tb", ["TB"])):
        if low.endswith(unit) or f"_{unit}" in low or f"_{unit}_" in low:
            kws.append(unit)
    # 概念 token 映射（长词优先，避免 max 抢先匹配 max_retries 而丢 retry）
    mapping = {
        "retries": ["重试", "retry", "retries"],
        "retry": ["重试", "retry"],
        "timeout": ["超时", "timeout", "时间"],
        "ttl": ["过期", "ttl", "失效", "lifetime"],
        "threshold": ["阈值", "threshold"],
        "upload": ["上传", "upload"],
        "download": ["下载", "download"],
        "size": ["大小", "尺寸", "size", "容量", "capacity", "字节",
                 "GB", "GiB", "MB", "MiB", "KB", "KiB", "TB", "TiB"],
        "limit": ["限制", "上限", "limit"],
        "max": ["最大", "上限", "max", "maximum"],
        "min": ["最小", "下限", "min", "minimum"],
        "sleep": ["等待", "sleep", "休眠"],
        "time": ["时间", "超时", "等待", "耗时", "延迟", "间隔", "time", "timeout",
                 "latency", "delay", "interval", "分钟", "秒", "毫秒", "ms", "min",
                 "hr", "hour", "小时", "天", "day"],
        "depth": ["深度", "depth", "层数"],
        "lifetime": ["生命周期", "lifetime", "寿命"],
        "capacity": ["容量", "capacity"],
        "budget": ["预算", "budget", "配额"],
    }
    tokens = re.split(r"[_\-]+", low)
    for token in tokens:
        if not token:
            continue
        # 长词优先：token 本身或去掉 max/min 前缀后的子 token
        candidates = [token]
        if token.startswith("max_") or token.startswith("min_"):
            candidates.append(token.split("_", 1)[1])
        for cand in candidates:
            if cand in mapping:
                kws.extend(mapping[cand])
    if not kws:
        kws = [concept]
    # 去重保序
    seen = set()
    result = []
    for k in kws:
        if k not in seen:
            seen.add(k)
            result.append(k)
    return result


def _concept_mentions_limit(concept: str) -> bool:
    """概念名是否语义上属于『大小/数量上限』（可与『无上限』声明冲突）。"""
    low = concept.lower()
    return any(t in low for t in ("size", "limit", "capacity", "max", "budget", "count", "retry", "retries", "timeout", "ttl", "threshold"))


def _spec_has_other_value(spec_text: str, concept_kw: list[str], target: float) -> bool:
    """需求中提到概念且带数值，但与 target 不同（单位按换算后比较；按句限定概念）。"""
    num_re = re.compile(
        r"(\d+(?:\.\d+)?)\s*(GiB|GB|MiB|MB|KiB|KB|TiB|TB|ms|毫秒|milliseconds?|seconds?|sec|s|秒|"
        r"minutes?|min|分钟|m|hours?|hr|h|小时|days?|天|B|次)?",
        re.IGNORECASE,
    )
    for _idx, _line, sentence in _iter_spec_sentences(spec_text):
        low = sentence.lower()
        if not any(_term_in_text(k, low) for k in concept_kw):
            continue
        for m in num_re.finditer(sentence):
            val = float(m.group(1))
            unit = m.group(2) or ""
            cands: list[float | None] = []
            if unit:
                cands.append(_norm_size(val, unit))
                cands.append(_norm_time(val, unit))
                if all(c is None for c in cands):
                    cands.append(val)
            else:
                cands.append(val)
            for c in cands:
                if c is not None and not math.isclose(c, target, rel_tol=1e-9):
                    return True
    return False


def _find_spec_numeric_line(spec_text: str, concept_kw: list[str]) -> dict | None:
    for idx, line, sentence in _iter_spec_sentences(spec_text):
        low = sentence.lower()
        if any(_term_in_text(k, low) for k in concept_kw) and re.search(r"\d", sentence):
            return {"line_no": idx, "quote": line.strip()[:200]}
    return None


def _judge_binary_concept(spec_text: str, stated_kws: list[str], contradicted_kws: list[str],
                          fallback_kws: list[str]) -> tuple[str, dict | None]:
    """STATED / CONTRADICTED / UNSTATED 三态判定（概念级）。"""
    if _contains_any(spec_text, contradicted_kws):
        return ("CONTRADICTED", _find_spec_evidence(spec_text, contradicted_kws))
    # 反向前提：如“不需要缓存/无需加锁/不要写文件/无需权限校验”，避免误判 STATED
    if _has_negated_requirement(spec_text, fallback_kws):
        ev = _find_spec_evidence(spec_text, list(fallback_kws) + list(contradicted_kws))
        return ("CONTRADICTED", ev)
    ev = _find_spec_evidence(spec_text, stated_kws)
    if ev is not None:
        return ("STATED", ev)
    return ("UNSTATED", None)


def _build_hunk_candidate(hc: dict, quote: str, file_path: str, h_idx: int,
                          side: str, line_no: int, spec_text: str) -> dict | None:
    if hc["category"] == "api_compatibility":
        name = hc["api_name"]
        change = hc["change"]
        ev_contradict = _find_spec_evidence(spec_text, _COMPAT_STATED_CHANGE)
        # 只有明确否定“兼容/backward compatible”才算免除兼容承诺；
        # “不得删除旧接口/不修改接口”是要求保留兼容，不能被当成免除。
        compat_negated = _has_negated_requirement(
            spec_text, ["兼容", "compatib", "backward compatible"]
        )
        ev_stated = _find_spec_evidence(spec_text, [name] + _API_CHANGE_STRONG)
        change_stated = _api_change_positive(spec_text) or _api_name_change_cooccur(spec_text, name)
        if not change_stated and _API_ADD_PARAM_RE.search(spec_text):
            # “给 parse 加 page 参数”类表述：提及函数名 + 加参数句式即视为声明该签名变化
            if re.search(rf"\b{re.escape(name)}\b", spec_text):
                change_stated = True
        if compat_negated and not change_stated:
            # 需求明确说“不要求向后兼容/not backward compatible”：接口变化不算违背兼容承诺
            change_stated = True
            ev_stated = ev_stated or _find_spec_evidence(
                spec_text, ["兼容", "compatib", "backward compatible"]
            )
        if not change_stated and ev_stated is None:
            ev_stated = _find_spec_evidence(spec_text, [name])
        if ev_contradict is not None and not change_stated:
            status = "CONTRADICTED"
            ev = ev_contradict
            why = "需求声明保持兼容/不破坏接口，但实现改变了公开签名或删除公开接口"
            q = f"需求声明保持兼容，但此处 {hc['assumption']}，是否确实可以破坏兼容？"
        elif change_stated:
            status = "STATED"
            ev = ev_stated
            why = "需求已声明该接口变化" if not compat_negated else "需求明确不要求保持向后兼容"
            q = ""
        else:
            status = "UNSTATED"
            ev = None
            why = f"实现{'改变了' if change != 'deleted' else '删除了'}公开接口 {name}，需求未声明接口兼容性前提"
            q = f"{hc['assumption']}：调用方是否已知晓此变化？兼容性策略是什么？"
        return {
            "id": "", "category": "api_compatibility",
            "assumption": hc["assumption"],
            "rule": "api_compatibility",
            "file": file_path, "hunk_index": h_idx, "side": side, "line_no": line_no,
            "anchor": f"{file_path}#L{line_no}", "diff_quote": quote.strip(),
            "spec_status": status, "spec_evidence": ev if status in ("STATED", "CONTRADICTED") else None,
            "severity": "high" if status == "CONTRADICTED" else "medium",
            "question_to_author": q, "why_candidate": why,
        }
    if hc["category"] == "dependency_version":
        pkg = hc["pkg"]
        new_constraint = hc["new_constraint"]
        ev_contradict_or_stated = _find_spec_evidence(spec_text, [pkg])
        status = "UNSTATED"
        ev = None
        why = f"实现变更了已有依赖 {pkg} 的版本约束（{hc['old_constraint']} -> {new_constraint}），需求未声明版本边界前提"
        q = f"依赖 {pkg} 从 {hc['old_constraint']} 改为 {new_constraint}：新版本下限/上界假设是什么？为何需要变更？"
        if ev_contradict_or_stated is not None:
            quote_line = ev_contradict_or_stated["quote"]
            low = quote_line.lower()
            # 需求提到版本约束
            if _mentions_version_of_pkg(quote_line, pkg, new_constraint):
                status = "STATED"
                ev = ev_contradict_or_stated
                why = "需求已声明该包与版本约束"
                q = ""
            elif re.search(r"\d+\.\d+", quote_line):
                # 提到版本但不同
                status = "CONTRADICTED"
                ev = ev_contradict_or_stated
                why = f"需求固定/声明了 {pkg} 的版本，但实现改为 {new_constraint}"
                q = f"需求声明 {pkg} 版本为『{quote_line[:60]}』，与实现 {new_constraint} 冲突，以哪个为准？"
        return {
            "id": "", "category": "dependency_version",
            "assumption": hc["assumption"],
            "rule": "dependency_version",
            "file": file_path, "hunk_index": h_idx, "side": side, "line_no": line_no,
            "anchor": f"{file_path}#L{line_no}", "diff_quote": quote.strip(),
            "spec_status": status, "spec_evidence": ev if status in ("STATED", "CONTRADICTED") else None,
            "severity": "high" if status == "CONTRADICTED" else "medium",
            "question_to_author": q, "why_candidate": why,
        }
    return None


def _mentions_name_change(spec_text: str, name: str) -> bool:
    return bool(re.search(rf"\b{re.escape(name)}\b", spec_text)) and _contains_any(
        spec_text, _API_CHANGE_STRONG)


def _api_change_positive(spec_text: str) -> bool:
    """是否存在未被否定的接口变化强声明（避免“不得删除旧接口/不修改接口”被当成已声明变化）。"""
    neg_before_re = re.compile(
        r"(?:不|未|勿|非|没|禁止|无需|不得|不要|不能|不可|没有|without|not|never|no)"
        r"[^。；;，,\.!\?！？]{0,8}$",
        re.IGNORECASE,
    )
    for line in _spec_lines(spec_text):
        for term in _API_CHANGE_STRONG:
            if re.fullmatch(r"[A-Za-z0-9_ ]+", term):
                pat = re.compile(r"(?<![A-Za-z0-9_])" + re.escape(term) + r"(?![A-Za-z0-9_])", re.I)
            else:
                pat = re.compile(re.escape(term), re.I)
            for m in pat.finditer(line):
                # 取同一子句内该词之前的片段，检查是否被否定（如“不修改接口/不得删除旧接口”）
                raw_prefix = line[max(0, m.start() - 24):m.start()]
                prefix = re.split(r"[。；;，,\.!\?！？]", raw_prefix)[-1]
                if _NEG_WORD_RE.search(prefix) or neg_before_re.search(prefix):
                    continue
                return True
    return False


def _api_name_change_cooccur(spec_text: str, name: str) -> bool:
    """弱动词与函数名在同一行共现，且该行不是否定兼容句（如『不改变接口』）。"""
    name_re = re.compile(rf"\b{re.escape(name)}\b")
    neg_words = ("不改变", "不要改变", "不得改变", "保持", "不破坏", "不变",
                 "不修改", "不要修改", "不得修改", "不改", "不删除", "不得删除",
                 "不要删除", "保留旧")
    for line in _spec_lines(spec_text):
        if not name_re.search(line):
            continue
        if any(neg in line for neg in neg_words):
            continue
        if any(v in line for v in _API_CHANGE_WEAK_VERBS):
            return True
    return False


def _mentions_version_of_pkg(quote_line: str, pkg: str, new_constraint: str) -> bool:
    """需求行是否声明了与 new_constraint 一致的版本。"""
    m = _REQ_LINE_RE.match(quote_line.strip())
    if m:
        return f"{m.group(2)}{m.group(3)}" == new_constraint
    # 自由文本：直接找约束串或 >=x.y
    ver = re.sub(r"^[<>=!~]+", "", new_constraint)
    return ver in quote_line and (new_constraint in quote_line or re.search(rf"{re.escape(ver)}", quote_line))


def _spec_snippet(spec_text: str) -> str:
    for line in _spec_lines(spec_text):
        if _contains_any(line, _CONFIG_CONTRADICTED):
            return line.strip()[:60]
    return ""


# ---------------------------------------------------------------------------
# summary / ledger 渲染
# ---------------------------------------------------------------------------


def _build_summary(candidates: list[dict], stated_suppressed: int) -> dict[str, Any]:
    by_category = {c: 0 for c in CATEGORY_ORDER}
    unstated = contradicted = unresolved = 0
    for c in candidates:
        by_category[c["category"]] = by_category.get(c["category"], 0) + 1
        st = c["spec_status"]
        if st == "UNSTATED":
            unstated += 1
        elif st == "CONTRADICTED":
            contradicted += 1
        elif st == "UNRESOLVED":
            unresolved += 1
    return {
        "signals_detected": len(candidates) + stated_suppressed,
        "stated_suppressed": stated_suppressed,
        "candidates": len(candidates),
        "unstated": unstated,
        "contradicted": contradicted,
        "unresolved": unresolved,
        "by_category": by_category,
    }


LEDGER_TITLE = "零历史假设账本（候选信号，需作者确认）"
LEDGER_FOOTER = "仅列未声明/冲突前提候选，不判断是否越界、不评质量、不替代人工决定"
LEDGER_EMPTY_NOTE = "未发现由静态信号识别的未声明假设；这不代表不存在其他假设。"

_SEVERITY_LABELS = {"low": "低", "medium": "中", "high": "高"}
_STATUS_LABELS = {"UNSTATED": "未声明", "CONTRADICTED": "与需求冲突", "UNRESOLVED": "无法判定"}


def render_ledger_md(candidates: list[dict], summary: dict[str, Any],
                     scan_notes: list[str] | None = None) -> str:
    parts: list[str] = [f"# {LEDGER_TITLE}", ""]
    parts.append(f"- 候选信号：{summary.get('candidates', 0)} 条"
                 f"（未声明 {summary.get('unstated', 0)} / 冲突 {summary.get('contradicted', 0)} / 无法判定 {summary.get('unresolved', 0)}）")
    parts.append(f"- 已声明被抑制（STATED）：{summary.get('stated_suppressed', 0)} 条")
    parts.append("")
    if not candidates:
        parts.append(LEDGER_EMPTY_NOTE)
    else:
        for c in candidates:
            parts.append(f"## {c['id']} [{CATEGORY_LABELS.get(c['category'], c['category'])}]")
            parts.append(f"- 严重度：{_SEVERITY_LABELS.get(c['severity'], c['severity'])}；状态：{_STATUS_LABELS.get(c['spec_status'], c['spec_status'])}")
            parts.append(f"- 假设：{c['assumption']}")
            parts.append(f"- 锚点：`{c['anchor']}`")
            parts.append(f"- diff 原文：`{c['diff_quote'][:120]}`")
            if c.get("spec_evidence"):
                ev = c["spec_evidence"]
                parts.append(f"- 需求证据：L{ev['line_no']}：`{ev['quote']}`")
            parts.append(f"- 问作者：{c['question_to_author']}")
            parts.append(f"- 为何是候选：{c['why_candidate']}")
            parts.append("")
    parts.append(f"**{LEDGER_FOOTER}**")
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# pack 构造与零历史简报
# ---------------------------------------------------------------------------


def build_pack(requirement: str, diff: str, constraints: str | None = None) -> dict[str, Any]:
    """构造 fresh-eyes pack（只接受三个字段；materials 不含任何历史）。"""
    materials = {
        "requirement": normalize_text(requirement),
        "diff": normalize_text(strip_diff_fence(diff)),
        "constraints": normalize_text(constraints) if constraints else "",
    }
    for field, value in materials.items():
        if not isinstance(value, str):
            raise ValueError(f"{field} 必须是字符串")
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise ValueError(f"{field} 包含非法 Unicode 代理字符，无法按 UTF-8 编码")
    pack_hash = compute_pack_hash(materials)
    pack = {
        "schema": PACK_SCHEMA,
        "pack_hash": pack_hash,
        "used_inputs": list(USED_INPUTS),
        "excluded_sources": list(EXCLUDED_SOURCES),
        "materials": materials,
        "blinding_rule": "只允许使用本包 requirement/diff/constraints；不得引用会话历史、README、先前结论、记忆。",
    }
    return {"pack_id": pack_hash, "pack": pack}


def render_zero_history_brief(pack: dict) -> str:
    """渲染中文 Markdown 零历史评审简报（原文嵌入，不改写）。"""
    materials = pack["materials"]
    parts = [
        "# 零历史评审简报",
        "",
        "## 零历史规则",
        "- 本次评审只允许使用本包的 requirement / diff / constraints 三项材料。",
        "- 禁止引用会话历史、README、既有结论、记忆或任何仓库历史文档。",
        "- 只输出假设/待作者确认的问题；不给代码质量结论，不给安全结论，不给合并与否结论。",
        "- 不判断改动是否超出需求授权（范围授权判断归 yagni-scope-gate）。",
        "",
    ]
    parts.append("## 需求")
    parts.append(materials["requirement"])
    parts.append("")
    parts.append("## 约束（可选）")
    parts.append(materials["constraints"] if materials.get("constraints") else "（无）")
    parts.append("")
    parts.append("## 变更（unified diff）")
    parts.append(materials["diff"])
    parts.append("")
    parts.append("请基于以上材料，只输出实现默认依赖但需求未声明的假设/问题清单，交作者确认。")
    return "\n".join(parts)


def validate_pack(pack: Any) -> tuple[bool, str | None]:
    """校验 pack 结构与 hash；返回 (ok, error)。"""
    if not isinstance(pack, dict):
        return False, "pack 必须是 dict"
    if pack.get("schema") != PACK_SCHEMA:
        return False, f"pack.schema 必须是 {PACK_SCHEMA}，实际 {pack.get('schema')!r}"
    materials = pack.get("materials")
    if not isinstance(materials, dict):
        return False, "pack.materials 必须是 dict"
    for field in ("requirement", "diff", "constraints"):
        if field not in materials:
            return False, f"pack.materials 缺少字段 {field}"
        if not isinstance(materials[field], str):
            return False, f"pack.materials.{field} 必须是字符串"
        limit = REQUIRED_FIELD_LIMITS.get(field)
        if limit is not None and len(materials[field]) > limit:
            return False, f"pack.materials.{field} 超过上限 {limit} 字符（当前 {len(materials[field])}）"
        try:
            materials[field].encode("utf-8")
        except UnicodeEncodeError:
            return False, f"pack.materials.{field} 包含非法 Unicode 代理字符，无法按 UTF-8 编码"
    if not materials["requirement"].strip():
        return False, "pack.materials.requirement 不能为空"
    if not materials["diff"].strip():
        return False, "pack.materials.diff 不能为空"
    declared_hash = pack.get("pack_hash")
    try:
        actual_hash = compute_pack_hash(materials)
    except (UnicodeEncodeError, TypeError, ValueError) as exc:
        return False, f"pack_hash 无法计算：{exc}"
    if declared_hash != actual_hash:
        return False, f"pack_hash 校验失败：声明 {declared_hash!r}，重算 {actual_hash!r}"
    return True, None