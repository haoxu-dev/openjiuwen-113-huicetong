# -*- coding: utf-8 -*-
"""惠策通 · 报告独立复核 CLI（纯标准库，离线）

评委下载「惠策通核对报告-*.html」后，本地复核报告里的判定/证据是否真实，
防止伪造引用。不执行 JS、不联网、不改报告文件。

用法：
    python demo/verify_report.py <报告.html>
    python demo/verify_report.py <报告.html> --json
    python demo/verify_report.py <报告.html> --corpus <corpus.json>

默认语料：脚本同目录 corpus.json。
退出码：0 全部通过；1 证据/结构失败；2 用法错误（参数/文件不存在等）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

VALID_LEVELS = ("强匹配", "需确认", "不适用")

# 引用条数期望下限（与页面 5 条政策判定一致）
MIN_CARDS = 5

SUMMARY_RE = re.compile(
    r"本次按原文条件初步核对：\s*(\d+)\s*条强匹配、\s*(\d+)\s*条需确认、\s*(\d+)\s*条不适用")
ANCHOR_RE = re.compile(r"^(?P<doc>[A-Za-z0-9][A-Za-z0-9_.\-]*)#L(?P<n>\d+)$")
EV_META_RE = re.compile(r"锚点：(.+?)\s*·\s*行号：L(\S+)")

# 报告中允许出现的 URL host 域名（精确等于或为 .gov.cn 子域）
ALLOWED_HOST_SUFFIX = "gov.cn"

# 自闭合/空标签：不入栈
_VOID_TAGS = ("meta", "br", "img", "link", "input", "hr")

# 文本桶名
_B_SUMMARY = "summary"
_B_VNAME = "vname"
_B_LV = "lv"
_B_EV_META = "ev_meta"
_B_EV_QUOTE = "ev_quote"
_B_EV_URL = "ev_url"
_B_MAT_EV_URL = "mat_ev_url"
_B_ROW_LINE = "row_line"

# ev-url 容器文本前缀（buildReviewReport 输出为「gov.cn 原文：<url>」）
_EV_URL_PREFIX = "gov.cn 原文："


class UsageError(Exception):
    """参数/文件读取类错误 → 退出码 2。"""


class VerifyError(Exception):
    """证据/结构校验失败 → 退出码 1。"""


class ReportParser(HTMLParser):
    """从 buildReviewReport() 输出的 HTML 抽取结构：摘要句、判定卡、材料引用、全部 URL。

    只关心 class（精确匹配，非子串）：count-line / vcard / vname / lv / ev /
    ev-meta / quote-box / ev-url / sec-item / row-line。其余标签仅做栈平衡。
    桶机制：遇到目标容器开标签时开一个命名桶并记录栈深；桶内文本累积；
    该容器闭标签（栈深配对）时落盘，按桶名分发到对应字段。
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, list[str], int]] = []  # (tag, classes, depth)
        self.summary_text: str | None = None
        self.cards: list[dict] = []
        self.material_cites: list[dict] = []
        self.material_seen = False
        self.urls: list[str] = []
        # 文本桶栈：[name, [text...], open_depth]
        self._buckets: list[list] = []
        # 卡片/证据上下文
        self._card: dict | None = None
        self._ev: dict | None = None
        # 材料草稿上下文（栈深；-1 表示不在 sec-item 内）
        self._sec_item_depth = -1

    @property
    def _in_sec_item(self) -> bool:
        return self._sec_item_depth >= 0

    # ---- 桶操作
    def _open_bucket(self, name: str) -> None:
        self._buckets.append([name, [], len(self.stack)])

    def _close_top_bucket(self) -> tuple[str, str] | None:
        if not self._buckets:
            return None
        name, parts, _depth = self._buckets.pop()
        return name, "".join(parts)

    def _append_bucket(self, data: str) -> None:
        if self._buckets:
            self._buckets[-1][1].append(data)

    # ---- HTMLParser 钩子
    def handle_starttag(self, tag: str, attrs) -> None:
        attrs_d = {k: (v or "") for k, v in attrs}
        cls = attrs_d.get("class", "").split()
        href = attrs_d.get("href")
        if href:
            self.urls.append(href)
        if tag in _VOID_TAGS:
            return
        self.stack.append((tag, cls, len(self.stack)))

        if "count-line" in cls:
            self._open_bucket(_B_SUMMARY)
        elif "vcard" in cls:
            self._card = {"name": None, "level": None, "evs": []}
            self.cards.append(self._card)
        elif "vname" in cls and self._card is not None and self._card["name"] is None:
            self._open_bucket(_B_VNAME)
        elif "lv" in cls and self._card is not None:
            self._open_bucket(_B_LV)
        elif "ev" in cls and self._card is not None:
            # 精确匹配：ev-meta / ev-url 不是证据容器
            self._ev = {"anchor_raw": None, "quote": None, "url": None}
            self._card["evs"].append(self._ev)
        elif "ev-meta" in cls and self._ev is not None:
            self._open_bucket(_B_EV_META)
        elif "quote-box" in cls and self._ev is not None:
            self._open_bucket(_B_EV_QUOTE)
        elif "ev-url" in cls:
            if self._in_sec_item:
                self._open_bucket(_B_MAT_EV_URL)
            elif self._ev is not None:
                self._open_bucket(_B_EV_URL)
        elif "sec-item" in cls:
            self._sec_item_depth = len(self.stack)
            self.material_seen = True
        elif "row-line" in cls:
            self._open_bucket(_B_ROW_LINE)

    def handle_endtag(self, tag: str) -> None:
        # 弹到最近匹配的开标签（容错未闭合）
        match_idx = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                match_idx = i
                break
        if match_idx is None:
            return
        closed_depth = self.stack[match_idx][2]
        closed_cls = self.stack[match_idx][1]
        del self.stack[match_idx:]

        # 关闭深度 >= 桶开启深度的桶（桶容器已闭合）
        while self._buckets and self._buckets[-1][2] >= closed_depth:
            closed = self._close_top_bucket()
            if closed and closed[1]:
                self._dispatch(closed[0], closed[1])

        # 仅当被弹掉的栈帧本身是 sec-item 容器时才离开材料草稿上下文
        # （子元素如 h3 的栈深也等于 sec-item 栈深，不能据此误判）
        if self._sec_item_depth >= 0 and "sec-item" in closed_cls:
            self._sec_item_depth = -1
            self._ev = None

    def handle_data(self, data: str) -> None:
        if data:
            self._append_bucket(data)

    def close(self) -> None:
        super().close()
        # 容错：未闭合的桶强制落盘
        while self._buckets:
            closed = self._close_top_bucket()
            if closed and closed[1]:
                self._dispatch(closed[0], closed[1])

    def _dispatch(self, name: str, text: str) -> None:
        """按桶名把文本分发到对应字段。"""
        if name == _B_SUMMARY:
            if self.summary_text is None:
                self.summary_text = text
        elif name == _B_VNAME:
            if self._card is not None and self._card["name"] is None:
                self._card["name"] = text.strip()
        elif name == _B_LV:
            if self._card is not None and self._card["level"] is None:
                self._card["level"] = text.strip()
        elif name == _B_EV_META:
            if self._ev is not None and self._ev["anchor_raw"] is None:
                self._ev["anchor_raw"] = text
        elif name == _B_EV_QUOTE:
            if self._ev is not None and self._ev["quote"] is None:
                self._ev["quote"] = text
        elif name == _B_EV_URL:
            if self._ev is not None and self._ev["url"] is None:
                self._ev["url"] = text.strip()
                if self._ev["url"].startswith(_EV_URL_PREFIX):
                    self._ev["url"] = self._ev["url"][len(_EV_URL_PREFIX):].strip()
        elif name == _B_MAT_EV_URL:
            if self._in_sec_item and self.material_cites:
                cite = self.material_cites[-1]
                if cite.get("url") is None:
                    url = text.strip()
                    if url.startswith(_EV_URL_PREFIX):
                        url = url[len(_EV_URL_PREFIX):].strip()
                    cite["url"] = url
        elif name == _B_ROW_LINE:
            # 材料草稿引用行：引句：“...”（锚点：<anchor> · L<line>）
            if not self._in_sec_item:
                return
            m = _parse_cite_line(text)
            if m:
                self.material_cites.append(m)


