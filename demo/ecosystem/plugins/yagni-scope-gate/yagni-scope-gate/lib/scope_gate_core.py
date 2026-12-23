# coding: utf-8
"""范围契约·YAGNI 门禁 —— 共享纯逻辑核心。

本模块不依赖 openjiuwen SDK，只用 Python 标准库；被两个原生 Tool 与
AgentRail 共同复用（Rail 直接调用 ``extract_contract`` 与 ``audit_scope``，
不复制第二套逻辑）。

职责边界（与智囊团定稿一致）：
- 只回答"这个改动有没有需求条款授权？"
- 只把 **没有需求授权的可枚举外部扩张面** 判为 OUT_OF_SCOPE；
  不评代码质量/安全/性能，不建议合并与否，不改代码。
- 合理实现细节（内部 helper/常量/普通测试/格式化）不因未逐字列出而判越界。
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import posixpath
import re
from typing import Any

__all__ = [
    "CONTRACT_SCHEMA",
    "MAX_REQUIREMENT_CHARS",
    "extract_contract",
    "audit_scope",
    "parse_unified_diff",
    "extract_keywords",
    "extract_concepts",
]

CONTRACT_SCHEMA = "yagni-scope-contract/v1"

MAX_REQUIREMENT_CHARS = 200_000

# ---------------------------------------------------------------------------
# 概念词表（小而确定；英文用词边界/标识符 token，中文用子串；顺序稳定）
# ---------------------------------------------------------------------------
CONCEPTS: list[tuple[str, tuple[str, ...]]] = [
    ("retry", ("重试", "retry", "backoff")),
    ("timeout", ("超时", "timeout", "deadline")),
    ("health", ("健康检查", "健康", "存活", "就绪", "health", "healthz", "ready", "live")),
    ("route_api", ("接口", "路由", "端点", "路径", "api", "endpoint", "route", "url", "path")),
    ("cli", ("命令行", "参数", "选项", "cli", "argument", "option", "flag")),
    ("config", ("配置", "环境变量", "config", "env", "setting")),
    ("dependency", ("依赖", "第三方库", "第三方包", "dependency", "package", "library")),
    ("permission_auth", ("权限", "鉴权", "认证", "授权", "登录", "auth", "permission", "rbac", "login", "token", "permission_required")),
    ("concurrency", ("并发", "互斥", "锁", "线程", "并行", "lock", "mutex", "thread", "concurrency", "semaphore")),
    ("cache", ("缓存", "cache", "ttl", "expire")),
    ("persistence", ("持久化", "落盘", "存储", "数据库", "database", "storage", "persistence", "sqlite", "redis")),
    ("file_upload", ("上传", "upload")),
    ("export", ("导出", "下载", "export", "download", "csv")),
    ("pagination", ("分页", "页码", "偏移", "pagination", "page", "offset", "limit")),
    ("rate_limit", ("限流", "频率限制", "rate_limit", "throttle")),
    ("logging", ("日志", "log", "logger")),
    ("test", ("测试", "test", "pytest", "unittest")),
    ("performance", ("性能", "优化", "提速", "performance", "optimize")),
    ("user", ("用户", "user")),
    ("order", ("订单", "order")),
    ("payment", ("支付", "payment")),
    ("search", ("搜索", "检索", "search")),
    ("notification", ("通知", "提醒", "notify", "notification")),
    ("report", ("报告", "报表", "report")),
    ("compatibility", ("兼容", "向后兼容", "backward", "compatibility")),
    ("privacy_security", ("隐私", "脱敏", "安全", "security", "privacy", "redact")),
]

# 英文 token 需要词边界；中文子串直接 in 判定
_EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*")

# ---------------------------------------------------------------------------
# 关键词抽取
# ---------------------------------------------------------------------------
_STOPWORDS = frozenset({
    # 英文
    "add", "the", "a", "an", "to", "of", "for", "and", "or", "in", "on", "with",
    "please", "is", "are", "was", "were", "be", "been", "will", "would", "should",
    "could", "can", "may", "might", "must", "shall", "need", "needs", "required",
    "require", "this", "that", "these", "those", "it", "its", "as", "at", "by",
    "from", "into", "not", "no", "nor", "but", "if", "then", "than",
    "when", "where", "which", "who", "whom", "how", "what", "why", "all", "any",
    "some", "each", "every", "both", "either", "neither", "only", "just", "also",
    "very", "more", "most", "much", "many", "few", "less", "least", "get", "got",
    "make", "made", "do", "does", "did", "have", "has", "had", "being",
    # 中文（单字/常见虚词）
    "要", "修", "更改", "改", "添加", "新增", "实现", "支持", "功能", "接口",
    "处理", "正常", "正确", "的", "了", "和", "与", "在", "到", "为", "把", "将",
    "可", "能", "及", "或", "是", "就", "都", "而", "且", "并", "让", "使", "被",
    "给", "对", "向", "从", "跟", "同", "按", "照", "根据", "基于", "通过",
    "已经", "正在", "将要", "需要", "应该", "必须", "不得", "不要", "不可",
    "一个", "一些", "这个", "那个", "如果", "因为", "所以", "但是", "然而",
})

_IDENT_RE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:[./-][A-Za-z0-9_]+)*")


def _is_stopword(tok: str) -> bool:
    return tok.lower() in _STOPWORDS


_FILE_EXT_KEYWORDS = frozenset({
    "py", "js", "ts", "tsx", "jsx", "json", "md", "txt", "yml", "yaml", "toml",
    "go", "rs", "java", "c", "h", "cc", "cpp", "hpp", "html", "css", "sql",
    "sh", "ps1", "rb", "php", "xml", "ini", "cfg", "lock",
})


def extract_keywords(text: str) -> list[str]:
    """从文本抽 ASCII 标识符/路径片段（长度≥2，小写），过滤停用词。

    路径形如 a/b-c 会整体抽出并附带各片段；保序去重。
    """
    if not text:
        return []
    seen: set[str] = set()
    result: list[str] = []

    def _push(tok: str) -> None:
        tok = tok.strip(".-/_").lower()
        if len(tok) >= 2 and tok not in seen and not _is_stopword(tok):
            seen.add(tok)
            result.append(tok)

    for m in _IDENT_RE.finditer(text):
        raw = m.group(0)
        _push(raw)
        # 路径片段也各自入表（如 app/routes/health.py -> app, routes, health）
        # 末尾扩展名（py/js/md…）不单独作为授权关键词，避免“改 a.py”授权任意 .py 文件
        if "/" in raw or "." in raw:
            segs = re.split(r"[./-]", raw)
            for i, seg in enumerate(segs):
                if i == len(segs) - 1 and "." in raw and seg.lower() in _FILE_EXT_KEYWORDS:
                    continue
                _push(seg)
    return result


def extract_concepts(text: str) -> list[str]:
    """从文本抽概念标签（顺序稳定：按 CONCEPTS 定义顺序）。"""
    if not text:
        return []
    lower = text.lower()
    # 属性访问（os.path / self.path）里的段不当作独立概念 token，避免 os.path 误带 route_api
    en_tokens = {
        m.group(0) for m in _EN_TOKEN_RE.finditer(lower)
        if not (m.start() > 0 and lower[m.start() - 1] == ".")
    }
    result: list[str] = []
    for concept_id, terms in CONCEPTS:
        hit = False
        for term in terms:
            if re.match(r"^[a-z0-9_]+$", term):
                # 英文 term：词边界（token 相等 或 作为更长标识符的前缀段）
                if term in en_tokens or _en_token_hit(term, en_tokens):
                    hit = True
                    break
            else:
                # 中文子串
                if term in lower:
                    hit = True
                    break
        if hit:
            result.append(concept_id)
    return result


def _en_token_hit(term: str, en_tokens: set[str]) -> bool:
    """英文短词以标识符段形式命中（如 health 命中 health_check / healthcheck）。"""
    if len(term) < 4:
        return False
    for tok in en_tokens:
        if tok == term:
            return True
        # 标识符拆段后相等：health_check -> health, check
        for seg in re.split(r"[._]+", tok):
            if seg == term:
                return True
    return False


# ---------------------------------------------------------------------------
# 条款切分
# ---------------------------------------------------------------------------
_LIST_MARKER_RE = re.compile(r"^(?:[-*]\s+|\d+\.\s+|\[[ ]?\]\s+|\[[xX]\]\s+)+")
_HEADING_RE = re.compile(r"^#{1,6}\s")
_FENCE_RE = re.compile(r"^(?:```|~~~)")
_SENT_SPLIT_RE = re.compile(r"[。；;！!]+|(?<=[.!?])\s+(?=[A-Z])")

# 非目标标记（允许“本期/本次/我们”等主语前缀与 Markdown 加粗）
_NON_GOAL_PREFIX_RE = re.compile(
    r"^(?:(?:本期|本次|这次|本版本|本项目|本需求|本任务|我们|系统|当前|目前)\s*)?"
    r"(?:非目标[:：]|不做|禁止|不要|不得|不能|不可|不需要|无需|不用|不改|不新增|不修改|"
    r"不删除|不改变|不引入|不添加|不启用|不涉及|不包括|不包含|不动|不调整|不支持|范围外)"
)
_NON_GOAL_EN_RE = re.compile(
    r"^(?:do\s+not|don't|does\s+not|doesn't|never|must\s+not|should\s+not|no\s+longer|without|no)\b",
    re.IGNORECASE,
)


def _is_non_goal_start(sc: str) -> bool:
    clean = re.sub(r"\*+", "", sc).strip()
    return bool(_NON_GOAL_PREFIX_RE.match(clean) or _NON_GOAL_EN_RE.match(clean))


def _first_top_level_comma(sc: str) -> int:
    """返回首个括号/引号之外的逗号位置；没有返回 -1。"""
    depth = 0
    quote: str | None = None
    escaped = False
    for i, ch in enumerate(sc):
        if escaped:
            escaped = False
            continue
        if quote:
            if ch == "\\":
                escaped = True
            elif ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            continue
        if ch in "([{（【":
            depth += 1
        elif ch in ")]}）】":
            depth = max(0, depth - 1)
        elif depth == 0 and ch in "，,":
            return i
    return -1


def _split_leading_non_goal(sc: str) -> tuple[str, str | None]:
    """把“非目标短语，正向需求”按顶层逗号拆开；括号/引号内逗号不切。"""
    if not _is_non_goal_start(sc):
        return sc, None
    pos = _first_top_level_comma(sc)
    if pos < 0:
        return sc, None
    left, right = sc[:pos].strip(), sc[pos + 1:].strip()
    if left and right and _is_non_goal_start(left):
        return left, right
    return sc, None

_LINE_SPLIT_RE = re.compile(r"[。；;\n]")


def _strip_list_marker(line: str) -> str:
    return _LIST_MARKER_RE.sub("", line).strip()


def _split_clauses(line: str) -> list[str]:
    """一行按 。/；/; 拆句，返回非空子句（已 strip）。"""
    parts = _SENT_SPLIT_RE.split(line)
    return [p.strip() for p in parts if p.strip()]


def _is_code_fence_line(line: str) -> bool:
    return bool(_FENCE_RE.match(line.strip()))


def _is_heading_line(line: str) -> bool:
    return bool(_HEADING_RE.match(line.strip()))


def _is_blank(line: str) -> bool:
    return not line.strip()


def extract_contract(
    requirement_text: str,
    non_goals: list[str] | None = None,
    constraints: list[str] | None = None,
    allowed_paths: list[str] | None = None,
) -> dict[str, Any]:
    """从需求文本构建范围契约（确定性）。

    返回 contract dict；requirement_text 的入参校验由调用方（Tool/Rail）完成。
    """
    # 规范化换行（\r\n -> \n），去 BOM；内容本身不改写
    text = requirement_text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]

    lines = text.split("\n")

    # ---- 条款与非目标切分（同一条用 ；/。 分开后逐句分类）----
    clauses: list[dict[str, Any]] = []
    req_non_goals: list[tuple[int, str]] = []
    clause_id = 0
    in_fence = False
    for line_no, raw_line in enumerate(lines):
        line = raw_line.strip()
        if _is_code_fence_line(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if _is_blank(line) or _is_heading_line(line):
            continue
        content = _strip_list_marker(line)
        if not content:
            continue
        sub_clauses = _split_clauses(content)
        if not sub_clauses:
            sub_clauses = [content]
        queue = list(sub_clauses)
        while queue:
            sc = queue.pop(0)
            # 非目标句只进 non_goals；同一行逗号后的正向需求仍作为条款
            if _is_non_goal_start(sc):
                ng_part, positive_part = _split_leading_non_goal(sc)
                req_non_goals.append((line_no, ng_part))
                if positive_part:
                    queue.insert(0, positive_part)
                continue
            clause_id += 1
            clauses.append({
                "id": f"R{clause_id}",
                "text": sc,
                "line_no": line_no,
                "keywords": extract_keywords(sc),
                "concepts": extract_concepts(sc),
            })

    # 若无正向子句且原文非空、且不是纯非目标文本，才退回整段为 R1
    if not clauses and text.strip() and not req_non_goals:
        clause_id = 1
        clauses.append({
            "id": "R1",
            "text": text.strip(),
            "line_no": 0,
            "keywords": extract_keywords(text),
            "concepts": extract_concepts(text),
        })

    # ---- 非目标收集 ----
    ng_list: list[dict[str, Any]] = []
    ng_id = 0
    for ng in (non_goals or []):
        if isinstance(ng, str) and ng.strip():
            ng_id += 1
            ng_list.append({
                "id": f"NG{ng_id}",
                "text": ng.strip(),
                "line_no": None,
                "source": "explicit",
                "concepts": extract_concepts(ng),
                "keywords": extract_keywords(ng),
            })
    for line_no, sc in req_non_goals:
        ng_id += 1
        ng_list.append({
            "id": f"NG{ng_id}",
            "text": sc,
            "line_no": line_no,
            "source": "requirement",
            "concepts": extract_concepts(sc),
            "keywords": extract_keywords(sc),
        })

    # ---- 约束与 allowed_paths ----
    constraint_list = [c.strip() for c in (constraints or []) if isinstance(c, str) and c.strip()]
    allowed_path_list = _normalize_allowed_paths(allowed_paths or [])

    # ---- 组装 contract ----
    contract: dict[str, Any] = {
        "schema": CONTRACT_SCHEMA,
        "requirement_text": text,
        "clauses": clauses,
        "non_goals": ng_list,
        "constraints": constraint_list,
        "allowed_paths": allowed_path_list,
    }
    contract["contract_hash"] = _compute_contract_hash(contract)
    return contract


def _normalize_repo_path(path: str) -> str:
    """把相对仓库路径规范化：统一 `/`、去前导 `./`、折叠 `..`、合并重复斜杠、去尾斜杠。"""
    s = path.strip().replace("\\", "/")
    if not s:
        return ""
    if s == "/":
        return "."
    while s.startswith("./"):
        s = s[2:]
    s = posixpath.normpath(s)
    if s == ".":
        return "."
    return s.rstrip("/")


def _normalize_allowed_paths(paths: list[str]) -> list[str]:
    """规范化 allowed_paths：去空、去首尾空白/尾斜杠、去重保序。"""
    seen: set[str] = set()
    result: list[str] = []
    for p in paths:
        if not isinstance(p, str):
            continue
        raw = p.strip()
        if not raw or raw in ("/", "\\"):
            continue
        norm = _normalize_repo_path(raw)
        if not norm or norm in (".", "..") or norm.startswith("../"):
            # 空路径/根/逃出仓库根的路径不作为白名单授权
            if norm != ".":
                continue
        if not norm or norm in seen:
            continue
        seen.add(norm)
        result.append(norm)
    return result


def _compute_contract_hash(contract: dict[str, Any]) -> str:
    """sha256 hex（canonical JSON，exclude contract_hash，排序键、ensure_ascii=False、紧凑分隔符）。"""
    payload = {k: v for k, v in contract.items() if k != "contract_hash"}
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Unified Diff 解析（行号一律 0-based）
# ---------------------------------------------------------------------------
_DIFF_GIT_RE = re.compile(r"^diff --git a/(.*?) b/(.*)$")
_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
_NO_NEWLINE_RE = re.compile(r"^\\ No newline at end of file")


class DiffFile:
    """解析后的单个文件。"""
    __slots__ = ("old_path", "new_path", "hunks")

    def __init__(self) -> None:
        self.old_path: str | None = None
        self.new_path: str | None = None
        self.hunks: list["DiffHunk"] = []

    @property
    def path(self) -> str:
        return self.new_path or self.old_path or ""


class DiffHunk:
    """解析后的单个 hunk。

    lines: list of (side, line_no, content)
      side: 'add' | 'del' | 'ctx'
      line_no: 0-based（add/ctx 为新侧行号；del 为旧侧行号）
    old_remaining/new_remaining: 解析器内部计数器——hunk 头声明的旧/新侧行数
      减去已消费行数；双侧都归零才视为 hunk 结束。
    """
    __slots__ = ("old_start", "old_count", "new_start", "new_count", "header",
                 "lines", "old_remaining", "new_remaining")

    def __init__(self) -> None:
        self.old_start: int = 0
        self.old_count: int = 0
        self.new_start: int = 0
        self.new_count: int = 0
        self.header: str = ""
        self.lines: list[tuple[str, int, str]] = []
        self.old_remaining: int = 0
        self.new_remaining: int = 0

    @property
    def first_new_line_no(self) -> int | None:
        for side, ln, _ in self.lines:
            if side == "add":
                return ln
        return None

    @property
    def first_del_line_no(self) -> int | None:
        for side, ln, _ in self.lines:
            if side == "del":
                return ln
        return None


_GIT_ESCAPE_MAP = {"n": 10, "t": 9, "r": 13, '"': 34, "\\": 92, "a": 7, "b": 8, "f": 12, "v": 11}


def _decode_git_quoted_path(p: str) -> str:
    """解码 git core.quotePath 的 C 风格路径引号/八进制 UTF-8 转义（"a/\\344\\270\\255.py"）。"""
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


def _strip_diff_prefix(path: str) -> str:
    """剥离 a/ b/ 前缀；去 git/非 git diff 路径里的引号、转义与 tab 时间戳。"""
    p = path.strip()
    if p.startswith('"'):
        # 找未转义的结束引号，忽略其后的 \t 时间戳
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
    else:
        # 非 git unified diff: `--- a/file.py\t2024-01-01 10:00:00`
        if "\t" in p:
            p = p.split("\t", 1)[0].strip()
    if p.startswith(("a/", "b/")):
        return p[2:]
    return p


def _looks_like_file_header_pair(line: str, nxt: str, after: str | None = None) -> bool:
    """判断相邻两行是否像 `--- a/...` / `+++ b/...`（或 /dev/null）文件头对。

    after 是第三行：仅当其像 hunk 头或新 diff 段时才认定为文件头，
    以免把 hunk 正文里恰好删除 `-- a/x`、新增 `++ b/x` 的代码行误判为文件头。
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


