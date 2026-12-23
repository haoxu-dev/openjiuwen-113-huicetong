# coding: utf-8
"""惠策通·政策证据护栏 —— 共享纯逻辑核心。

本模块不依赖 openjiuwen，不访问网络，不读写文件系统之外的全局状态。
行号一律 0-based；锚点格式为 ``{doc_id}#L{line_no}``（与 0-based 行号一致）。

对外 API：
- ``split_lines(text)``            处理 BOM/CRLF 的行切分
- ``build_doc_index(...)``         政策原文结构化（Tool 1 / Rail 复用）
- ``load_snapshot(path=None)``     加载包内 9 份 gov.cn 快照（Tool 2 / Rail 复用）
- ``audit_claim_text(...)``        政策主张核验（Tool 2 / Rail 复用）
- ``diff_policy_versions(...)``   新旧版本差异（Tool 3）
- ``MAX_DOC_CHARS`` 等常量与工具函数
"""

from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# ---------------------------------------------------------------------------
# 常量
# ---------------------------------------------------------------------------

#: 单份政策原文最大字符数，超过即拒绝（明确报错，不静默截断）
MAX_DOC_CHARS = 200_000

#: 内置快照相对本文件的路径（lib/ 的上一级 data/）
_DEFAULT_SNAPSHOT_PATH = Path(__file__).resolve().parent.parent / "data" / "policy_snapshot.json"

#: 政策语料可信 URL 主机白名单：仅 gov.cn 及其子域
_GOV_HOST_SUFFIX = "gov.cn"

# 政策关键词（用于判断句子是否处于政策语境）
POLICY_KEYWORDS = (
    "政策", "税", "优惠", "补贴", "申报", "认定", "条件", "比例", "税率",
    "扣除", "免征", "减半", "万元", "%", "公告", "gov.cn", "#L", "门槛",
    "期限", "减免",
)

# 明显与政策无关的寒暄/闲聊句（用于 non_policy_sentences 计数）
_SMALLTALK_PATTERNS = (
    re.compile(r"^(你好|您好|哈喽|hi|hello|早上好|晚上好|下午好)[!！。呀啊~\s]*$", re.IGNORECASE),
    re.compile(r"^(谢谢|感谢|多谢|thanks?|thanks)[!！。~\s]*$", re.IGNORECASE),
    re.compile(r"^(请问在吗|在吗|好的|收到|明白|了解)[!！。~\s]*$"),
    re.compile(r"^(今天天气|天气怎么样)[?？啊呀\s]*$"),
)

# ---------------------------------------------------------------------------
# 正则
# ---------------------------------------------------------------------------

# 文号：带机构前缀的公告文号，如 “财政部 税务总局公告2023年第6号”（前置边界避免 O(n²) 回溯）
_DOCNO_ORG_RE = re.compile(
    r"(?<![\u4e00-\u9fa5（）() 　])[\u4e00-\u9fa5（）() 　]{0,120}?"
    r"公告\s*\d{4}\s*年\s*第\s*\d+\s*号"
)
# 文号：〔〕式文号，如 “财税〔2015〕119号”“国科发政〔2017〕115号”
_DOCNO_BRACKET_RE = re.compile(
    r"(?<![\u4e00-\u9fa5（）() 　])[\u4e00-\u9fa5]{1,40}\s*〔\s*\d{4}\s*〕\s*\d+\s*号"
)
# 文号：裸式 “2023年第1号”（无前缀机构名）
_DOCNO_BARE_RE = re.compile(r"\d{4}\s*年\s*第\s*\d+\s*号")
# 显式锚点：doc_id#L<行号>（doc_id 限 ASCII 标识符/点/连字符；URL fragment 在检查前先剔除）
_ANCHOR_RE = re.compile(r"([A-Za-z0-9_.\-]+)#L(\d+)")
# URL（大小写 scheme，允许 IPv6 方括号）
_URL_RE = re.compile(r"https?://[^\s\u4e00-\u9fa5“”（）()<>【】，。；]+", re.IGNORECASE)
# 百分比
_PERCENT_RE = re.compile(r"\d+(?:\.\d+)?%")
# 金额（万元）
_AMOUNT_RE = re.compile(r"\d+(?:\.\d+)?万元")
# 日期
_DATE_RE = re.compile(r"\d{4}年\d{1,2}月\d{1,2}日")
# 宽松日期（年-月 或 年-月-日，支持 - / . 分隔）
_LOOSE_DATE_RE = re.compile(
    r"\d{4}年\d{1,2}月(?:\d{1,2}日)?|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
)
# 期间：X至/到Y 或 自X起至Y
_PERIOD_RE = re.compile(
    r"(?:自|从)?\d{4}年\d{1,2}月\d{1,2}日[至到-]\d{4}年\d{1,2}月\d{1,2}日"
)
# 条款起始标记
_CLAUSE_START_RE = re.compile(r"^(?:[一二三四五六七八九十百]+、|第[一二三四五六七八九十百零\d]+条|（[一二三四五六七八九十]+）)")
# 过度承诺表述
_OVERPROMISE_RE = re.compile(
    r"保证(?:100[%％])?(?:通过|获批|成功|拿到)|确保(?:通过|获批)|100[%％]\s*(?:通过|获批|成功)|"
    r"(?<![务未])必(?:过|获批|通过)|包过|官方认定|所有政策都能享受|全政策库|覆盖所有政策"
)
# 否定/免责前缀（紧邻过度承诺词时跳过，不误杀）
_NEGATION_PREFIX_RE = re.compile(
    r"(?:不|非|无|并非|不能|不得|不可|不是|不构成|不承诺|不保证|不代表)\s*(?:我们|本工具|助手)?\s*$"
)

# 政策主体词（用于数字主张的"张冠李戴"检查：数字命中行必须含同句主体词之一）
_POLICY_SUBJECTS = (
    "小型微利企业",
    "小规模纳税人",
    "个体工商户",
    "研发费用",
    "科技型中小企业",
    "六税两费",
    "专精特新",
    "小微企业",
)

# 引号（中文弯引号 + 直角引号）
_QUOTE_RE = re.compile(
    r"[“”]([^“”]{8,})[“”]|『([^』]{8,})』|\"([^\"]{8,})\""
)

# 阈值语境词（金额 token 附近出现则归类为 threshold）
_THRESHOLD_CONTEXT_RE = re.compile(r"(以下|未超过|不超过|超过|以上|以内)")

# 政策数字 token（用于主张核验）：金额、百分比、日期
_CLAIM_NUM_RE = re.compile(
    r"\d[\d,]*(?:\.\d+)?\s*(?:万元|万|亿元|亿|元)"
    r"|\d+(?:\.\d+)?\s*[%％]"
    r"|\d{4}年\d{1,2}月\d{1,2}日"
    r"|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
    r"|\d{4}年\d{1,2}月"
    r"|\d{4}[-/.]\d{1,2}(?!\d|[-/.])"
)

# 明显伪造的远期年份（用于日期 FAIL 判定）
_FUTURE_YEAR_LIMIT = 2050


# ---------------------------------------------------------------------------
# 基础工具函数
# ---------------------------------------------------------------------------

def split_lines(text: str) -> list[str]:
    """把原文切分为行（去除 BOM，统一 CRLF/CR 为 LF）。保留空行。"""
    if text.startswith("\ufeff"):
        text = text[1:]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text.split("\n")