def _parse_cite_line(text: str) -> dict | None:
    """解析 row-line 文本 → {quote, anchor, line, url(None)}；不匹配返回 None。

    形如：引句：“...”（锚点：<anchor> · L<line>）
    引号用全角 “ ”；行号允许 —（缺失）或数字。
    """
    m = re.search(r"引句：\u201c(.*)\u201d（锚点：(.+?)\s*·\s*L(\S+?)）", text)
    if not m:
        return None
    return {"quote": m.group(1), "anchor": m.group(2).strip(),
            "line": m.group(3).strip(), "url": None}


def parse_report(html_text: str) -> ReportParser:
    p = ReportParser()
    p.feed(html_text)
    p.close()
    return p


def load_corpus(path: Path) -> dict:
    if not path.exists():
        raise UsageError(f"语料文件不存在：{path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise UsageError(f"语料文件无法读取/解析：{path}（{e}）") from e
    if not isinstance(data, dict) or not data:
        raise UsageError(f"语料文件格式不正确（应为非空 JSON 对象）：{path}")
    for doc_id, doc in data.items():
        if not isinstance(doc, dict) or "lines" not in doc or "url" not in doc:
            raise UsageError(f"语料条目缺少 lines/url 字段：{doc_id}")
        if not isinstance(doc["lines"], list):
            raise UsageError(f"语料条目 lines 不是数组：{doc_id}")
    return data


def _check_url_host(url: str, where: str, failures: list[str]) -> None:
    """URL 必须 http(s)，host 精确等于 gov.cn 或为其 .gov.cn 子域。"""
    try:
        parsed = urlparse(url)
    except ValueError as e:
        failures.append(f"{where}：URL 无法解析（{e}）：{url}")
        return
    if parsed.scheme not in ("http", "https"):
        failures.append(f"{where}：URL 协议必须是 http/https：{url}")
        return
    host = (parsed.hostname or "").lower().rstrip(".")
    gov_suffix = "." + ALLOWED_HOST_SUFFIX
    if not host or not (host == ALLOWED_HOST_SUFFIX
                        or (host.endswith(gov_suffix) and len(host) > len(gov_suffix))):
        failures.append(f"{where}：URL 域名必须是 gov.cn 或其子域（如 www.gov.cn）：{url}")


def verify_report(html_text: str, corpus: dict, report_name: str) -> dict:
    """核心校验。返回结构化结果；失败项进 failures，不抛异常。"""
    failures: list[str] = []
    parser = parse_report(html_text)

    # 1. 摘要句
    summary = parser.summary_text
    counts = None
    if summary is None:
        failures.append("未找到摘要句（class=count-line 的段落）")
        m = SUMMARY_RE.search(html_text)
        if m:
            counts = {"strong": int(m.group(1)), "check": int(m.group(2)),
                      "na": int(m.group(3))}
    else:
        m = SUMMARY_RE.search(summary)
        if m is None:
            failures.append(
                f"摘要句格式不符（应为「本次按原文条件初步核对：X 条强匹配、Y 条需确认、Z 条不适用」）：{summary}")
        else:
            counts = {"strong": int(m.group(1)), "check": int(m.group(2)),
                      "na": int(m.group(3))}

    # 2. 判定卡
    cards = parser.cards
    if len(cards) < MIN_CARDS:
        failures.append(f"判定卡不足：期望至少 {MIN_CARDS} 张，实际 {len(cards)} 张")
    names_seen: set[str] = set()
    level_counts = {"强匹配": 0, "需确认": 0, "不适用": 0}
    citation_total = 0

    for idx, card in enumerate(cards, 1):
        label = f"第 {idx} 张卡"
        name = card.get("name")
        if not name or not name.strip():
            failures.append(f"{label}：政策名（span.vname）为空")
        else:
            name = name.strip()
            if name in names_seen:
                failures.append(f"{label}：政策名重复：{name}")
            names_seen.add(name)
        level = card.get("level")
        if level not in VALID_LEVELS:
            failures.append(f"{label}：等级非法：{level!r}（应为 强匹配/需确认/不适用 之一）")
        else:
            level_counts[level] += 1

        evs = card.get("evs") or []
        if not evs:
            failures.append(f"{label}（{name or '未命名'}）：缺少原文证据（div.ev）")
        for ev_i, ev in enumerate(evs, 1):
            citation_total += 1
            ev_label = f"{label} 证据 {ev_i}"
            meta = ev.get("anchor_raw") or ""
            am = EV_META_RE.search(meta)
            if not am:
                failures.append(
                    f"{ev_label}：ev-meta 格式不符（应为「锚点：<anchor> · 行号：L<line>」）：{meta!r}")
                continue
            anchor, line_raw = am.group(1).strip(), am.group(2).strip()
            ev["anchor"] = anchor
            ev["line_raw"] = line_raw
            # 行号
            if not line_raw.isdigit():
                failures.append(f"{ev_label}：行号不是数字：L{line_raw}")
                line_no = None
            else:
                line_no = int(line_raw)
            # 锚点格式 <doc_id>#L<n>
            am2 = ANCHOR_RE.match(anchor)
            if not am2:
                failures.append(f"{ev_label}：锚点格式不符（应为 <doc_id>#L<n>）：{anchor}")
                continue
            doc_id, anchor_n = am2.group("doc"), int(am2.group("n"))
            if doc_id not in corpus:
                failures.append(f"{ev_label}：锚点 doc_id 不在语料中：{doc_id}")
                continue
            if line_no is not None and anchor_n != line_no:
                failures.append(
                    f"{ev_label}：锚点行号与 ev-meta 行号不一致：锚点 L{anchor_n} ≠ 行号 L{line_no}")
            lines = corpus[doc_id]["lines"]
            # 产品锚点约定：行号为 corpus.json lines 的 0 基索引（见 demo/README.md）。
            if not (0 <= anchor_n < len(lines)):
                failures.append(f"{ev_label}：行号越界：L{anchor_n}（文档共 {len(lines)} 行，锚点 0 基）")
                continue
            # 引句精确一致（HTML 已由 convert_charrefs 解码）
            quote = ev.get("quote")
            if quote is None:
                failures.append(f"{ev_label}：缺少引句（div.quote-box）")
            else:
                expected = lines[anchor_n].strip()
                got = quote.strip()
                if got != expected:
                    failures.append(
                        f"{ev_label}：引句与语料不一致（{doc_id}#L{anchor_n}）\n"
                        f"  报告：{got!r}\n  语料：{expected!r}")
            # URL
            url = ev.get("url")
            if url is None:
                failures.append(f"{ev_label}：缺少 gov.cn 原文 URL（div.ev-url）")
            else:
                _check_url_host(url, ev_label, failures)
                expected_url = corpus[doc_id]["url"]
                if url != expected_url:
                    failures.append(
                        f"{ev_label}：URL 与语料不一致：报告 {url!r} ≠ 语料 {expected_url!r}")

    # 3. 统计与摘要一致
    if counts is not None:
        actual = {"强匹配": level_counts["强匹配"], "需确认": level_counts["需确认"],
                  "不适用": level_counts["不适用"]}
        if (level_counts["强匹配"] != counts["strong"]
                or level_counts["需确认"] != counts["check"]
                or level_counts["不适用"] != counts["na"]):
            failures.append(
                f"摘要计数与卡片不符：摘要 {counts}，卡片实际 {actual}")

    # 4. 材料草稿引用（sec-item 内 row-line）——存在才校验，兼容 v22
    cite_rows = parser.material_cites if parser.material_seen else []
    for ci, cite in enumerate(cite_rows, 1):
        cl = f"材料草稿引用 {ci}"
        am2 = ANCHOR_RE.match(cite["anchor"])
        if not am2:
            failures.append(f"{cl}：锚点格式不符（应为 <doc_id>#L<n>）：{cite['anchor']}")
            continue
        doc_id, anchor_n = am2.group("doc"), int(am2.group("n"))
        if doc_id not in corpus:
            failures.append(f"{cl}：锚点 doc_id 不在语料中：{doc_id}")
            continue
        lines = corpus[doc_id]["lines"]
        if not (0 <= anchor_n < len(lines)):
            failures.append(f"{cl}：行号越界：L{anchor_n}（文档共 {len(lines)} 行，锚点 0 基）")
            continue
        expected = lines[anchor_n].strip()
        got = (cite["quote"] or "").strip()
        if got != expected:
            failures.append(
                f"{cl}：引句与语料不一致（{doc_id}#L{anchor_n}）\n"
                f"  报告：{got!r}\n  语料：{expected!r}")
        # 材料引用行号与锚点行号一致性（CITE 的 L 组）
        if cite["line"].isdigit() and int(cite["line"]) != anchor_n:
            failures.append(f"{cl}：引用行号与锚点行号不一致：L{cite['line']} ≠ L{anchor_n}")
        # 材料引用 URL（解析时按 sec-item 内引句与紧随 ev-url 配对）
        url = cite.get("url")
        if not url:
            failures.append(f"{cl}：缺少 gov.cn 原文 URL（div.ev-url）")
        else:
            _check_url_host(url, cl, failures)
            expected_url = corpus[doc_id]["url"]
            if url != expected_url:
                failures.append(
                    f"{cl}：URL 与语料不一致：报告 {url!r} ≠ 语料 {expected_url!r}")

    # 5. 全报告 URL 只允许 gov.cn（含 <a href> 与纯文本 URL、材料草稿 ev-url）
    text_urls = {u.rstrip("。）；),，") for u in re.findall(r"https?://[^\s<>\"']+", html_text)}
    for u in list(parser.urls) + sorted(text_urls):
        _check_url_host(u, "报告内链接", failures)

    ok = not failures
    return {
        "ok": ok,
        "report": report_name,
        "counts": counts,
        "cards": len(cards),
        "citations": citation_total,
        "material_citations": len(cite_rows),
        "failures": failures,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="离线复核「惠策通核对报告」HTML 的判定与证据是否真实（不联网、不执行 JS）。")
    ap.add_argument("report", help="报告 HTML 文件路径（惠策通核对报告-*.html）")
    ap.add_argument("--json", action="store_true", help="输出结构化 JSON 结果")
    ap.add_argument("--corpus", default=None,
                    help="corpus.json 路径（默认：脚本同目录 corpus.json）")
    args = ap.parse_args(argv)

    report_path = Path(args.report)
    if not report_path.exists():
        print(f"[用法错误] 报告文件不存在：{report_path}", file=sys.stderr)
        return 2
    if report_path.is_dir():
        print(f"[用法错误] 报告路径是目录而非文件：{report_path}", file=sys.stderr)
        return 2

    corpus_path = Path(args.corpus) if args.corpus else Path(__file__).with_name("corpus.json")
    try:
        html_text = report_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        print(f"[用法错误] 报告文件无法读取：{report_path}（{e}）", file=sys.stderr)
        return 2
    try:
        corpus = load_corpus(corpus_path)
    except UsageError as e:
        print(f"[用法错误] {e}", file=sys.stderr)
        return 2

    try:
        result = verify_report(html_text, corpus, report_path.name)
    except Exception as e:  # 任何异常都必须给清楚中文原因，不静默通过
        msg = f"校验过程出错：{type(e).__name__}: {e}"
        if args.json:
            print(json.dumps({"ok": False, "report": report_path.name, "counts": None,
                              "cards": 0, "citations": 0, "material_citations": 0,
                              "failures": [msg]}, ensure_ascii=False, indent=2))
        else:
            print(f"[复核异常] {msg}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        c = result["counts"] or {"strong": "?", "check": "?", "na": "?"}
        print(f"报告：{result['report']}")
        print(f"判定数：强匹配 {c['strong']} / 需确认 {c['check']} / 不适用 {c['na']}"
              f"（卡片 {result['cards']} 张，证据引用 {result['citations']} 条，"
              f"材料草稿引用 {result['material_citations']} 条）")
        if result["ok"]:
            print("结果：全部通过 ✓（判定/证据/链接均与语料一致）")
        else:
            print(f"结果：失败 ✗（{len(result['failures'])} 项）")
            for f in result["failures"]:
                print(f"  - {f}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())