def _consume_hunk_line(hunk: "DiffHunk", side: str) -> None:
    """按行类型消费 hunk 头声明的旧/新侧行数预算。

    add 只耗新侧预算；del 只耗旧侧预算；ctx 两侧各耗一行。
    hunk 只在 old_remaining 与 new_remaining 都归零时才结束——
    单侧耗尽不能关闭（如 @@ -1,1 +1,2 @@ 的 ctx 行使旧侧归零，
    但新侧仍有 + 行属于该 hunk，必须继续接收）。
    """
    if side == "add":
        if hunk.new_remaining > 0:
            hunk.new_remaining -= 1
    elif side == "del":
        if hunk.old_remaining > 0:
            hunk.old_remaining -= 1
    else:  # ctx
        if hunk.old_remaining > 0:
            hunk.old_remaining -= 1
        if hunk.new_remaining > 0:
            hunk.new_remaining -= 1


def _hunk_exhausted(hunk: "DiffHunk") -> bool:
    """hunk 双侧预算都耗尽 -> 结束。"""
    return hunk.old_remaining <= 0 and hunk.new_remaining <= 0


def parse_unified_diff(diff_text: str) -> list[DiffFile]:
    """解析 unified diff 文本，返回文件列表（0-based 行号）。

    支持：多文件、diff --git、---/+++（含 /dev/null）、@@ -a,b +c,d @@（b/d 省略=1）、
    多 hunk、\\ No newline at end of file、CRLF/BOM、a/ b/ 前缀剥离。
    """
    if not diff_text or not diff_text.strip():
        return []

    text = diff_text.replace("\r\n", "\n").replace("\r", "\n")
    if text.startswith("\ufeff"):
        text = text[1:]

    lines = text.split("\n")
    # 预扫描：空串仅当后面还有内容时才可能是"丢失前导空格"的空上下文行。
    # 文件末尾换行 split 出的尾随空行后面没有任何内容，不应被收进 hunk。
    nonempty_after = [False] * len(lines)
    seen_content = False
    for i in range(len(lines) - 1, -1, -1):
        nonempty_after[i] = seen_content
        if lines[i].strip("\r") != "":
            seen_content = True

    files: list[DiffFile] = []
    current_file: DiffFile | None = None
    current_hunk: DiffHunk | None = None

    def _ensure_file() -> DiffFile:
        nonlocal current_file
        if current_file is None:
            current_file = DiffFile()
            files.append(current_file)
        return current_file

    for idx, raw in enumerate(lines):
        line = raw.rstrip("\r")

        # 1) 优先消费仍在预算内的 hunk 正文行。删除 SQL 注释 `-- ...` 时
        #    diff 行是 `--- ...`，新增 `++ ...` 时是 `+++ ...`，若先按文件头
        #    匹配会被误当文件头并截断 hunk；因此正文优先。
        if current_hunk is not None:
            if _hunk_exhausted(current_hunk):
                current_hunk = None
            else:
                # 预算未清零就出现明确的 `--- a/...`+`+++ b/...` 文件头
                # = 前一个 hunk 行数不足/被截断，不能把文件头吞成正文
                if line.startswith("--- ") and idx + 1 < len(lines):
                    nxt = lines[idx + 1].rstrip("\r")
                    after = lines[idx + 2].rstrip("\r") if idx + 2 < len(lines) else None
                    if _looks_like_file_header_pair(line, nxt, after):
                        raise ValueError(
                            f"malformed unified diff: file header encountered before hunk counts exhausted at line {idx + 1}"
                        )
                if _NO_NEWLINE_RE.match(line):
                    continue
                if line.startswith("+") and current_hunk.new_remaining > 0:
                    # 新增行：新侧 0-based，按新侧计数递增（ctx/add 推进新侧）
                    new_offset = sum(1 for s, _, _ in current_hunk.lines if s in ("add", "ctx"))
                    current_hunk.lines.append(("add", current_hunk.new_start - 1 + new_offset, line[1:]))
                    _consume_hunk_line(current_hunk, "add")
                    if _hunk_exhausted(current_hunk):
                        current_hunk = None
                    continue
                if line.startswith("-") and current_hunk.old_remaining > 0:
                    # 删除行：旧侧 0-based，按旧侧计数递增（del/ctx 推进旧侧）
                    old_offset = sum(1 for s, _, _ in current_hunk.lines if s in ("del", "ctx"))
                    current_hunk.lines.append(("del", current_hunk.old_start - 1 + old_offset, line[1:]))
                    _consume_hunk_line(current_hunk, "del")
                    if _hunk_exhausted(current_hunk):
                        current_hunk = None
                    continue
                if line.startswith(" ") and (
                    current_hunk.old_remaining > 0 or current_hunk.new_remaining > 0
                ):
                    # 带前导空格的上下文行：任一侧仍有预算即收下（双侧耗尽才关闭）。
                    content = line[1:]
                    new_offset = sum(1 for s, _, _ in current_hunk.lines if s in ("add", "ctx"))
                    current_hunk.lines.append(("ctx", current_hunk.new_start - 1 + new_offset, content))
                    _consume_hunk_line(current_hunk, "ctx")
                    if _hunk_exhausted(current_hunk):
                        current_hunk = None
                    continue
                if line == "" and nonempty_after[idx] and (
                    current_hunk.old_remaining > 0 or current_hunk.new_remaining > 0
                ):
                    # 空行且后面仍有内容：视为丢失前导空格的空上下文行。
                    new_offset = sum(1 for s, _, _ in current_hunk.lines if s in ("add", "ctx"))
                    current_hunk.lines.append(("ctx", current_hunk.new_start - 1 + new_offset, ""))
                    _consume_hunk_line(current_hunk, "ctx")
                    if _hunk_exhausted(current_hunk):
                        current_hunk = None
                    continue
                # 非 hunk 正文（头/元数据/非法行）：结束当前 hunk，继续按文件头处理当前行。
                current_hunk = None

        m = _DIFF_GIT_RE.match(line)
        if m:
            current_file = DiffFile()
            current_file.old_path = _strip_diff_prefix(m.group(1))
            current_file.new_path = _strip_diff_prefix(m.group(2))
            files.append(current_file)
            current_hunk = None
            continue

        if line.startswith("--- "):
            # 无 diff --git 头的多文件 diff：前一个文件已有 hunk 时，--- 开启新文件
            if current_file is not None and current_file.hunks:
                current_file = None
            path_part = line[4:].strip()
            if path_part != "/dev/null":
                _ensure_file().old_path = _strip_diff_prefix(path_part)
            continue

        if line.startswith("+++ "):
            path_part = line[4:].strip()
            if path_part != "/dev/null":
                _ensure_file().new_path = _strip_diff_prefix(path_part)
            continue

        m = _HUNK_RE.match(line)
        if m:
            current_hunk = DiffHunk()
            current_hunk.header = line
            current_hunk.old_start = int(m.group(1))
            current_hunk.old_count = int(m.group(2)) if m.group(2) else 1
            current_hunk.new_start = int(m.group(3))
            current_hunk.new_count = int(m.group(4)) if m.group(4) else 1
            current_hunk.old_remaining = current_hunk.old_count
            current_hunk.new_remaining = current_hunk.new_count
            _ensure_file().hunks.append(current_hunk)
            continue
        if line.startswith(("+", "-")):
            # 不在任何活跃 hunk 内、也不是 `--- a/...` / `+++ b/...` 文件头的
            # +/- 行说明 hunk 声明行数不足或 diff 畸形：必须报错，不能静默丢弃。
            raise ValueError(
                f"malformed unified diff: hunk body line outside hunk at input line {idx + 1}: {line[:100]}"
            )
        # hunk 外内容忽略（index/old mode/new mode/similarity 等）

    return files