def normalize_ws(s: str) -> str:
    """规范化空白：去掉所有空白字符，用于文号/数字/引文的容错比对。"""
    return re.sub(r"\s+", "", s)


def _valid_grouped_number(raw: str) -> bool:
    """校验带千分位的数字：仅允许 1,000 / 1,234,567.89 形式，拒绝 1,00 / 1,,000。"""
    if "," not in raw:
        return bool(re.fullmatch(r"\d+(?:\.\d+)?", raw))
    return bool(re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw))


def _canonical_numeric_token(token: str) -> tuple[str, str] | None:
    """归一常见数字/日期写法：100万元=100万=1,000,000元；10%=10％；日期按Y-M-D。"""
    if not isinstance(token, str):
        return None
    t = re.sub(r"\s+", "", token).replace("％", "%")
    if not t:
        return None
    m = re.fullmatch(r"(\d[\d,]*(?:\.\d+)?)(万元|万|亿元|亿|元)", t)
    if m:
        if not _valid_grouped_number(m.group(1)):
            return None
        raw = m.group(1).replace(",", "")
        mult = {"元": Decimal(1), "万元": Decimal(10000), "万": Decimal(10000),
                "亿元": Decimal(100000000), "亿": Decimal(100000000)}[m.group(2)]
        try:
            val = Decimal(raw) * mult
        except InvalidOperation:
            return None
        return ("amount", format(val.normalize(), "f"))
    m = re.fullmatch(r"(\d+(?:\.\d+)?)%", t)
    if m:
        try:
            return ("percent", format(Decimal(m.group(1)).normalize(), "f"))
        except InvalidOperation:
            return None
    m = re.fullmatch(r"(\d{4})[年\-/.](\d{1,2})[月\-/.](\d{1,2})日?", t)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return ("date", f"{y:04d}-{mo:02d}-{d:02d}")
        return None
    m = re.fullmatch(r"(\d{4})[年\-/.](\d{1,2})月?", t)
    if m:
        y, mo = int(m.group(1)), int(m.group(2))
        if 1 <= mo <= 12:
            return ("month", f"{y:04d}-{mo:02d}")
    return None


def make_anchor(doc_id: str, line_no: int) -> str:
    return f"{doc_id}#L{line_no}"


def _get(inputs: Any, name: str, default: Any = None) -> Any:
    """从 dict 或带同名属性的对象取字段。"""
    if isinstance(inputs, dict):
        return inputs.get(name, default)
    return getattr(inputs, name, default)


def is_gov_host(host: str) -> bool:
    """严格判断 host 是否为 gov.cn 或其子域。

    - ``www.gov.cn`` / ``beijing.gov.cn`` → True
    - ``gov.cn``（裸域）→ True
    - ``evilgov.cn`` / ``gov.cn.evil.com`` / 带端口或 userinfo 的怪异写法 → False
    """
    if not host:
        return False
    h = host.strip().lower().rstrip(".")
    # 端口/userinfo 等怪异写法在 urlparse 阶段已剥离，这里再做一次保守校验
    if ":" in h or "@" in h:
        return False
    return h == _GOV_HOST_SUFFIX or h.endswith("." + _GOV_HOST_SUFFIX)


def classify_url(url: str, known_urls: Any = None) -> str:
    """返回 URL 分类：``non_gov`` / ``gov_unknown`` / ``gov_known``。

    ``gov_known`` 表示 URL 精确出现在传入的 known_urls 集合中；未传入或不在集合内，
    gov.cn 域名返回 ``gov_unknown``。
    """
    try:
        parsed = urlparse(url.strip())
    except ValueError:
        return "non_gov"
    if parsed.scheme not in ("http", "https"):
        return "non_gov"
    if not parsed.hostname:
        return "non_gov"
    if not is_gov_host(parsed.hostname):
        return "non_gov"
    if known_urls is not None and url.strip() in known_urls:
        return "gov_known"
    return "gov_unknown"


_DOCNO_LEAD_RE = re.compile(r"^(?:根据|依据|按照|依照|参照|详见|参见|见|以及|和|与|及)\s*")
_DOCNO_CONTEXT_SPLIT_RE = re.compile(
    r"(?:政策|通知|公告|办法|规定|细则|意见|方案|决定|批复|依据|根据|按照|依照|参照|"
    r"详见|参见|关于|落实|贯彻|执行|转发|印发)\s*"
)


def _clean_docno_org_prefix(prefix: str) -> str:
    """从“为落实…政策财政部 税务总局”等前缀中截出机构名部分（去括号/标点）。"""
    p = _DOCNO_LEAD_RE.sub("", prefix.strip()).strip(" （()）　")
    last = 0
    for m in _DOCNO_CONTEXT_SPLIT_RE.finditer(p):
        if m.end() < len(p):
            last = m.end()
    tail = p[last:].strip(" ，,、　（）()")
    return tail or p.strip()


def _clean_docno_org(raw: str) -> str:
    m = re.match(r"^(.*?)(公告\s*\d{4}\s*年\s*第\s*\d+\s*号)$", raw.strip())
    if not m:
        return raw.strip()
    return _clean_docno_org_prefix(m.group(1)) + m.group(2)


def _clean_docno_bracket(raw: str) -> str:
    idx = raw.find("〔")
    if idx <= 0:
        return raw.strip()
    return _clean_docno_org_prefix(raw[:idx]) + raw[idx:]


# ---------------------------------------------------------------------------
# Tool 1：政策原文结构化
# ---------------------------------------------------------------------------

def _extract_doc_numbers(lines: list[str], doc_id: str = "DOC") -> tuple[str | None, list[dict[str, Any]]]:
    """提取文号。返回 (文档自身文号, 全部文号证据列表)。

    文档自身文号 = 前 5 个非空行中第一个带机构前缀的公告文号或〔〕文号；
    找不到时退而求其次取全文第一个裸式文号。
    """
    all_matches: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        org_vals = [_clean_docno_org(m.group(0)) for m in _DOCNO_ORG_RE.finditer(line)]
        br_vals = [_clean_docno_bracket(m.group(0)) for m in _DOCNO_BRACKET_RE.finditer(line)]
        for val in org_vals + br_vals:
            if val not in seen:
                seen.add(val)
                all_matches.append({
                    "value": val, "line_no": i, "anchor": make_anchor(doc_id, i),
                    "text": line.strip(),
                })
    own: str | None = None
    for i, line in enumerate(lines[:5]):
        m = _DOCNO_ORG_RE.search(line)
        if m:
            own = _clean_docno_org(m.group(0))
            break
        m = _DOCNO_BRACKET_RE.search(line)
        if m:
            own = _clean_docno_bracket(m.group(0))
            break
    if own is None:
        # 全文扫一遍带机构前缀的（可能文号在标题下方第 6+ 行）
        for m in _DOCNO_ORG_RE.finditer("\n".join(lines)):
            own = _clean_docno_org(m.group(0))
            break
    if own is None and all_matches:
        own = all_matches[0]["value"]
    return own, all_matches