# ---------------------------------------------------------------------------
# 审计规则辅助
# ---------------------------------------------------------------------------
_TEST_PATH_RE = re.compile(
    r"(?:^|/)(?:tests?|__tests__)(?:/|$)"
    r"|(^|/)test_[^/]+\.py$"
    r"|(^|/)[^/]+_test\.py$"
    r"|\.spec\.[^/]+$"
    r"|\.test\.[^/]+$",
    re.IGNORECASE,
)

_DEP_FILE_RE = {
    "requirements": re.compile(
        r"(?:^|/)(?:requirements(?:/[^/]*)?[^/]*\.txt|[^/]*requirements[^/]*\.txt)$", re.IGNORECASE),
    "package_json": re.compile(r"(^|/)package\.json$", re.IGNORECASE),
    "pyproject": re.compile(r"(^|/)pyproject\.toml$", re.IGNORECASE),
}
_DOC_EXT_RE = re.compile(r"\.(?:md|markdown|rst|adoc|txt)$", re.IGNORECASE)
_NPM_SEMVER_RE = re.compile(r"^\s*(?:[~^<>]=?|=)?\s*v?\d+(?:\.\d+){0,2}(?:[-+][\w.\-]+)?\s*$|^\s*(?:\*|latest|next|workspace:.*)\s*$")
_JS_ANY_SECTION_RE = re.compile(r'^"([^"]+)"\s*:\s*\{')

_REQ_LINE_RE = re.compile(r"^([A-Za-z0-9_.\-]+)(?:\[([^\]]*)\])?\s*(?:==|>=|<=|~=|!=|>|<)?\s*(.*)$")

_JS_DEP_KEY_RE = re.compile(r'^\s*"([^"]+)"\s*:\s*"([^"]*)"')
_JS_META_KEYS = frozenset({
    "name", "version", "description", "scripts", "main", "module", "types",
    "license", "author", "type", "private", "engines", "workspaces",
})
_JS_DEP_SECTION_RE = re.compile(r'"(dependencies|devDependencies|peerDependencies|optionalDependencies)"\s*:\s*\{')

_PYTHON_ROUTE_DECORATOR_RE = re.compile(
    r"""@(?:[\w.]+\.)?(?:get|post|put|delete|patch|route|api_route)\(\s*(?:path\s*=\s*)?[fFrRbBuU]{0,2}['"]([^'"]*)['"]""",
)
_JS_ROUTE_RE = re.compile(
    r"""(?:app|router)\.(?:get|post|put|delete|patch)\(\s*['"`]([^'"`]*)['"`]""",
)
_ROUTE_VERB_RE = re.compile(r"(新增|添加|暴露|提供|新建|开放|add|expose|create|provide)", re.IGNORECASE)

_CLI_FLAG_RE = re.compile(
    r"""(?:add_argument|click\.option|typer\.Option|\.option)\([^)\n]*?['"]--([A-Za-z0-9_\-]+)['"]""",
)

_ENV_RE = re.compile(r"""(?:os\.environ\[\s*|os\.environ\.get\(\s*|os\.getenv\(\s*|process\.env\.)(["']?)([A-Z][A-Z0-9_]*)\1""")
_ENV_BRACKET_RE = re.compile(r"""process\.env\[\s*['"]([A-Z][A-Z0-9_]*)['"]\s*\]""")

_PY_DEF_RE = re.compile(r"^(?:async\s+)?def\s+(\w+)\s*\(")
_PY_CLASS_RE = re.compile(r"^class\s+(\w+)")
_JS_EXPORT_RE = re.compile(r"^export\s+(?:default\s+)?(?:async\s+)?(?:function|class|const|let|var|interface|type)\s+(\w+)")
_GO_FUNC_RE = re.compile(r"^func\s+(?:\([^)]*\)\s*)?([A-Z]\w*)")
_GO_TYPE_RE = re.compile(r"^type\s+([A-Z]\w*)\b")

_COMMENT_LINE_RE = re.compile(
    r"^\s*(?:"
    r"#(?![!#]|\s*(?:include|define|if|ifdef|ifndef|pragma|error|undef|elif|else|endif|version)\b)"
    r"|//|/\*+|\*(?:\s|/|$)|<!--)"
)
_WHITESPACE_ONLY_RE = re.compile(r"^\s*$")


def _public_symbol_from_line(fpath: str, content: str) -> str | None:
    """提取公开顶层符号名（Python 无缩进 def/class、JS/TS export、Go 大写导出）。"""
    if fpath.endswith(".py"):
        if content.startswith((" ", "\t")):
            return None
        m = _PY_DEF_RE.match(content) or _PY_CLASS_RE.match(content)
        if m and not m.group(1).startswith("_"):
            return m.group(1)
    elif fpath.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
        m = _JS_EXPORT_RE.match(content.strip())
        if m and not m.group(1).startswith("_"):
            return m.group(1)
    elif fpath.endswith(".go"):
        m = _GO_FUNC_RE.match(content.strip()) or _GO_TYPE_RE.match(content.strip())
        if m and not m.group(1).startswith("_"):
            return m.group(1)
    return None


def _string_spans(text: str) -> list[tuple[int, int]]:
    """单行字符串字面量内容区间（不含引号），用于过滤字符串中的伪代码。"""
    spans: list[tuple[int, int]] = []
    i = 0
    quote: str | None = None
    start = 0
    escaped = False
    while i < len(text):
        ch = text[i]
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
            quote = ch
            start = i
        i += 1
    return spans


def _in_string_spans(pos: int, spans: list[tuple[int, int]]) -> bool:
    return any(a <= pos < b for a, b in spans)


def _is_comment_or_doc_line(line: str) -> bool:
    s = line.strip()
    return bool(_COMMENT_LINE_RE.match(line)) or s.startswith(('"""', "'''"))

# 通用路由段（不算具体路径片段）
_GENERIC_ROUTE_SEGS = frozenset({"api", "v1", "v2", "v3"})

# 环境变量 key 常见后缀/前缀（不算具体能力 token）
_ENV_KEY_NOISE = frozenset({"the", "and", "for", "with", "from", "this", "that"})

_FIX_HINT_DEP = "删除新增依赖，或在需求中明确授权；拆分单独 PR 经确认"
_FIX_HINT_SYMBOL = "如属于需求外的新能力，移出本改动或补需求授权；若仅为内部实现，请改为私有/在同一需求变更中说明"


def _is_test_path(path: str) -> bool:
    return bool(_TEST_PATH_RE.search(path))


def _dep_file_kind(path: str) -> str | None:
    for kind, pat in _DEP_FILE_RE.items():
        if pat.search(path):
            return kind
    return None


def _is_doc_path(path: str) -> bool:
    """文档/说明文件（README/*.md/*.rst/*.txt）不应被路由/flag/env/符号规则当代码扫描。"""
    if not path:
        return False
    name = re.split(r"[\\/]", path)[-1]
    if _DOC_EXT_RE.search(name):
        return True
    return name.upper().startswith(("README", "CHANGELOG", "LICENSE", "CONTRIBUTING"))


def _normalize_pkg_name(name: str) -> str:
    """包名规范化：小写，-/_ 视同，去 extras。"""
    base = name.split("[")[0].strip().lower()
    return base.replace("_", "-")


def _hunk_add_del_texts(hunk: DiffHunk) -> tuple[list[str], list[str], list[tuple[int, str]]]:
    adds = [(ln, c) for s, ln, c in hunk.lines if s == "add"]
    dels = [(ln, c) for s, ln, c in hunk.lines if s == "del"]
    return [c for _, c in adds], [c for _, c in dels], adds


def _is_comment_line_for_path(content: str, fpath: str) -> bool:
    """语言感知的整行注释判定：JS/TS 的 `#privateField` 是代码不是注释。"""
    if fpath.lower().endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
        s = content.lstrip()
        if s.startswith("#"):
            return False
    return bool(_COMMENT_LINE_RE.match(content))


def _hunk_is_neutral(hunk: DiffHunk, fpath: str = "") -> bool:
    """新增/删除行全是空白或纯整行注释 -> 中性。"""
    add_lines = [c for s, _, c in hunk.lines if s == "add"]
    del_lines = [c for s, _, c in hunk.lines if s == "del"]
    if not add_lines and not del_lines:
        return True
    for line in add_lines + del_lines:
        if _WHITESPACE_ONLY_RE.match(line):
            continue
        if _is_comment_line_for_path(line, fpath):
            continue
        return False
    return True


def _hunk_whitespace_identical(hunk: DiffHunk) -> bool:
    """仅缩进/空白变化：新增行与删除行 strip 后按相同顺序逐行一致。

    注意：只在 hunk 同时存在新增与删除行时适用；纯新增/纯删除不算"仅缩进变化"。
    必须比较完整列表（含重复次数和顺序），不能只比较 set：
    删除两行相同 `a` 再加一行 `a`、或交换语句顺序，都不属于纯空白变化。
    """
    add_list = [c.strip() for s, _, c in hunk.lines if s == "add"]
    del_list = [c.strip() for s, _, c in hunk.lines if s == "del"]
    if not add_list or not del_list:
        return False
    return add_list == del_list