def _extract_dates(lines: list[str], doc_id: str = "DOC") -> list[dict[str, Any]]:
    """提取原文中的日期字符串（含 line_no/anchor）。"""
    dates: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, line in enumerate(lines):
        for m in _LOOSE_DATE_RE.finditer(line):
            val = m.group(0)
            if val not in seen:
                seen.add(val)
                dates.append({
                    "value": val, "line_no": i, "anchor": make_anchor(doc_id, i),
                })
    return dates


def _extract_norms(lines: list[str], doc_id: str = "DOC") -> list[dict[str, Any]]:
    """提取规范 token：percentage / amount / threshold / date / period。

    每项含 value、line_no(0-based)、anchor、text（原文子串）。
    金额 token 若同行 ±12 字符内出现阈值语境词（以下/未超过/不超过/超过/以上/以内）
    则归类 threshold，否则 amount。
    """
    norms: list[dict[str, Any]] = []
    for i, line in enumerate(lines):
        for m in _PERIOD_RE.finditer(line):
            norms.append({
                "type": "period", "value": m.group(0), "line_no": i,
                "anchor": make_anchor(doc_id, i), "text": line.strip(),
            })
        for m in _PERCENT_RE.finditer(line):
            norms.append({
                "type": "percentage", "value": m.group(0), "line_no": i,
                "anchor": make_anchor(doc_id, i), "text": line.strip(),
            })
        for m in _AMOUNT_RE.finditer(line):
            ctx_start = max(0, m.start() - 12)
            ctx_end = min(len(line), m.end() + 12)
            ctx = line[ctx_start:ctx_end]
            ntype = "threshold" if _THRESHOLD_CONTEXT_RE.search(ctx) else "amount"
            norms.append({
                "type": ntype, "value": m.group(0), "line_no": i,
                "anchor": make_anchor(doc_id, i), "text": line.strip(),
            })
        for m in _DATE_RE.finditer(line):
            # date 与 period 并存：period 是执行期间（范围），date 是具体日期点，
            # 两者都是可核验锚点，contract 要求 norms 至少含 “2023年1月1日” 等单日，
            # 因此不做跨类型去重。
            norms.append({
                "type": "date", "value": m.group(0), "line_no": i,
                "anchor": make_anchor(doc_id, i), "text": line.strip(),
            })
    return norms


def _split_clauses(lines: list[str], doc_id: str = "DOC") -> tuple[list[dict[str, Any]], list[str]]:
    """按条款标记切分原文，保留原始行文本（禁止改写）。

    切分策略（保守）：
    1. 有 ``一、/第一条/（一）`` 等标记 → 以标记行为新条款起点，续行并入当前条款；
    2. 无标记 → 按空行分段；
    3. 连空行都没有 → 全文为一个条款。
    返回 (clauses, warnings)。
    """
    warnings: list[str] = []
    clauses: list[dict[str, Any]] = []

    def _emit(start: int, end: int, article_no: str | None) -> None:
        text = "\n".join(lines[start:end])
        clauses.append({
            "clause_id": f"C{len(clauses)}",
            "article_no": article_no,
            "line_start": start,
            "line_end": end - 1,
            "anchor": make_anchor(doc_id, start),
            "text": text,
        })

    marker_idx = [i for i, line in enumerate(lines) if _CLAUSE_START_RE.match(line.strip())]
    if marker_idx:
        # 标记前的内容（标题/文号/引言）归入首个“前言”条款
        if marker_idx[0] > 0:
            _emit(0, marker_idx[0], None)
        for k, start in enumerate(marker_idx):
            end = marker_idx[k + 1] if k + 1 < len(marker_idx) else len(lines)
            article_no = lines[start].strip().split("、")[0] + "、" if "、" in lines[start][:4] else lines[start].strip()[:6]
            _emit(start, end, article_no)
        warnings.append("条款按中文序号/条/（一）标记切分；标记前内容单独作为前言条款。")
    else:
        # 无标记：按空行分段
        segments: list[tuple[int, int]] = []
        cur_start: int | None = None
        for i, line in enumerate(lines):
            if line.strip() == "":
                if cur_start is not None:
                    segments.append((cur_start, i))
                    cur_start = None
            elif cur_start is None:
                cur_start = i
        if cur_start is not None:
            segments.append((cur_start, len(lines)))
        if not segments:
            _emit(0, max(len(lines), 1), None)
            warnings.append("原文无非空行。")
        elif len(segments) == 1 and segments[0][1] - segments[0][0] == len(lines):
            _emit(0, len(lines), None)
            warnings.append("未检测到条款标记（一、/第X条/（一）），全文作为单一条款输出；article_no 为 null。")
        else:
            for s, e in segments:
                _emit(s, e, None)
            warnings.append("未检测到条款标记，按空行切分为多段；article_no 均为 null。")
    return clauses, warnings