def _mark_authorized(authorized_anchors: dict, anchor: str, cid: str) -> None:
    """记录被需求授权的表面 anchor -> clause id（供 coverage 汇总）。"""
    lst = authorized_anchors.setdefault(anchor, [])
    if cid not in lst:
        lst.append(cid)


def _path_allowed(path: str, allowed_paths: list[str]) -> bool:
    """路径相等、前缀（prefix.rstrip('/')+'/'）或 fnmatch 命中任一允许路径。"""
    norm_path = _normalize_repo_path(path)
    # 拒绝空路径、绝对路径、以及 `..` 逃出仓库根（即使 allowed_paths 含 `.`）
    if not norm_path or norm_path in ("..", "/") or norm_path.startswith(("../", "/")):
        return False
    for ap_raw in allowed_paths:
        ap = _normalize_repo_path(ap_raw)
        if ap == ".":
            # `.` / `./` 表示允许整个仓库
            return True
        if norm_path == ap:
            return True
        if ap != ".":
            prefix = ap.rstrip("/") + "/"
            if norm_path.startswith(prefix):
                return True
        try:
            glob_re = re.escape(ap).replace(r"\*\*", ".*").replace(r"\*", "[^/]*").replace(r"\?", "[^/]")
            if re.fullmatch(glob_re, norm_path):
                return True
        except re.error:
            pass
    return False


def _tokenize_identifier(name: str) -> list[str]:
    """拆 snake_case/kebab-case/camelCase 为小写 token（去停用词，长度≥2）。"""
    parts = re.split(r"[_\-\s]+", name)
    tokens: list[str] = []
    for part in parts:
        if not part:
            continue
        sub = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", part)
        sub = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", sub)
        for s in sub.split("_"):
            s = s.lower().strip()
            if len(s) >= 2 and s not in _STOPWORDS and s not in _ENV_KEY_NOISE:
                tokens.append(s)
    return tokens


def _route_path_segments(path: str) -> list[str]:
    """路由路径中非参数片段（去掉空、<...>、{...}、:param、通用段）。"""
    cleaned = re.sub(r"<[^>]*>", "", path)
    cleaned = re.sub(r"\{[^}]*\}", "", cleaned)
    cleaned = re.sub(r":[A-Za-z_]\w*", "", cleaned)
    segs = [s for s in cleaned.split("/") if s and s.lower() not in _GENERIC_ROUTE_SEGS]
    return segs


def _env_key_concepts(key: str) -> list[str]:
    """环境变量 key 拆 token 后映射概念（如 CACHE_TTL -> cache）。"""
    tokens = _tokenize_identifier(key)
    concepts: set[str] = set()
    for tok in tokens:
        for concept_id, terms in CONCEPTS:
            for term in terms:
                if re.match(r"^[a-z0-9_]+$", term):
                    if tok == term or (len(term) >= 4 and term in tok):
                        concepts.add(concept_id)
                        break
                else:
                    if term in tok:
                        concepts.add(concept_id)
                        break
    return sorted(concepts)


class _ContractIndex:
    """契约的索引视图（供各规则复用，避免重复计算）。"""

    def __init__(self, contract: dict[str, Any]) -> None:
        self.clauses: list[dict[str, Any]] = contract.get("clauses") or []
        self.clause_keywords: dict[str, set[str]] = {}
        self.clause_concepts: dict[str, set[str]] = {}
        self.clause_texts: dict[str, str] = {}
        self.all_keywords: set[str] = set()
        self.all_concepts: set[str] = set()
        for cl in self.clauses:
            cid = cl.get("id", "")
            kw = set(cl.get("keywords") or [])
            con = set(cl.get("concepts") or [])
            self.clause_keywords[cid] = kw
            self.clause_concepts[cid] = con
            self.clause_texts[cid] = cl.get("text", "") or ""
            self.all_keywords |= kw
            self.all_concepts |= con
        self.requirement_text: str = contract.get("requirement_text") or ""
        self.req_lower: str = self.requirement_text.lower()
        self.allowed_paths: list[str] = list(contract.get("allowed_paths") or [])
        self.non_goals: list[dict[str, Any]] = list(contract.get("non_goals") or [])

    def clause_authorized(self, cid: str, tokens: set[str], concepts: set[str]) -> bool:
        return bool(self.clause_keywords.get(cid, set()) & tokens) or \
               bool(self.clause_concepts.get(cid, set()) & concepts)


# ---------------------------------------------------------------------------
# 主审计函数
# ---------------------------------------------------------------------------
def audit_scope(diff_text: str, contract: dict[str, Any]) -> dict[str, Any]:
    """审计 unified diff 对照范围契约（确定性，无网络）。

    返回：
    {
      "success": True,
      "verdict": "PASS|NEUTRAL|UNRESOLVED|OUT_OF_SCOPE",
      "findings": [...],
      "summary": {...},
      "coverage": {"R1": ["file#L12", ...], ...},
      "markdown_report": str,
      "contract_hash": str,
    }
    坏输入返回 {"success": False, "error": "..."}，不抛未捕获异常。
    """
    try:
        return _audit_scope_impl(diff_text, contract)
    except Exception as exc:  # noqa: BLE001 - 边界函数必须兜住任何内部异常
        return {"success": False, "error": f"audit_error: {type(exc).__name__}: {exc}"[:300]}