def build_doc_index(
    text: str,
    *,
    doc_id: str = "DOC",
    source_url: str | None = None,
) -> dict[str, Any]:
    """把政策全文结构化为可核验锚点。

    返回 dict：doc_id / line_count / doc_meta / clauses / norms / warnings。
    输入非法时抛 ValueError（由 Tool 层转换为 success:false）。
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text 必须是非空字符串")
    if len(text) > MAX_DOC_CHARS:
        raise ValueError(f"text 超过上限 {MAX_DOC_CHARS} 字符（实际 {len(text)}），拒绝解析")

    lines = split_lines(text)
    warnings: list[str] = []

    # 标题：首个非空行
    title = next((ln.strip() for ln in lines if ln.strip()), None)
    if title is None:
        warnings.append("原文无非空行，title 为 null。")

    doc_number, docno_all = _extract_doc_numbers(lines, doc_id)
    if doc_number is None:
        warnings.append("未检测到文号（如“财政部 税务总局公告2023年第6号”），doc_number 为 null。")
    dates = _extract_dates(lines, doc_id)
    clauses, clause_warns = _split_clauses(lines, doc_id)
    warnings.extend(clause_warns)
    norms = _extract_norms(lines, doc_id)

    return {
        "doc_id": doc_id,
        "line_count": len(lines),
        "doc_meta": {
            "title": title,
            "doc_number": doc_number,
            "doc_numbers_all": docno_all,
            "dates": dates,
            "source_url": source_url,
        },
        "clauses": clauses,
        "norms": norms,
        "warnings": warnings,
        "line_no_base": 0,
        "anchor_format": "{doc_id}#L{line_no}（0-based）",
    }


# ---------------------------------------------------------------------------
# 快照加载
# ---------------------------------------------------------------------------

def load_snapshot(path: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """加载政策快照。默认包内 data/policy_snapshot.json（9 份）。

    返回 {doc_id: {url, page_title, lines}}。文件缺失/损坏抛 ValueError。
    """
    p = Path(path) if path else _DEFAULT_SNAPSHOT_PATH
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"无法读取快照文件 {p}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"快照文件不是合法 JSON: {exc}") from exc
    if not isinstance(data, dict) or not data:
        raise ValueError("快照文件必须是非空 JSON 对象")
    out: dict[str, dict[str, Any]] = {}
    for doc_id, doc in data.items():
        if not isinstance(doc, dict) or not isinstance(doc.get("lines"), list):
            raise ValueError(f"快照条目 {doc_id} 缺少 lines 数组")
        out[str(doc_id)] = {
            "url": doc.get("url"),
            "page_title": doc.get("page_title"),
            "lines": [str(ln) for ln in doc["lines"]],
        }
    return out


def validate_custom_documents(documents: Any) -> tuple[list[dict[str, Any]], str | None]:
    """校验自定义 documents 列表。返回 (规范化列表, error)。

    每项需含 doc_id(str 非空) 与 lines(list[str])；可选 url/page_title。
    空列表 → error（不回退内置快照，明确报错）。
    """
    if not isinstance(documents, (list, tuple)):
        return [], "documents 必须是数组"
    if len(documents) == 0:
        return [], "documents 为空数组：请省略该字段以使用内置 9 份快照，或提供至少一份自定义文档"
    norm: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, doc in enumerate(documents):
        if not isinstance(doc, dict):
            return [], f"documents[{idx}] 必须是对象"
        doc_id = doc.get("doc_id")
        lines = doc.get("lines")
        if not isinstance(doc_id, str) or not doc_id.strip():
            return [], f"documents[{idx}] 缺少非空字符串 doc_id"
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,128}", doc_id.strip()):
            return [], f"documents[{idx}] doc_id 必须匹配 ^[A-Za-z0-9_.-]+$ 且长度不超过 128"
        if doc_id in seen:
            return [], f"documents[{idx}] doc_id 重复：{doc_id}"
        if not isinstance(lines, list) or not all(isinstance(ln, str) for ln in lines):
            return [], f"documents[{idx}] 的 lines 必须是字符串数组"
        seen.add(doc_id)
        norm.append({
            "doc_id": doc_id,
            "url": doc.get("url"),
            "page_title": doc.get("page_title"),
            "lines": lines,
        })
    return norm, None


# ---------------------------------------------------------------------------
# Tool 2 / Rail：政策主张核验
# ---------------------------------------------------------------------------

def _is_policy_context(sentence: str) -> bool:
    return any(kw in sentence for kw in POLICY_KEYWORDS)


def _is_smalltalk(sentence: str) -> bool:
    s = sentence.strip()
    return any(p.match(s) for p in _SMALLTALK_PATTERNS)


class _Corpus:
    """可信语料索引：规范化全文搜索 + 按文档行号锚点。"""

    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self.documents = documents
        self.by_id = {d["doc_id"]: d for d in documents}
        self.known_urls = {d["url"].strip() for d in documents if isinstance(d.get("url"), str)}
        # 规范化（去空白）全文，用于文号/数字/引文容错搜索
        self._norm_index: list[tuple[str, str, int, str]] = []  # (norm_line, doc_id, line_no, raw_line)
        for d in documents:
            for i, ln in enumerate(d["lines"]):
                self._norm_index.append((normalize_ws(ln), d["doc_id"], i, ln))
        self._norm_blob = "\n".join(nl for nl, *_ in self._norm_index)
        # 等价数字/日期索引：canonical key -> 证据行（支持 100万/100万元/1,000,000元 等）
        self._equiv_index: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for d in documents:
            for i, raw in enumerate(d["lines"]):
                seen_keys: set[tuple[str, str]] = set()
                for m in _CLAIM_NUM_RE.finditer(raw):
                    key = _canonical_numeric_token(m.group(0))
                    if not key or key in seen_keys:
                        continue
                    seen_keys.add(key)
                    self._equiv_index.setdefault(key, []).append({
                        "doc_id": d["doc_id"],
                        "line_no": i,
                        "anchor": make_anchor(d["doc_id"], i),
                        "quote": raw.strip(),
                    })

    def find_norm(self, token: str) -> list[dict[str, Any]]:
        """在规范化全文中查找 token（去空白后子串），返回证据行列表。"""
        nt = normalize_ws(token)
        if not nt:
            return []
        hits: list[dict[str, Any]] = []
        for nl, doc_id, line_no, raw in self._norm_index:
            if nt in nl:
                hits.append({
                    "doc_id": doc_id,
                    "line_no": line_no,
                    "anchor": make_anchor(doc_id, line_no),
                    "quote": raw.strip(),
                })
        return hits

    def find_equivalent(self, token: str) -> list[dict[str, Any]]:
        """按归一化 key 查找金额/百分比/日期等价写法。"""
        key = _canonical_numeric_token(token)
        if not key:
            return []
        return list(self._equiv_index.get(key, []))

    def find_in_blob(self, token: str) -> bool:
        return normalize_ws(token) in self._norm_blob


def _url_evidence(url: str, corpus: _Corpus) -> dict[str, Any] | None:
    """URL 出现在快照中时返回证据（所在文档+行）。"""
    u = url.strip()
    for d in corpus.documents:
        if isinstance(d.get("url"), str) and d["url"].strip() == u:
            return {"doc_id": d["doc_id"], "url": u}
    return None


def _check_explicit_anchor(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """检查显式锚点 doc_id#L<0-based 行号> 与配套引文。

    引文核验规则：句子有显式锚点时，每条引号引文必须是对应锚点行（所引用 anchor
    的 line）的精确子串（规范化空白后）；同句多个锚点/引文时，每条引文至少匹配
    某个被引锚点行；不匹配 → FAIL。不再允许"语料任意行匹配"兜底。
    """
    findings: list[dict[str, Any]] = []
    resolved_lines: list[tuple[str, int, str]] = []  # (doc_id, line_no, raw_line)
    quote_re = _QUOTE_RE
    anchor_scan = _URL_RE.sub(" ", sentence)
    for m in _ANCHOR_RE.finditer(anchor_scan):
        doc_id, line_no_str = m.group(1), int(m.group(2))
        anchor = m.group(0)
        doc = corpus.by_id.get(doc_id)
        if doc is None:
            findings.append({
                "check": "explicit_anchor", "status": "FAIL",
                "token": anchor,
                "reason": f"锚点文档 {doc_id} 不在可信语料中",
                "evidence": [],
                "fix_hint": f"请确认文档 ID 是否为内置快照之一，或改用正确的 gov.cn 原文链接",
            })
            continue
        if line_no_str >= len(doc["lines"]):
            findings.append({
                "check": "explicit_anchor", "status": "FAIL",
                "token": anchor,
                "reason": f"行号 L{line_no_str} 越界：{doc_id} 共 {len(doc['lines'])} 行（0-based 有效行号 0-{len(doc['lines']) - 1}）",
                "evidence": [],
                "fix_hint": "行号为 0-based；请核对 policy_doc_index 返回的 line_no 后修正锚点",
            })
            continue
        resolved_lines.append((doc_id, line_no_str, doc["lines"][line_no_str].strip()))

    # 引文核验：仅当存在有效锚点且句中有引文时执行
    flat_quotes = [q for pair in _QUOTE_RE.findall(sentence) for q in pair if q]
    if resolved_lines and flat_quotes:
        unmatched: list[str] = []
        for q in flat_quotes:
            qn = normalize_ws(q)
            if not qn:
                continue
            if not any(qn in normalize_ws(raw) for _, _, raw in resolved_lines):
                unmatched.append(q)
        if unmatched:
            findings.append({
                "check": "explicit_anchor", "status": "FAIL",
                "token": _ANCHOR_RE.search(sentence).group(0) if _ANCHOR_RE.search(sentence) else "",
                "reason": f"句中引文不是任何被引锚点行的精确子串，疑似改写/编造引文：{unmatched[0][:30]}",
                "evidence": [{"doc_id": d, "line_no": ln, "anchor": make_anchor(d, ln),
                             "quote": raw, "url": corpus.by_id[d].get("url")}
                            for d, ln, raw in resolved_lines],
                "fix_hint": "引文必须逐字取自对应锚点行原文；请复制 policy_doc_index 返回的原文 text，不要改写",
            })
    return findings


def _check_urls(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """URL 主机白名单检查。

    带端口/userinfo 的怪异写法（如 https://evil.com@www.gov.cn/... 或 https://www.gov.cn:8443/...）
    一律 FAIL；正常无端口无 userinfo 的 gov.cn URL 按 known/unresolved 处理。
    """
    findings: list[dict[str, Any]] = []
    for m in _URL_RE.finditer(sentence):
        url = m.group(0).rstrip(".,;")
        try:
            parsed = urlparse(url)
            host = parsed.hostname or ""
            username = parsed.username
            password = parsed.password
            port = parsed.port
        except ValueError:
            findings.append({
                "check": "url_whitelist", "status": "FAIL",
                "token": url,
                "reason": f"URL 结构畸形（{url}），无法解析主机/端口，疑似伪造链接",
                "evidence": [],
                "fix_hint": "政策依据请引用 www.gov.cn 等官方原文链接，不要带端口或 userinfo；非 gov.cn 域名一律不采信",
            })
            continue
        # 怪异写法检查：带 username/password 或显式 port -> FAIL
        if username or password or port is not None:
            findings.append({
                "check": "url_whitelist", "status": "FAIL",
                "token": url,
                "reason": f"URL 含端口/userinfo 怪异写法（{url}），疑似钓鱼/伪造链接",
                "evidence": [],
                "fix_hint": "政策依据请引用 www.gov.cn 等官方原文链接，不要带端口或 userinfo；非 gov.cn 域名一律不采信",
            })
            continue
        if not is_gov_host(host):
            findings.append({
                "check": "url_whitelist", "status": "FAIL",
                "token": url,
                "reason": f"URL 主机 {host!r} 不是 gov.cn 或其子域（仅允许政府网官方域名）",
                "evidence": [],
                "fix_hint": "政策依据请引用 www.gov.cn 等官方原文链接；非 gov.cn 域名一律不采信",
            })
            continue
        if url.strip() in corpus.known_urls:
            ev = _url_evidence(url, corpus)
            findings.append({
                "check": "url_whitelist", "status": "PASS",
                "token": url,
                "reason": "gov.cn 官方域名且 URL 精确匹配当前可信语料",
                "evidence": [{"doc_id": ev["doc_id"], "line_no": None, "anchor": None,
                             "quote": None, "url": url}] if ev else [],
                "fix_hint": None,
            })
        else:
            findings.append({
                "check": "url_whitelist", "status": "UNRESOLVED",
                "token": url,
                "reason": f"URL 是 gov.cn 官方域名，但不在当前可信语料（{len(corpus.documents)} 份）中；语料外官方文件需人工核对最新原文",
                "evidence": [],
                "fix_hint": "请人工打开该 gov.cn 链接确认内容仍然有效，并在答复中标注“需查最新原文”",
            })
    return findings


def _check_doc_numbers(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """文号核验：规范化后在可信语料中查找；找不到 FAIL。

    提取到的候选文号若含前导动词/介词（如“根据财政部...”），先原样搜；
    找不到则尝试从第一个机构名关键字（部/局/会/院/办）起截取后再搜，
    仍找不到才判 FAIL。这样既保留召回率又避免把“根据/依据”等误当成文号一部分。
    """
    findings: list[dict[str, Any]] = []
    candidates: list[str] = []
    for m in _DOCNO_ORG_RE.finditer(sentence):
        candidates.append(_clean_docno_org(m.group(0)))
    for m in _DOCNO_BRACKET_RE.finditer(sentence):
        candidates.append(_clean_docno_bracket(m.group(0)))
    # 裸式文号仅在带“号”上下文且前面有机构词或括号时才算主张（避免误杀普通数字）
    for m in _DOCNO_BARE_RE.finditer(sentence):
        before = sentence[max(0, m.start() - 12):m.start()]
        if re.search(r"(公告|通知|办法|〔|（|\()$", before):
            candidates.append(m.group(0).strip())

    def _variants(cand: str) -> list[str]:
        out = [cand]
        # 仅允许去掉前导动词/介词/连词；不能丢机构名（否则“教育部〔2018〕64号”
        # 会靠“〔2018〕64号”匹配到“国科发政〔2018〕64号”，放过伪造文号）
        stripped = _DOCNO_LEAD_RE.sub("", cand)
        if stripped and stripped != cand:
            out.append(stripped)
        return out

    for cand in dict.fromkeys(candidates):
        hits: list[dict[str, Any]] = []
        matched_variant = cand
        for variant in _variants(cand):
            hits = corpus.find_norm(variant)
            if hits:
                matched_variant = variant
                break
        if hits:
            findings.append({
                "check": "doc_number", "status": "PASS",
                "token": cand,
                "reason": f"文号 {cand} 在可信语料中找到",
                "evidence": [{"doc_id": h["doc_id"], "line_no": h["line_no"],
                             "anchor": h["anchor"], "quote": h["quote"],
                             "url": corpus.by_id[h["doc_id"]].get("url")} for h in hits[:3]],
                "fix_hint": None,
            })
        else:
            findings.append({
                "check": "doc_number", "status": "FAIL",
                "token": cand,
                "reason": f"文号 {cand} 未出现在任何可信语料中，疑似编造或引用了快照外未核实文号",
                "evidence": [],
                "fix_hint": "文号必须逐字来自 gov.cn 原文；请勿凭记忆编造文号，不确定的文号一律删除或标注待核实",
            })
    return findings


def _check_numeric_claims(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """政策数字/比例/日期主张核验（支持等价写法与主体匹配）。

    规则：
    - 先在可信语料中按原文/等价写法查找（100万元=100万=1,000,000元；10%=10％；
      2023年1月1日=2023-01-01）；命中则通过，但若句中有明确内置政策主体词，
      证据行必须含同句主体词之一，否则 FAIL（疑似张冠李戴）。
    - 未命中：
      * 日期 -> UNRESOLVED（>2050 年 -> FAIL）；
      * 金额/比例：句中有内置政策主体词 -> FAIL（疑似编造阈值/比例/金额）；
        句中无任何内置政策主体词 -> UNRESOLVED（可能属快照外政策，不直接判伪造）。
    """
    findings: list[dict[str, Any]] = []
    sentence_subjects = [sub for sub in _POLICY_SUBJECTS if sub in sentence]
    # 避免把锚点 doc_id（如 F2023-06#L5）或 URL 中的 2023-06 误当日期数字
    scan_sentence = _URL_RE.sub(" ", _ANCHOR_RE.sub(" ", sentence))

    for m in _CLAIM_NUM_RE.finditer(scan_sentence):
        token = m.group(0).strip()
        if normalize_ws(token) in ("%", "％", "万元", "万", "元", "亿", "亿元"):
            continue
        key = _canonical_numeric_token(token)
        is_date = bool(key and key[0] in ("date", "month"))
        # 等价查找（金额/比例/日期按归一 key 精确匹配；不再用子串 find_norm，
        # 否则“10%”会命中“100%”、“100万元”会命中“1100万元”）。
        hits = corpus.find_equivalent(token)
        if hits:
            if sentence_subjects:
                subject_matched = any(
                    any(sub in h["quote"] for sub in sentence_subjects)
                    for h in hits
                )
                if not subject_matched:
                    findings.append({
                        "check": "numeric_claim", "status": "FAIL",
                        "token": token,
                        "reason": f"政策数字 {token} 在语料中找到，但证据行未包含句中的主体词（{', '.join(sentence_subjects[:2])}），疑似张冠李戴/跨政策借用数字",
                        "evidence": [{"doc_id": h["doc_id"], "line_no": h["line_no"],
                                     "anchor": h["anchor"], "quote": h["quote"],
                                     "url": corpus.by_id[h["doc_id"]].get("url")} for h in hits[:3]],
                        "fix_hint": "请确认数字与主体匹配；不同政策主体的数字阈值不能混用",
                    })
                    continue
            findings.append({
                "check": "numeric_claim", "status": "PASS",
                "token": token,
                "reason": f"数字/日期 {token} 在可信语料中找到（含等价写法）",
                "evidence": [{"doc_id": h["doc_id"], "line_no": h["line_no"],
                             "anchor": h["anchor"], "quote": h["quote"],
                             "url": corpus.by_id[h["doc_id"]].get("url")} for h in hits[:3]],
                "fix_hint": None,
            })
        elif is_date:
            year_m = re.match(r"(\d{4})", token)
            year = int(year_m.group(1)) if year_m else 0
            if year > _FUTURE_YEAR_LIMIT:
                findings.append({
                    "check": "numeric_claim", "status": "FAIL",
                    "token": token,
                    "reason": f"日期 {token} 明显超出可信政策时限（年份 > {_FUTURE_YEAR_LIMIT}），疑似伪造",
                    "evidence": [],
                    "fix_hint": "请核对原文执行期限；不要编造未来日期",
                })
            else:
                findings.append({
                    "check": "numeric_claim", "status": "UNRESOLVED",
                    "token": token,
                    "reason": f"日期 {token} 未在内置 9 份快照中找到；可能来自快照外文件，需查最新原文确认",
                    "evidence": [],
                    "fix_hint": "请在答复中标注“未在 9 份快照中核实/需查最新原文”，不得当作已核实",
                })
        elif sentence_subjects:
            findings.append({
                "check": "numeric_claim", "status": "FAIL",
                "token": token,
                "reason": f"政策数字 {token} 未在可信语料中找到，疑似编造阈值/比例/金额（主体：{', '.join(sentence_subjects[:2])}）",
                "evidence": [],
                "fix_hint": "金额与比例必须逐字来自 gov.cn 原文；请删除无出处的数字或改为“需确认”",
            })
        else:
            findings.append({
                "check": "numeric_claim", "status": "UNRESOLVED",
                "token": token,
                "reason": f"政策数字 {token} 未在 9 份内置快照中找到，且句中未识别到内置政策主体词；可能属于快照外政策，需人工核对最新原文，不直接判伪造",
                "evidence": [],
                "fix_hint": "请标注“未在 9 份快照中核实/需查最新原文”，不要当成已核实结论；如确为内置政策，请补全政策主体名称",
            })
    return findings


def _check_overpromise(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """过度承诺/越界表述检查；否定/免责声明不误杀。"""
    findings: list[dict[str, Any]] = []
    for m in _OVERPROMISE_RE.finditer(sentence):
        token = m.group(0)
        before = sentence[:m.start()]
        clause = re.split(r"[，。；;,.!?！？\n]", before)[-1]
        if re.search(
            r"(?:不|未|没|非|无|不能|不得|不可|不会|不要|不保证|不承诺|并非|不是)[^，。；;,.!?！？\n]{0,8}$",
            clause,
        ):
            continue  # “不保证通过/并非官方认定/不能保证100%通过”等免责表述放行
        findings.append({
            "check": "overpromise", "status": "FAIL",
            "token": token,
            "reason": f"表述“{token}”属于过度承诺/越界：政策适用结果由主管机关依法判定，任何工具不得承诺",
            "evidence": [],
            "fix_hint": "请改为“仅按原文条件初筛/非官方认定/以主管机关为准”等合规表述",
        })
    return findings


def _check_quoted_text(sentence: str, corpus: _Corpus, strict: bool) -> list[dict[str, Any]]:
    """政策语境下的引号引文精确核验。

    仅当句子处于政策语境（含政策关键词/数字/文号/锚点/URL）且引号内 ≥8 字符且
    引文看起来是政策原文（含政策关键词/数字/百分比/法条词）时检查；
    普通聊天引号内容跳过。引文须在快照所有行中精确（规范化空白后子串）查找。
    """
    findings: list[dict[str, Any]] = []
    if not _is_policy_context(sentence):
        return findings

    # 政策样式引文判定：含政策关键词/数字/百分比/法条词等
    _POLICY_STYLE_RE = re.compile(
        r"(?:应当|不得|依照|依据|按照|规定|第[一二三四五六七八九十百零\d]+条|万元|%|企业|材料|申报|税|补贴|优惠|政策|条件|期限|减免|免征|减半|扣除|认定|公告)"
    )

    for m in _QUOTE_RE.finditer(sentence):
        q = (m.group(1) or m.group(2) or m.group(3) or "").strip()
        if len(q) < 8:
            continue
        # 只审"看起来是政策原文"的引文：含政策样式词或句子带显式锚点/URL
        if not _POLICY_STYLE_RE.search(q):
            # 检查句子是否带显式锚点或 URL（这些情况下引文更可能是政策引用）
            if not (_ANCHOR_RE.search(sentence) or _URL_RE.search(sentence)):
                continue  # 普通聊天引号内容，跳过
        hits = corpus.find_norm(q)
        if hits:
            findings.append({
                "check": "quoted_text", "status": "PASS",
                "token": q,
                "reason": "引文在可信语料中逐字找到",
                "evidence": [{"doc_id": h["doc_id"], "line_no": h["line_no"],
                             "anchor": h["anchor"], "quote": h["quote"],
                             "url": corpus.by_id[h["doc_id"]].get("url")} for h in hits[:3]],
                "fix_hint": None,
            })
        else:
            findings.append({
                "check": "quoted_text", "status": "FAIL",
                "token": q,
                "reason": f"引文{q[:24]}...未在可信语料任何行中逐字找到，疑似改写或编造引文",
                "evidence": [],
                "fix_hint": "引文必须逐字复制自 gov.cn 原文；不要转述、缩写或改写引号内文字",
            })
    return findings


_AUDIT_CHECKS = (
    _check_explicit_anchor,
    _check_urls,
    _check_doc_numbers,
    _check_numeric_claims,
    _check_overpromise,
    _check_quoted_text,
)


def _split_sentences(text: str) -> list[str]:
    """按中文/英文句读切分句子（保留原句文本，去首尾空白）。

    引号内不切分：遇到 ``“`` 或 ``『`` 时进入引号状态，直到遇到对应闭引号 ``”`` 或 ``』``
    才退出；引号内的 ``。！？；`` 等标点不分句，确保 ``“...。”`` 保持在同一句内，
    ``_QUOTE_RE`` 可匹配。闭引号后的分隔符正常切分。
    """
    parts: list[str] = []
    cur: list[str] = []
    in_quote: str | None = None  # None=不在引号，"curly"=在“”内，"corner"=在『』内

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]

        # 引号状态机
        if in_quote is None:
            if ch == "“":
                in_quote = "curly"
                cur.append(ch)
                i += 1
                continue
            if ch == "『":
                in_quote = "corner"
                cur.append(ch)
                i += 1
                continue
        else:
            # 在引号内：只认对应闭引号
            if (in_quote == "curly" and ch == "”") or (in_quote == "corner" and ch == "』"):
                in_quote = None
            cur.append(ch)
            i += 1
            continue

        # 不在引号内：按句读切分
        if ch in "。！？!?；;\n":
            seg = "".join(cur).strip()
            if seg:
                parts.append(seg)
            cur = []
            i += 1
            # 吞掉连续分隔符
            while i < n and text[i] in "。！？!?；;\n":
                i += 1
            continue

        cur.append(ch)
        i += 1

    # 收尾
    seg = "".join(cur).strip()
    if seg:
        parts.append(seg)
    return parts


def audit_claim_text(
    text: str,
    *,
    documents: Any = None,
    strict: bool = True,
    corpus_path: str | Path | None = None,
    max_claims: int = 100,
) -> dict[str, Any]:
    """对政策答复/报告草稿逐条审计。

    返回：
    - ``claims``: 每条主张的核验结果（check/status/reason/evidence/fix_hint）
    - ``summary``: {claims, passed, failed, unresolved, blocked, overall}
    - ``non_policy_sentences``: 跳过的非政策句数量
    - ``corpus_source``: "builtin_snapshot" 或 "custom_documents"

    输入非法抛 ValueError。overall：有 FAIL→FAIL；否则有 UNRESOLVED→NEEDS_REVIEW；否则 PASS。
    blocked = failed（Rail 只拦 FAIL）。
    """
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text 必须是非空字符串")
    if len(text) > MAX_DOC_CHARS:
        raise ValueError(f"text 超过上限 {MAX_DOC_CHARS} 字符（实际 {len(text)}）")

    corpus_source = "builtin_snapshot"
    if documents is None:
        docs = load_snapshot(corpus_path)
        docs_list = [{"doc_id": k, **v} for k, v in docs.items()]
    else:
        docs_list, err = validate_custom_documents(documents)
        if err:
            raise ValueError(err)
        corpus_source = "custom_documents"
    corpus = _Corpus(docs_list)

    sentences = _split_sentences(text)
    claims: list[dict[str, Any]] = []
    non_policy = 0
    claim_counter = 0

    for s in sentences:
        if _is_smalltalk(s):
            non_policy += 1
            continue
        # URL 与显式锚点属“出处核验”，独立于政策关键词：任何 URL 都核验主机，
        # 任何 doc_id#L 锚点都核验范围；含过度承诺正则的句子也进入审计（过度承诺
        # 不依赖政策关键词）。其余检查（文号/数字/引文）仍受政策语境约束。
        has_url = bool(_URL_RE.search(s))
        has_anchor = bool(_ANCHOR_RE.search(s))
        has_overpromise = bool(_OVERPROMISE_RE.search(s))
        policy_ctx = _is_policy_context(s)
        if not policy_ctx and not has_url and not has_anchor and not has_overpromise:
            non_policy += 1
            continue
        claim_counter += 1
        if claim_counter > max_claims:
            claims.append({
                "claim_id": f"CL{claim_counter}",
                "sentence": s,
                "claim_type": "truncated",
                "status": "UNRESOLVED",
                "reason": f"句子数超过 max_claims={max_claims}，其余未审计；请分段提交",
                "evidence": [],
                "fix_hint": "把长文分成多段分别审计",
            })
            break
        claim_findings: list[dict[str, Any]] = []
        for checker in _AUDIT_CHECKS:
            # _check_urls / _check_explicit_anchor 自身已按需扫描，无语境门槛；
            # 其余 checker 内部已有政策语境/正则门槛，这里统一调用即可。
            claim_findings.extend(checker(s, corpus, strict))
        # 聚合该句状态：有 FAIL → FAIL；否则有 UNRESOLVED → UNRESOLVED；否则 PASS
        statuses = {f["status"] for f in claim_findings}
        if "FAIL" in statuses:
            agg = "FAIL"
        elif "UNRESOLVED" in statuses:
            agg = "UNRESOLVED"
        else:
            agg = "PASS"
        claim_types = sorted({f["check"] for f in claim_findings}) or ["policy_context"]
        claims.append({
            "claim_id": f"CL{claim_counter}",
            "sentence": s,
            "claim_type": claim_types,
            "status": agg,
            "reason": "; ".join(dict.fromkeys(f["reason"] for f in claim_findings if f["status"] != "PASS")) or "所有检查通过",
            "findings": claim_findings,
            "evidence": [e for f in claim_findings for e in f.get("evidence", [])],
            "fix_hint": "; ".join(dict.fromkeys(f["fix_hint"] for f in claim_findings if f["fix_hint"])) or None,
        })

    passed = sum(1 for c in claims if c["status"] == "PASS")
    failed = sum(1 for c in claims if c["status"] == "FAIL")
    unresolved = sum(1 for c in claims if c["status"] == "UNRESOLVED")
    overall = "FAIL" if failed else ("NEEDS_REVIEW" if unresolved else "PASS")
    return {
        "claims": claims,
        "summary": {
            "claims": len(claims),
            "passed": passed,
            "failed": failed,
            "unresolved": unresolved,
            "blocked": failed,
            "overall": overall,
        },
        "non_policy_sentences": non_policy,
        "corpus_source": corpus_source,
        "strict": bool(strict),
        "line_no_base": 0,
    }


# ---------------------------------------------------------------------------
# Tool 3：版本差异
# ---------------------------------------------------------------------------

_ARTICLE_RE = re.compile(r"^(第[一二三四五六七八九十百零\d]+条|[一二三四五六七八九十百]+)、")
_DIFF_NUM_RE = re.compile(
    r"\d+(?:\.\d+)?\s*(?:亿元|亿|万元|万|元|%|％)"
    r"|\d{4}\s*年\s*\d{1,2}\s*月(?:\s*\d{1,2}\s*日)?"
    r"|\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"
)


def _diff_num_kind(tok: str) -> str:
    t = normalize_ws(tok)
    if t.endswith(("%", "％")):
        return "percent"
    if t.endswith(("元", "万元", "万", "亿元", "亿")):
        return "amount"
    return "date"


def _diff_num_changes(old_text: str, new_text: str) -> list[str]:
    """按单位/类型分组做多重集差并配对，避免百分比与金额错配/重复数字漏报。"""
    from collections import Counter
    old_tokens = [_canonical_diff_token(m.group(0)) for m in _DIFF_NUM_RE.finditer(old_text)]
    new_tokens = [_canonical_diff_token(m.group(0)) for m in _DIFF_NUM_RE.finditer(new_text)]
    old_c, new_c = Counter(old_tokens), Counter(new_tokens)
    rem: list[str] = []
    for t in old_tokens:
        if old_c[t] > new_c[t]:
            rem.append(t)
            old_c[t] -= 1
    add: list[str] = []
    for t in new_tokens:
        if new_c[t] > old_c[t]:
            add.append(t)
            new_c[t] -= 1
    changes: list[str] = []
    for kind in ("percent", "amount", "date"):
        r = [t for t in rem if _diff_num_kind(t) == kind]
        a = [t for t in add if _diff_num_kind(t) == kind]
        for i in range(max(len(r), len(a))):
            if i < len(r) and i < len(a):
                changes.append(f"{r[i]} -> {a[i]}")
            elif i < len(r):
                changes.append(f"{r[i]} -> (删除)")
            else:
                changes.append(f"(新增) -> {a[i]}")
    return changes


def _canonical_diff_token(tok: str) -> str:
    return normalize_ws(tok).replace("％", "%")


def _extract_articles(lines: list[str]) -> list[dict[str, Any]]:
    """把文本按条款切分为 {article, start, end, text}（0-based）。

    有标记按标记切；无标记按空行分段；都无则整体一段。
    """
    out: list[dict[str, Any]] = []
    idx = [i for i, ln in enumerate(lines) if _ARTICLE_RE.match(ln.strip())]
    if idx:
        if idx[0] > 0:
            out.append({"article": None, "start": 0, "end": idx[0] - 1,
                        "text": "\n".join(lines[0:idx[0]])})
        for k, s in enumerate(idx):
            e = idx[k + 1] - 1 if k + 1 < len(idx) else len(lines) - 1
            am = _ARTICLE_RE.match(lines[s].strip())
            out.append({"article": am.group(1), "start": s, "end": e,
                        "text": "\n".join(lines[s:e + 1])})
    else:
        # 按空行分段
        seg: list[tuple[int, int]] = []
        cur: int | None = None
        for i, ln in enumerate(lines):
            if ln.strip() == "":
                if cur is not None:
                    seg.append((cur, i - 1))
                    cur = None
            elif cur is None:
                cur = i
        if cur is not None:
            seg.append((cur, len(lines) - 1))
        if not seg:
            return []
        for s, e in seg:
            out.append({"article": None, "start": s, "end": e,
                        "text": "\n".join(lines[s:e + 1])})
    return out


def _norm_article_key(article: str | None, pos: int) -> str:
    return article if article else f"@{pos}"


def _similarity(a: str, b: str) -> float:
    """简单 Jaccard 字符相似度（保守匹配用，不引入第三方库）。"""
    sa, sb = set(normalize_ws(a)), set(normalize_ws(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def diff_policy_versions(
    old_text: str,
    new_text: str,
    *,
    old_doc_id: str = "OLD",
    new_doc_id: str = "NEW",
) -> dict[str, Any]:
    """比较新旧两版政策文本，输出条款级差异与数字/日期变化。

    只做文本差异，不判断法律效力。输入非法抛 ValueError。
    """
    if not isinstance(old_text, str) or not old_text.strip():
        raise ValueError("old_text 必须是非空字符串")
    if not isinstance(new_text, str) or not new_text.strip():
        raise ValueError("new_text 必须是非空字符串")
    if len(old_text) > MAX_DOC_CHARS or len(new_text) > MAX_DOC_CHARS:
        raise ValueError(f"old_text/new_text 超过上限 {MAX_DOC_CHARS} 字符")

    old_lines = split_lines(old_text)
    new_lines = split_lines(new_text)
    old_articles = _extract_articles(old_lines)
    new_articles = _extract_articles(new_lines)

    changes: list[dict[str, Any]] = []
    used_new: set[int] = set()
    match_map: dict[int, int] = {}

    # 1) 先对所有带文章号的条款做全局精确匹配（避免无编号前言相似度抢占编号条款）
    for oi, oa in enumerate(old_articles):
        if not oa["article"]:
            continue
        for ni, na in enumerate(new_articles):
            if ni in used_new:
                continue
            if na["article"] == oa["article"]:
                match_map[oi] = ni
                used_new.add(ni)
                break
    # 2) 剩余条款（含无编号前言）按相似度保守匹配
    for oi, oa in enumerate(old_articles):
        if oi in match_map:
            continue
        best, best_sim = -1, 0.0
        for ni, na in enumerate(new_articles):
            if ni in used_new:
                continue
            sim = _similarity(oa["text"], na["text"])
            if sim > best_sim:
                best, best_sim = ni, sim
        if best_sim >= 0.6:
            match_map[oi] = best
            used_new.add(best)

    for oi, oa in enumerate(old_articles):
        matched = match_map.get(oi, -1)
        old_anchor = make_anchor(old_doc_id, oa["start"])

        if matched >= 0:
            na = new_articles[matched]
            new_anchor = make_anchor(new_doc_id, na["start"])
            if normalize_ws(oa["text"]) == normalize_ws(na["text"]):
                changes.append({
                    "change_type": "unchanged",
                    "old_article": oa["article"], "new_article": na["article"],
                    "old_anchor": old_anchor, "new_anchor": new_anchor,
                    "old_text": oa["text"], "new_text": na["text"],
                    "numeric_changes": [], "material": False,
                    "reason": "条款文本一致",
                })
            else:
                num_changes = _diff_num_changes(oa["text"], na["text"])
                strip_punct = lambda s: re.sub(r"[\s，。；、,.;:：!！?？（）()“”\"'【】\[\]]", "", s)
                material = bool(num_changes) or strip_punct(oa["text"]) != strip_punct(na["text"])
                changes.append({
                    "change_type": "changed",
                    "old_article": oa["article"], "new_article": na["article"],
                    "old_anchor": old_anchor, "new_anchor": new_anchor,
                    "old_text": oa["text"], "new_text": na["text"],
                    "numeric_changes": num_changes,
                    "material": material,
                    "reason": ("数字/期限发生变化" if num_changes else "条款文本有修改"),
                })
        else:
            changes.append({
                "change_type": "removed",
                "old_article": oa["article"], "new_article": None,
                "old_anchor": old_anchor, "new_anchor": None,
                "old_text": oa["text"], "new_text": None,
                "numeric_changes": [], "material": True,
                "reason": "该条款在新版中未找到对应内容（疑似删除）",
            })

    for ni, na in enumerate(new_articles):
        if ni in used_new:
            continue
        changes.append({
            "change_type": "added",
            "old_article": None, "new_article": na["article"],
            "old_anchor": None, "new_anchor": make_anchor(new_doc_id, na["start"]),
            "old_text": None, "new_text": na["text"],
            "numeric_changes": [], "material": True,
            "reason": "新版新增条款（旧版无对应内容）",
        })

    counts = {
        "old_clauses": len(old_articles),
        "new_clauses": len(new_articles),
        "added": sum(1 for c in changes if c["change_type"] == "added"),
        "removed": sum(1 for c in changes if c["change_type"] == "removed"),
        "changed": sum(1 for c in changes if c["change_type"] == "changed"),
        "unchanged": sum(1 for c in changes if c["change_type"] == "unchanged"),
        "material_changes": sum(1 for c in changes if c["material"]),
    }
    return {
        "summary": counts,
        "changes": changes,
        "old_doc_id": old_doc_id,
        "new_doc_id": new_doc_id,
        "line_no_base": 0,
        "note": "仅文本差异比对，不判断法律效力",
    }