def _audit_scope_impl(diff_text: Any, contract: Any) -> dict[str, Any]:
    if not isinstance(diff_text, str) or not diff_text.strip():
        return {"success": False, "error": "diff 为空或非字符串"}
    if not isinstance(contract, dict) or not contract:
        return {"success": False, "error": "缺少有效的 contract（需含 clauses/requirement_text）"}
    if not (contract.get("clauses") or contract.get("requirement_text")):
        return {"success": False, "error": "contract 缺少 clauses 与 requirement_text，无法审计"}

    # 剥掉单个 ```diff / ```patch 围栏（普通 ``` 不剥）
    text = diff_text.strip()
    fence_match = re.match(r"^```(?:diff|patch)[ \t]*\r?\n(.*?)\r?\n?```[ \t]*$", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1)

    files = parse_unified_diff(text)
    if not files or not any(f.hunks for f in files):
        return {"success": False, "error": "无法从 diff 中解析出任何 hunk/文件"}

    idx = _ContractIndex(contract)

    # 整个 diff 中被删除的公开符号/CLI flag/env key/依赖：同次变更里移动/重排不算“新增”
    deleted_public: set[str] = set()
    deleted_cli_flags: set[str] = set()
    deleted_env_keys: set[str] = set()
    deleted_dep_pkgs: set[str] = set()
    for dfile in files:
        for hunk in dfile.hunks:
            for side, _ln, content in hunk.lines:
                if side == "del":
                    if _is_comment_or_doc_line(content) or _is_doc_path(dfile.path):
                        continue
                    sym = _public_symbol_from_line(dfile.path, content)
                    if sym:
                        deleted_public.add(sym)
                    for m in _CLI_FLAG_RE.finditer(content):
                        deleted_cli_flags.add(m.group(1))
                    deleted_env_keys.update(_extract_env_keys(content))
                    if _dep_file_kind(dfile.path) == "requirements":
                        stripped = content.strip()
                        if stripped and not stripped.startswith(("-", "#")):
                            m = _REQ_LINE_RE.match(stripped)
                            if m:
                                deleted_dep_pkgs.add(_normalize_pkg_name(m.group(1)))

    findings: list[dict[str, Any]] = []
    coverage: dict[str, list[str]] = {cl.get("id", ""): [] for cl in idx.clauses}

    stats: dict[str, Any] = {
        "files_changed": len(files),
        "hunks": 0,
        "added_lines": 0,
        "removed_lines": 0,
        "out_of_scope": 0,
        "in_scope_hunks": 0,
        "neutral_hunks": 0,
        "unresolved_hunks": 0,
        "covered_requirement_ids": [],
        "uncovered_requirement_ids": [],
    }

    for dfile in files:
        fpath = dfile.path
        is_test = _is_test_path(fpath)
        dep_kind = _dep_file_kind(fpath)

        for hunk_idx, hunk in enumerate(dfile.hunks):
            stats["hunks"] += 1
            add_texts, del_texts, adds = _hunk_add_del_texts(hunk)
            stats["added_lines"] += len(add_texts)
            stats["removed_lines"] += len(del_texts)

            # hunk 级行号：首个新增行，无新增则首个删除行（0-based）
            hunk_line_no = hunk.first_new_line_no
            if hunk_line_no is None:
                hunk_line_no = hunk.first_del_line_no
            if hunk_line_no is None:
                hunk_line_no = hunk.new_start - 1
            anchor = f"{fpath}#L{hunk_line_no}"

            def _make_out(rule: str, line_no: int, quote: str, reason: str,
                         fix_hint: str | None, side: str = "new") -> dict[str, Any]:
                return {
                    "status": "OUT_OF_SCOPE",
                    "rule": rule,
                    "file": fpath,
                    "hunk_index": hunk_idx,
                    "side": side,
                    "line_no": line_no,
                    "anchor": f"{fpath}#L{line_no}",
                    "quote": quote[:160],
                    "requirement_ids": [],
                    "reason": reason,
                    "fix_hint": fix_hint,
                }

            # 规则 1：allowed_paths 违反（无论是否纯格式；最优先）
            if idx.allowed_paths and not _path_allowed(fpath, idx.allowed_paths):
                findings.append(_make_out(
                    "ALLOWED_PATH_VIOLATION", hunk_line_no, fpath,
                    f"文件 {fpath} 不在允许路径下（allowed_paths: {idx.allowed_paths}）",
                    f"将改动限制在允许路径 {idx.allowed_paths} 下，或先向需求方确认扩展范围",
                    side="hunk",
                ))
                stats["out_of_scope"] += 1
                continue

            # 规则 2：纯中性 hunk（测试路径同样适用）
            if _hunk_is_neutral(hunk, fpath) or _hunk_whitespace_identical(hunk):
                findings.append({
                    "status": "NEUTRAL",
                    "rule": "FORMAT_OR_COMMENT_ONLY",
                    "file": fpath,
                    "hunk_index": hunk_idx,
                    "side": "hunk",
                    "line_no": hunk_line_no,
                    "anchor": anchor,
                    "quote": "",
                    "requirement_ids": [],
                    "reason": "该 hunk 仅空白/注释变化或纯缩进调整，无实质代码变更",
                    "fix_hint": None,
                })
                stats["neutral_hunks"] += 1
                continue

            # 规则 3-8：仅非测试路径可判 OUT（测试路径只做普通匹配/UNRESOLVED）
            hunk_outs: list[dict[str, Any]] = []
            authorized_anchors: dict[str, list[str]] = {}  # anchor -> 授权它的 clause ids（进 coverage）

            if not is_test:
                # 规则 3：新增外部依赖（仅依赖清单文件）
                if dep_kind:
                    hunk_outs += _rule_new_dependency(
                        fpath, hunk_idx, hunk, adds, del_texts, idx, _make_out, deleted_dep_pkgs)

                # 规则 4：新增路由/端点
                hunk_outs += _rule_new_routes(fpath, hunk_idx, adds, idx, _make_out, authorized_anchors)

                # 规则 5：新增 CLI 参数
                hunk_outs += _rule_new_cli_flags(
                    fpath, hunk_idx, adds, idx, _make_out, authorized_anchors, deleted_cli_flags)

                # 规则 6：新增环境变量/配置键
                hunk_outs += _rule_new_env_keys(
                    fpath, hunk_idx, adds, idx, _make_out, authorized_anchors, deleted_env_keys)

                # 规则 8：显式 non_goals 违反（优先于规则 7：non_goal 是更具体的授权信号；
                # 命中 non_goal 概念的新增行不再被规则 7 重复判 PUBLIC_SYMBOL_ADDED）
                if not hunk_outs:
                    hunk_outs += _rule_non_goal_violations(fpath, hunk_idx, adds, idx, _make_out)

                # 规则 7：新增公开 API 符号（仅在 non_goal 未命中时判）
                if not hunk_outs:
                    hunk_outs += _rule_new_public_symbols(
                        fpath, hunk_idx, adds, hunk, idx, _make_out,
                        authorized_anchors, deleted_public)

            # 去重 (rule, file, line_no)
            seen_keys: set[tuple] = set()
            deduped: list[dict[str, Any]] = []
            for f in hunk_outs:
                key = (f["rule"], f["file"], f["line_no"])
                if key not in seen_keys:
                    seen_keys.add(key)
                    deduped.append(f)

            if deduped:
                # 有 OUT：只输出 OUT；需求匹配不抵消
                for f in deduped:
                    findings.append(f)
                stats["out_of_scope"] += len(deduped)
                continue

            # 无 OUT：IN_SCOPE 或 UNRESOLVED
            matched = _match_hunk_to_clauses(fpath, add_texts, del_texts, idx)
            if not matched and authorized_anchors:
                # 本 hunk 已由规则 4/5/6/7 明确授权（如根路由/flag/env/symbol），按 IN_SCOPE 计
                matched = sorted({cid for cids in authorized_anchors.values() for cid in cids})
            if matched:
                findings.append({
                    "status": "IN_SCOPE",
                    "rule": "REQUIREMENT_MATCH",
                    "file": fpath,
                    "hunk_index": hunk_idx,
                    "side": "hunk",
                    "line_no": hunk_line_no,
                    "anchor": anchor,
                    "quote": (add_texts[0] if add_texts else "")[:160],
                    "requirement_ids": matched,
                    "reason": f"该 hunk 与需求条款 {', '.join(matched)} 存在确定性关键词/概念匹配",
                    "fix_hint": None,
                })
                stats["in_scope_hunks"] += 1
                for cid in matched:
                    if cid in coverage:
                        coverage[cid].append(anchor)
            else:
                findings.append({
                    "status": "UNRESOLVED",
                    "rule": "NO_DETERMINISTIC_MATCH",
                    "file": fpath,
                    "hunk_index": hunk_idx,
                    "side": "hunk",
                    "line_no": hunk_line_no,
                    "anchor": anchor,
                    "quote": (add_texts[0] if add_texts else "")[:160],
                    "requirement_ids": [],
                    "reason": "该 hunk 未匹配到任何需求条款，但未触发可枚举越界规则；范围未确认，请人工查看",
                    "fix_hint": None,
                })
                stats["unresolved_hunks"] += 1

            # 授权表面（如已授权路由/flag/env/symbol）也计入 coverage
            for a, cids in authorized_anchors.items():
                for cid in cids:
                    if cid in coverage and a not in coverage[cid]:
                        coverage[cid].append(a)

    # verdict 优先级：OUT_OF_SCOPE > UNRESOLVED > PASS > NEUTRAL
    if stats["out_of_scope"] > 0:
        verdict = "OUT_OF_SCOPE"
    elif stats["unresolved_hunks"] > 0:
        verdict = "UNRESOLVED"
    elif stats["in_scope_hunks"] > 0:
        verdict = "PASS"
    else:
        verdict = "NEUTRAL"

    stats["covered_requirement_ids"] = sorted(cid for cid, anchors in coverage.items() if anchors)
    stats["uncovered_requirement_ids"] = sorted(cid for cid, anchors in coverage.items() if not anchors)

    return {
        "success": True,
        "verdict": verdict,
        "findings": findings,
        "summary": stats,
        "coverage": coverage,
        "markdown_report": _build_markdown_report(verdict, findings, stats, contract),
        "contract_hash": contract.get("contract_hash", ""),
    }


# ---------------------------------------------------------------------------
# 规则实现
# ---------------------------------------------------------------------------
def _dependency_authorized(pkg_raw: str, pkg: str, idx: _ContractIndex) -> bool:
    """依赖授权：依赖概念条款提到包名，或需求出现“用/调用/引入/add/use… <包名>”句式。

    不能仅凭需求全文子串包含包名放行（如需求提到“点击 click 按钮”不应授权 click 依赖）。
    """
    for cl in idx.clauses:
        if "dependency" in (cl.get("concepts") or []):
            kws = set(cl.get("keywords") or [])
            if pkg in kws or pkg.replace("-", "_") in kws or pkg_raw.lower() in (cl.get("text") or "").lower():
                return True
    low = idx.req_lower
    p = re.escape(pkg_raw.lower())
    if re.search(
        r"(?:使用|用|调用|引入|接入|依赖|集成|采用|安装|添加|新增|加上|"
        r"add|adds|use|uses|using|install|installs|require|requires|import|introduce)\s+"
        r"[`'\"]?" + p + r"(?![a-z0-9_\-])",
        low,
    ):
        return True
    if re.search(r"(?<![a-z0-9_\-])" + p + r"(?![a-z0-9_\-])\s*(?:库|依赖|包|library|package|dependency)", low):
        return True
    return False


def _rule_new_dependency(fpath, hunk_idx, hunk, adds, del_texts, idx: _ContractIndex,
                        make_out, deleted_dep_pkgs: set[str] | None = None) -> list[dict[str, Any]]:
    """规则 3：依赖清单文件新增条目；非依赖声明文件不猜。"""
    results: list[dict[str, Any]] = []
    kind = _dep_file_kind(fpath)

    if kind == "requirements":
        del_pkgs = set()
        for line in del_texts:
            stripped = line.strip()
            if not stripped or stripped.startswith(("-", "#")):
                continue
            m = _REQ_LINE_RE.match(stripped)
            if m:
                del_pkgs.add(_normalize_pkg_name(m.group(1)))
        for line_no, content in adds:
            stripped = content.strip()
            if not stripped or stripped.startswith(("-", "#", "http://", "https://", "git+", "file:")):
                continue
            m = _REQ_LINE_RE.match(stripped)
            if not m:
                continue
            pkg_raw = m.group(1)
            pkg = _normalize_pkg_name(pkg_raw)
            # 同 hunk 删除行已有同包名（仅版本变动）或全 diff 其他 hunk 删除过（移动/重排）不算新增
            if pkg in del_pkgs or pkg in (deleted_dep_pkgs or set()):
                continue
            # 授权：依赖概念条款提到包名，或显式“用/调用/引入 <包名>”
            if _dependency_authorized(pkg_raw, pkg, idx):
                continue
            results.append(make_out(
                "NEW_DEPENDENCY", line_no, stripped,
                f"新增依赖 {pkg_raw} 未被任何需求条款授权",
                _FIX_HINT_DEP,
            ))

    elif kind == "package_json":
        # 依赖段状态按 hunk 全行序列（含上下文行）重建；若 hunk 位于长依赖段中部、
        # 段头不在上下文里，对语义化版本形态的新增条目做保守兜底检测。
        in_dep_section = False
        saw_dep_header = False
        in_other_section = False
        for side, line_no, content in hunk.lines:
            stripped = content.strip()
            # 删除行不参与状态机（否则删除的 `}` 会提前关闭依赖段，漏掉后续新增条目）
            if side == "del":
                continue
            if side in ("add", "ctx"):
                sec = _JS_DEP_SECTION_RE.search(stripped)
                if sec:
                    in_dep_section = True
                    saw_dep_header = True
                    in_other_section = False
                    continue
                any_sec = _JS_ANY_SECTION_RE.match(stripped)
                if any_sec:
                    in_dep_section = False
                    in_other_section = True
                    continue
            if side != "add":
                if in_dep_section and stripped.startswith("}"):
                    in_dep_section = False
                continue
            if stripped.startswith("}"):
                if in_dep_section:
                    in_dep_section = False
                continue
            m = _JS_DEP_KEY_RE.match(stripped)
            if not m:
                continue
            pkg_raw, raw_val = m.group(1), m.group(2)
            if pkg_raw in _JS_META_KEYS:
                continue
            if not in_dep_section:
                # 无段头上下文：仅当未处于其他段且值形如 semver 范围才按依赖处理
                if saw_dep_header or in_other_section or not _NPM_SEMVER_RE.match(raw_val):
                    continue
            pkg = _normalize_pkg_name(pkg_raw)
            if _dependency_authorized(pkg_raw, pkg, idx):
                continue
            results.append(make_out(
                "NEW_DEPENDENCY", line_no, stripped,
                f"新增依赖 {pkg_raw} 未被任何需求条款授权",
                _FIX_HINT_DEP,
            ))

    # pyproject.toml：无法确定时放 UNRESOLVED，不报 OUT（保守策略）
    return results


def _surface_authorized(idx: _ContractIndex, cid: str, tokens: set[str],
                       concepts: set[str]) -> bool:
    """表面（flag/env key/符号）授权：关键词相交，或概念相交但排除过宽的 route_api。

    route_api 只表示“接口/端点”，不能因为需求提到端点就自动授权 --api-key / API_KEY。
    """
    if idx.clause_keywords.get(cid, set()) & tokens:
        return True
    effective = set(concepts) - {"route_api"}
    return bool(idx.clause_concepts.get(cid, set()) & effective)


def _rule_new_routes(fpath, hunk_idx, adds, idx: _ContractIndex,
                     make_out, authorized_anchors) -> list[dict[str, Any]]:
    """规则 4：新增路由/端点（Python 装饰器 + 基础 JS/Express）。"""
    results: list[dict[str, Any]] = []
    if _is_doc_path(fpath):
        return results
    for line_no, content in adds:
        if _is_comment_or_doc_line(content):
            continue
        spans = _string_spans(content)
        m = None
        for cand in list(_PYTHON_ROUTE_DECORATOR_RE.finditer(content)) + list(_JS_ROUTE_RE.finditer(content)):
            if not _in_string_spans(cand.start(), spans):
                m = cand
                break
        if not m:
            continue
        route_path = m.group(1)
        stripped = content.strip()

        if route_path in ("", "/"):
            # 根路径：仅当 clause 有 route_api + 新增类动词才授权
            authorized_cid = None
            for cl in idx.clauses:
                cid = cl.get("id", "")
                if "route_api" in idx.clause_concepts.get(cid, set()) and \
                   _ROUTE_VERB_RE.search(idx.clause_texts.get(cid, "")):
                    authorized_cid = cid
                    break
            if authorized_cid is None:
                results.append(make_out(
                    "ROUTE_ADDED", line_no, stripped,
                    f"新增根路径路由 {route_path!r} 未获授权（需要 route_api 概念且条款含新增/暴露类动词）",
                    "移除该路由，或在需求中明确授权；拆分单独 PR 经确认",
                ))
            else:
                _mark_authorized(authorized_anchors, f"{fpath}#L{line_no}", authorized_cid)
            continue

        # 非根路径：仅当条款具备 route_api 概念，且路径完整匹配或路径片段命中关键词
        segs = _route_path_segments(route_path)
        authorized_cid = None
        for cl in idx.clauses:
            cid = cl.get("id", "")
            if "route_api" not in idx.clause_concepts.get(cid, set()):
                continue
            clause_text = idx.clause_texts.get(cid, "")
            exact_path = re.search(
                r"(?<![A-Za-z0-9_/])" + re.escape(route_path) + r"(?![A-Za-z0-9_/])",
                clause_text, re.IGNORECASE,
            )
            if exact_path or any(seg.lower() in idx.clause_keywords.get(cid, set()) for seg in segs):
                authorized_cid = cid
                break
        if authorized_cid is None:
            results.append(make_out(
                "ROUTE_ADDED", line_no, stripped,
                f"新增路由 {route_path} 未被任何需求条款授权",
                "移除该路由，或在需求中明确授权；拆分单独 PR 经确认",
            ))
        else:
            _mark_authorized(authorized_anchors, f"{fpath}#L{line_no}", authorized_cid)

    return results


def _extract_env_keys(content: str) -> list[str]:
    spans = _string_spans(content)
    keys: list[str] = []
    for m in _ENV_RE.finditer(content):
        if not _in_string_spans(m.start(), spans):
            keys.append(m.group(2))
    for m in _ENV_BRACKET_RE.finditer(content):
        if not _in_string_spans(m.start(), spans):
            keys.append(m.group(1))
    return keys


def _rule_new_cli_flags(fpath, hunk_idx, adds, idx: _ContractIndex,
                        make_out, authorized_anchors,
                        deleted_cli_flags: set[str] | None = None) -> list[dict[str, Any]]:
    """规则 5：新增 CLI 参数（仅新增行；删除/修改/移动已有 flag 不报）。"""
    results: list[dict[str, Any]] = []
    if _is_doc_path(fpath):
        return results
    deleted_cli_flags = deleted_cli_flags or set()
    for line_no, content in adds:
        if _is_comment_or_doc_line(content):
            continue
        spans = _string_spans(content)
        m = next((x for x in _CLI_FLAG_RE.finditer(content) if not _in_string_spans(x.start(), spans)), None)
        if not m:
            continue
        flag_name = m.group(1)
        if flag_name in deleted_cli_flags:
            continue
        flag_tokens = set(_tokenize_identifier(flag_name.replace("-", "_")))
        flag_concepts = set(extract_concepts(flag_name))

        authorized_cid = None
        for cl in idx.clauses:
            cid = cl.get("id", "")
            if _surface_authorized(idx, cid, flag_tokens, flag_concepts):
                authorized_cid = cid
                break
        if authorized_cid is None:
            results.append(make_out(
                "CLI_FLAG_ADDED", line_no, content.strip(),
                f"新增 CLI 参数 --{flag_name} 未被任何需求条款授权",
                "移除该 CLI 参数，或在需求中明确授权；拆分单独 PR 经确认",
            ))
        else:
            _mark_authorized(authorized_anchors, f"{fpath}#L{line_no}", authorized_cid)
    return results


def _rule_new_env_keys(fpath, hunk_idx, adds, idx: _ContractIndex,
                       make_out, authorized_anchors,
                       deleted_env_keys: set[str] | None = None) -> list[dict[str, Any]]:
    """规则 6：新增环境变量/配置键（大写 [A-Z][A-Z0-9_]*；不检测普通字符串常量）。"""
    results: list[dict[str, Any]] = []
    if _is_doc_path(fpath):
        return results
    seen_keys: set[str] = set()
    deleted_env_keys = deleted_env_keys or set()
    for line_no, content in adds:
        if _is_comment_or_doc_line(content):
            continue
        keys = _extract_env_keys(content)
        for key in keys:
            if key in seen_keys or key in deleted_env_keys:
                continue
            seen_keys.add(key)
            key_tokens = set(_tokenize_identifier(key))
            key_concepts = set(_env_key_concepts(key))

            authorized_cid = None
            for cl in idx.clauses:
                cid = cl.get("id", "")
                if _surface_authorized(idx, cid, key_tokens, key_concepts):
                    authorized_cid = cid
                    break
            if authorized_cid is None:
                results.append(make_out(
                    "CONFIG_KEY_ADDED", line_no, content.strip(),
                    f"新增环境变量/配置键 {key} 未被任何需求条款授权",
                    "移除该环境变量，或在需求中明确授权；拆分单独 PR 经确认",
                ))
            else:
                _mark_authorized(authorized_anchors, f"{fpath}#L{line_no}", authorized_cid)
    return results


def _rule_new_public_symbols(fpath, hunk_idx, adds, hunk, idx: _ContractIndex,
                             make_out, authorized_anchors,
                             deleted_public: set[str] | None = None) -> list[dict[str, Any]]:
    """规则 7：新增公开 API 符号（Python 顶层 def/class、JS/TS export、Go 顶层大写）。"""
    results: list[dict[str, Any]] = []
    is_python = fpath.endswith(".py")
    is_js_ts = fpath.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"))
    is_go = fpath.endswith(".go")
    if not (is_python or is_js_ts or is_go):
        return results

    deleted_public = deleted_public or set()
    for pos, (line_no, content) in enumerate(adds):
        symbol_name = _public_symbol_from_line(fpath, content)
        if not symbol_name:
            continue
        # 同次 diff 删除过同名公开符号 -> 视为移动/重排，不判新增
        if symbol_name in deleted_public:
            continue

        sym_tokens = set(_tokenize_identifier(symbol_name))
        sym_concepts = set(extract_concepts(symbol_name))

        # 授权 1：token/concept 与任一 clause 相交（route_api 不单独授权表面）
        authorized_cid = None
        for cl in idx.clauses:
            cid = cl.get("id", "")
            if _surface_authorized(idx, cid, sym_tokens, sym_concepts):
                authorized_cid = cid
                break

        # 授权 2：同一 hunk 其他新增代码行以完整标识符引用该符号，且该行匹配任一 clause
        if authorized_cid is None:
            ref_re = re.compile(
                r"(?<![A-Za-z0-9_])" + re.escape(symbol_name) + r"(?![A-Za-z0-9_])"
            )
            other_lines = [
                c for i, (_, c) in enumerate(adds)
                if i != pos and not _is_comment_or_doc_line(c)
            ]
            referenced = any(ref_re.search(line) for line in other_lines)
            if referenced:
                for line in other_lines:
                    line_kw = set(extract_keywords(line))
                    line_con = set(extract_concepts(line))
                    for cl in idx.clauses:
                        cid = cl.get("id", "")
                        if (idx.clause_keywords.get(cid, set()) & line_kw) or \
                           (idx.clause_concepts.get(cid, set()) & line_con):
                            authorized_cid = cid
                            break
                    if authorized_cid:
                        break

        if authorized_cid is None:
            results.append(make_out(
                "PUBLIC_SYMBOL_ADDED", line_no, content.strip(),
                f"新增公开符号 {symbol_name} 未被任何需求条款授权",
                _FIX_HINT_SYMBOL,
            ))
        else:
            _mark_authorized(authorized_anchors, f"{fpath}#L{line_no}", authorized_cid)

    return results


def _strip_code_inline_comment(line: str) -> str:
    """去掉行尾 # 或 // 注释（忽略字符串内部）；用于 non_goal 行内容判定。"""
    quote: str | None = None
    escaped = False
    i = 0
    while i < len(line):
        ch = line[i]
        if escaped:
            escaped = False
        elif ch == "\\" and quote:
            escaped = True
        elif quote:
            if ch == quote:
                quote = None
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "#" or (ch == "/" and i + 1 < len(line) and line[i + 1] == "/"):
            return line[:i].rstrip()
        i += 1
    return line


def _rule_non_goal_violations(fpath, hunk_idx, adds, idx: _ContractIndex,
                            make_out) -> list[dict[str, Any]]:
    """规则 8：non_goals 违反（新增行命中其 concepts/keywords；非测试/非注释）。"""
    results: list[dict[str, Any]] = []
    if not idx.non_goals:
        return results

    for line_no, content in adds:
        if _is_comment_line_for_path(content, fpath) or _WHITESPACE_ONLY_RE.match(content):
            continue
        if content.strip().startswith(('"""', "'''")):
            continue
        code = content if fpath.lower().endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")) \
            else _strip_code_inline_comment(content)
        line_con = set(extract_concepts(code))
        line_kw = set(extract_keywords(code))
        for ng in idx.non_goals:
            ng_con = set(ng.get("concepts") or [])
            ng_kw = set(ng.get("keywords") or [])
            if not (ng_con or ng_kw):
                continue
            if (ng_con & line_con) or (ng_kw & line_kw):
                results.append(make_out(
                    "NON_GOAL_VIOLATION", line_no, content.strip(),
                    f"该改动命中非目标约束「{(ng.get('text') or '')[:60]}」",
                    "移除该改动，或先与需求方确认是否需要突破该非目标约束",
                ))
    return results


def _match_hunk_to_clauses(fpath, add_texts: list[str], del_texts: list[str], idx: _ContractIndex) -> list[str]:
    """hunk 代码（新增+删除+文件路径）与任一 clause 的 keywords/concepts 交集。"""
    matched: list[str] = []
    all_lines = list(add_texts) + list(del_texts)
    if not all_lines and not fpath:
        return matched

    path_kw = set(extract_keywords(fpath))
    for cl in idx.clauses:
        cid = cl.get("id", "")
        kw_set = idx.clause_keywords.get(cid, set())
        con_set = idx.clause_concepts.get(cid, set())
        hit = False
        if path_kw and kw_set & path_kw:
            hit = True
        if not hit:
            for line in all_lines:
                if kw_set & set(extract_keywords(line)):
                    hit = True
                    break
        if not hit and con_set:
            for line in all_lines:
                if con_set & set(extract_concepts(line)):
                    hit = True
                    break
        if hit:
            matched.append(cid)
    return matched


# ---------------------------------------------------------------------------
# Markdown 报告
# ---------------------------------------------------------------------------
_STATUS_ZH = {
    "OUT_OF_SCOPE": "越界",
    "IN_SCOPE": "在范围内",
    "NEUTRAL": "中性",
    "UNRESOLVED": "未确认",
}
_VERDICT_ZH = {
    "PASS": "PASS（已识别扩张面上有需求依据）",
    "NEUTRAL": "NEUTRAL（仅格式/注释变化）",
    "UNRESOLVED": "UNRESOLVED（范围未确认，请人工查看）",
    "OUT_OF_SCOPE": "OUT_OF_SCOPE（存在需求未授权的扩张面）",
}


def _build_markdown_report(verdict: str, findings: list[dict], stats: dict,
                           contract: dict) -> str:
    lines: list[str] = []
    lines.append("# 范围契约·YAGNI 门禁 审计报告")
    lines.append("")
    lines.append(f"**结论：{_VERDICT_ZH.get(verdict, verdict)}**")
    lines.append("")
    lines.append("## 统计摘要")
    lines.append("")
    lines.append(f"- 变更文件数：{stats.get('files_changed', 0)}")
    lines.append(f"- Hunk 总数：{stats.get('hunks', 0)}")
    lines.append(f"- 新增行数：{stats.get('added_lines', 0)}")
    lines.append(f"- 删除行数：{stats.get('removed_lines', 0)}")
    lines.append(f"- 越界（OUT_OF_SCOPE）发现：{stats.get('out_of_scope', 0)}")
    lines.append(f"- 在范围内 hunk：{stats.get('in_scope_hunks', 0)}")
    lines.append(f"- 中性 hunk：{stats.get('neutral_hunks', 0)}")
    lines.append(f"- 未确认 hunk：{stats.get('unresolved_hunks', 0)}")
    covered = stats.get("covered_requirement_ids") or []
    uncovered = stats.get("uncovered_requirement_ids") or []
    lines.append(f"- 已覆盖需求条款：{', '.join(covered) or '无'}")
    lines.append(f"- 未覆盖需求条款：{', '.join(uncovered) or '无'}")
    lines.append("")
    if findings:
        lines.append("## 逐 Hunk 发现")
        lines.append("")
        lines.append("| anchor | status | rule | requirement | 理由 | fix_hint |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for f in findings:
            req_ids = ", ".join(f.get("requirement_ids") or []) or "-"
            anchor = (f.get("anchor") or "").replace("`", "'").replace("\n", " ").replace("\r", " ")
            reason = (f.get("reason") or "").replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")
            fix_hint = (f.get("fix_hint") or "-").replace("|", "\\|").replace("\r\n", "<br>").replace("\n", "<br>")
            lines.append(
                f"| `{anchor}` | {_STATUS_ZH.get(f.get('status', ''), f.get('status', ''))} "
                f"| {f.get('rule', '')} | {req_ids} | {reason} | {fix_hint} |"
            )
        lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("> 本报告只是确定性信号：不评代码质量/安全/性能，不替代人工评审，"
                 "不表示改动可以合并或不可以合并。")
    lines.append("")
    return "\n".join(lines)