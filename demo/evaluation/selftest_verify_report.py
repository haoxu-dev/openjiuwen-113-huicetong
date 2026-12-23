# -*- coding: utf-8 -*-
"""verify_report.py 独立复核 CLI 自测（纯标准库，离线，不联网）

用 corpus.json 的真实行/URL 构造合规 5 卡 HTML 临时报告，调用
demo/verify_report.py CLI，断言各种篡改/异常场景的退出码与输出。

运行：python demo/evaluation/selftest_verify_report.py（cd 仓库根或任意目录均可）
退出码：全部 PASS → 0；任一 FAIL → 1。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent          # demo/evaluation
DEMO = HERE.parent                    # demo
REPO = DEMO.parent                   # 仓库根
CORPUS_PATH = DEMO / "corpus.json"
CLI = DEMO / "verify_report.py"

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if not cond and detail:
        name += f" [{detail}]"
    (PASS if cond else FAIL).append(name)


# ---------------------------------------------------------------- 语料与报告构造

corpus = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))

# 选 5 个 doc，每个取其 lines[3] 作为 0 基锚点 #L3（第 4 行原文；与产品锚点口径一致），URL 用真实 gov.cn 地址。
PICKS = ["F2023-06", "F2023-12", "F2023-06-ZG", "F2022-16", "F2023-07"]
POLICY_NAMES = ["小型微利企业所得税优惠", "增值税小规模纳税人减免",
                 "研发费用加计扣除", "六税两费减半征收", "专精特新中小企业认定"]
LEVELS = ["强匹配", "强匹配", "需确认", "需确认", "不适用"]

assert all(d in corpus for d in PICKS), "corpus.json 缺少预期 doc_id"
assert all(len(corpus[d]["lines"]) > 3 for d in PICKS), "corpus.json 行数不足"


def esc(s: str) -> str:
    """模拟前端 esc()：转义 & < > " '（与 buildReviewReport 一致）。"""
    return (str(s).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;").replace("'", "&#39;"))


def build_report(*, quote_override=None, line_override=None, anchor_override=None,
                 url_override=None, counts_override=None, drop_ev_card=None,
                 extra_url=None) -> str:
    """构造合规 5 卡报告；各 *_override 用于注入篡改。"""
    strong = sum(1 for lv in LEVELS if lv == "强匹配")
    check_n = sum(1 for lv in LEVELS if lv == "需确认")
    na = sum(1 for lv in LEVELS if lv == "不适用")
    if counts_override is not None:
        strong, check_n, na = counts_override

    parts = []
    parts.append('<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
                 '<title>惠策通 · 政策核对报告</title></head>\n<body><div class="page">')
    parts.append('<h1>惠策通 · 政策核对报告</h1>')
    parts.append('<div class="sec"><h2>摘要</h2><p class="count-line">本次按原文条件'
                 f'初步核对：{strong} 条强匹配、{check_n} 条需确认、{na} 条不适用</p></div>')
    parts.append('<div class="sec"><h2>逐条判定（共 5 条，按返回顺序）</h2>')
    for i, doc_id in enumerate(PICKS):
        doc = corpus[doc_id]
        line_no = 3  # 0 基锚点：lines[3] 即报告里的 #L3（产品约定见 demo/README.md）
        quote = doc["lines"][line_no]
        url = doc["url"]
        anchor = f"{doc_id}#L{line_no}"
        # 注入篡改
        if quote_override and i == quote_override.get("card", -1):
            quote = quote_override["quote"]
        if line_override and i == line_override.get("card", -1):
            line_no = line_override["line"]
            anchor = f"{doc_id}#L{line_no}"
        if anchor_override and i == anchor_override.get("card", -1):
            anchor = anchor_override["anchor"]
        if url_override and i == url_override.get("card", -1):
            url = url_override["url"]
        if drop_ev_card == i:
            ev_html = '<div class="row-line">本条接口未返回证据条目。</div>'
        else:
            ev_html = (
                f'<div class="ev"><div class="ev-meta">锚点：{esc(anchor)} · 行号：L{line_no}</div>'
                f'<div class="quote-box">{esc(quote)}</div>'
                f'<div class="ev-url">gov.cn 原文：{esc(url)}</div></div>')
        parts.append(
            f'<div class="vcard"><div class="vhead"><span class="vname">{esc(POLICY_NAMES[i])}</span>'
            f'<span class="lv lv-x">{esc(LEVELS[i])}</span></div>'
            f'<div class="row-line"><span class="row-k">判定理由：</span>原文条件初步核对。</div>'
            f'{ev_html}</div>')
    parts.append('</div>')
    parts.append('<div class="sec"><h2>材料草稿</h2><p class="def">本次无可进入材料草稿的强匹配事项</p></div>')
    if extra_url:
        parts.append(f'<div class="sec"><h2>外链</h2><p><a href="{esc(extra_url)}">外链</a></p></div>')
    parts.append('</div></body></html>')
    return "\n".join(parts)


def run_cli(report_html: str, extra_args=None, *, write=True) -> tuple[int, str, str]:
    """调用 CLI，返回 (exit_code, stdout, stderr)。"""
    args = [sys.executable, str(CLI)]
    tmp = None
    if write:
        fd, tmp = tempfile.mkstemp(suffix=".html", prefix="selftest-verify-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(report_html)
        args.append(tmp)
    if extra_args:
        args.extend(extra_args)
    try:
        r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                           cwd=str(REPO), timeout=60)
        return r.returncode, r.stdout, r.stderr
    finally:
        if tmp and os.path.exists(tmp):
            os.remove(tmp)


# ---------------------------------------------------------------- 1. 正常报告 → exit 0

good = build_report()
code, out, err = run_cli(good)
check("正常报告 → 退出码 0", code == 0, f"exit={code} err={err.strip()[:120]}")
check("正常报告：摘要含 5 条判定", "5" in out or "强匹配" in out, out.strip()[:120])
check("正常报告：输出含「全部通过」", "全部通过" in out, out.strip()[:120])
check("正常报告：引用条数 ≥5", "证据引用 5 条" in out or "引用 5 条" in out, out.strip()[:160])

# --json 合法可解析且 ok=true
code, out, err = run_cli(good, ["--json"])
check("--json → 退出码 0", code == 0, f"exit={code}")
try:
    j = json.loads(out)
    json_ok = isinstance(j, dict) and j.get("ok") is True and j.get("failures") == []
    json_shape = (isinstance(j, dict) and {"ok", "report", "counts", "citations", "failures"}
                  <= set(j.keys()))
except json.JSONDecodeError as e:
    json_ok = json_shape = False
check("--json 输出合法可解析且 ok=true", json_ok, out.strip()[:120])
check("--json 含 ok/report/counts/citations/failures 字段", json_shape)

# ---------------------------------------------------------------- 2. 篡改 quote → 非 0
tampered = build_report(quote_override={"card": 0, "quote": "一、对小型微利企业年应纳税所得额不超过999万元的部分。"})
code, out, err = run_cli(tampered)
check("篡改 quote → 退出码非 0", code != 0, f"exit={code}")
check("篡改 quote：失败原因含「引句与语料不一致」", "引句与语料不一致" in out + err, (out + err).strip()[:120])

# ---------------------------------------------------------------- 3. 篡改行号/锚点 → 非 0
tampered = build_report(line_override={"card": 1, "line": 99})
code, out, err = run_cli(tampered)
check("篡改行号（越界/不一致）→ 退出码非 0", code != 0, f"exit={code}")

tampered = build_report(anchor_override={"card": 2, "anchor": "F2999-99#L4"})
code, out, err = run_cli(tampered)
check("篡改锚点 doc_id 不存在 → 退出码非 0", code != 0, f"exit={code}")
check("篡改锚点：失败原因含「不在语料中」", "不在语料中" in out + err, (out + err).strip()[:120])

# ---------------------------------------------------------------- 4. URL 非 gov.cn / 错 URL → 非 0
tampered = build_report(url_override={"card": 3, "url": "https://evil.example.com/fake.htm"})
code, out, err = run_cli(tampered)
check("URL 改为非 gov.cn → 退出码非 0", code != 0, f"exit={code}")
check("URL 非 gov.cn：失败原因含「gov.cn」", "gov.cn" in out + err, (out + err).strip()[:120])

tampered = build_report(url_override={"card": 4, "url": "https://www.gov.cn.example.org/wrong.htm"})
code, out, err = run_cli(tampered)
check("URL 域名非 gov.cn 后缀 → 退出码非 0", code != 0, f"exit={code}")

# 错 URL（gov.cn 域但路径错）→ 与语料不一致 → 非 0
tampered = build_report(url_override={"card": 0, "url": "https://www.gov.cn/zhengce/wrong-path.htm"})
code, out, err = run_cli(tampered)
check("URL 与语料不一致 → 退出码非 0", code != 0, f"exit={code}")

# gov.cn 后缀绕过样例：必须全部拒绝（不接受 evilgov.cn / evil-gov.cn / userinfo 绕过）
for bad_url in [
    "https://evilgov.cn/x",
    "https://evil-gov.cn/x",
    "https://gov.cn.evil.com/x",
    "https://gov.cn@evil.com/x",
    "http://.gov.cn/",
]:
    tampered = build_report(url_override={"card": 0, "url": bad_url})
    code, out, err = run_cli(tampered)
    check(f"URL 域名绕过样例必须拒绝：{bad_url}", code != 0, f"exit={code}")

# ---------------------------------------------------------------- 5. 摘要计数与卡片不符 → 非 0
tampered = build_report(counts_override=(9, 9, 9))
code, out, err = run_cli(tampered)
check("摘要计数与卡片不符 → 退出码非 0", code != 0, f"exit={code}")
check("摘要计数不符：失败原因含「摘要计数与卡片不符」", "摘要计数与卡片不符" in out + err, (out + err).strip()[:120])

# ---------------------------------------------------------------- 6. 删掉某卡 ev 证据 → 非 0
tampered = build_report(drop_ev_card=2)
code, out, err = run_cli(tampered)
check("删掉某卡 ev 证据 → 退出码非 0", code != 0, f"exit={code}")
check("删证据：失败原因含「缺少原文证据」", "缺少原文证据" in out + err, (out + err).strip()[:120])

# ---------------------------------------------------------------- 7. 不存在的文件 → 退出码 2
code, out, err = run_cli("", write=False, extra_args=[str(DEMO / "evaluation" / "__no_such_file__.html")])
# 上面 write=False 会漏传报告路径，这里显式传不存在路径
args = [sys.executable, str(CLI), str(DEMO / "evaluation" / "__no_such_file__.html")]
r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", cwd=str(REPO), timeout=60)
check("不存在的报告文件 → 退出码 2", r.returncode == 2, f"exit={r.returncode} err={r.stderr.strip()[:120]}")
check("不存在的文件：stderr 含中文原因", ("不存在" in r.stderr) or ("用法错误" in r.stderr), r.stderr.strip()[:120])

# 目录当报告 → 退出码 2
r = subprocess.run([sys.executable, str(CLI), str(DEMO)], capture_output=True, text=True,
                   encoding="utf-8", cwd=str(REPO), timeout=60)
check("报告路径是目录 → 退出码 2", r.returncode == 2, f"exit={r.returncode}")

# ---------------------------------------------------------------- 8. 外链 → 非 0
tampered = build_report(extra_url="https://evil.example.com/x")
code, out, err = run_cli(tampered)
check("报告出现非 gov.cn 外链 → 退出码非 0", code != 0, f"exit={code}")
check("外链：失败原因含「gov.cn」", "gov.cn" in out + err, (out + err).strip()[:120])

# ---------------------------------------------------------------- 9. 材料草稿引用校验（存在时错锚点必须失败）
mat_report = build_report()
# 注入一个 sec-item 材料草稿区块，含错锚点引用行
mat_report = mat_report.replace(
    '<div class="sec"><h2>材料草稿</h2><p class="def">本次无可进入材料草稿的强匹配事项</p></div>',
    '<div class="sec"><h2>材料草稿</h2><div class="sec-item"><h3>材料条目</h3>'
    '<div class="row-line">引句：“一、对小型微利企业年应纳税所得额不超过100万元的部分，减按25%计入应纳税所得额，按20%的税率缴纳企业所得税。”'
    '（锚点：F2023-06#L3 · L3）</div>'
    '<div class="ev-url">gov.cn 原文：https://www.gov.cn/zhengce/zhengceku/2023-03/27/content_5748507.htm</div>'
    '</div></div>')
code, out, err = run_cli(mat_report)
check("材料草稿正确引用 → 退出码 0", code == 0, f"exit={code} out={out.strip()[:120]} err={err.strip()[:120]}")
check("材料草稿正确引用：material_citations=1", "材料草稿引用 1 条" in out, out.strip()[:160])

# 错锚点材料引用 → 非 0
mat_bad = mat_report.replace("F2023-06#L3", "F2023-06#L99").replace("· L3）", "· L99）")
code, out, err = run_cli(mat_bad)
check("材料草稿错锚点 → 退出码非 0", code != 0, f"exit={code}")

# 材料草稿 URL 与锚点所在语料不一致 → 非 0（必须按 doc 配对精确校验）
mat_bad_url = mat_report.replace(
    "https://www.gov.cn/zhengce/zhengceku/2023-03/27/content_5748507.htm",
    "https://www.gov.cn/zhengce/zhengceku/202308/content_6896379.htm")
code, out, err = run_cli(mat_bad_url)
check("材料草稿 URL 与锚点语料不一致 → 退出码非 0", code != 0, f"exit={code}")

# 材料草稿缺 ev-url → 非 0
mat_no_url = mat_report.replace(
    '<div class="ev-url">gov.cn 原文：https://www.gov.cn/zhengce/zhengceku/2023-03/27/content_5748507.htm</div>',
    "")
code, out, err = run_cli(mat_no_url)
check("材料草稿缺少 ev-url → 退出码非 0", code != 0, f"exit={code}")

# 压缩成单行 HTML 仍应正常解析通过（避免依赖换行/标签顺序）
one_line = build_report().replace("\n", "")
code, out, err = run_cli(one_line)
check("单行压缩 HTML 报告 → 退出码 0", code == 0, f"exit={code} err={err.strip()[:120]}")

# 结构损坏 + --json：必须非0且 stdout 仍为合法 JSON（ok=false、failures 非空）
broken = build_report().replace('class="vcard"', 'class="vcard-broken"')
code, out, err = run_cli(broken, ["--json"])
try:
    bj = json.loads(out)
    broken_ok = (code != 0 and isinstance(bj, dict) and bj.get("ok") is False
                 and isinstance(bj.get("failures"), list) and len(bj["failures"]) > 0)
except json.JSONDecodeError:
    broken_ok = False
check("结构损坏 + --json → 非0且 stdout 合法 JSON/ok=false/failures", broken_ok,
      f"exit={code} out={out[:100]!r} err={err[:100]!r}")

# 同一 sec-item 两条材料引用 + 两条 ev-url：逐条配对；交换 URL 必须失败
c1, c2 = corpus["F2023-12"], corpus["F2023-19"]
sec2 = (
    '<div class="sec-item"><h3>两条材料引用</h3>'
    f'<div class="row-line">引句：“{c1["lines"][5]}”（锚点：F2023-12#L5 · L5）</div>'
    f'<div class="ev-url">gov.cn 原文：{c1["url"]}</div>'
    f'<div class="row-line">引句：“{c2["lines"][3]}”（锚点：F2023-19#L3 · L3）</div>'
    f'<div class="ev-url">gov.cn 原文：{c2["url"]}</div></div>')
mat2 = build_report().replace(
    '<div class="sec"><h2>材料草稿</h2><p class="def">本次无可进入材料草稿的强匹配事项</p></div>',
    '<div class="sec"><h2>材料草稿</h2>' + sec2 + '</div>')
code, out, err = run_cli(mat2)
check("同卡两条材料引用+两条URL → 逐条配对通过", code == 0 and "材料草稿引用 2 条" in out,
      f"exit={code} out={out.strip()[:120]} err={err.strip()[:120]}")
mat2_swapped = mat2.replace(c1["url"], "__TMP_URL__").replace(c2["url"], c1["url"]).replace("__TMP_URL__", c2["url"])
code, out, err = run_cli(mat2_swapped)
check("同卡两条材料URL互换 → 退出码非 0", code != 0, f"exit={code}")

# ---------------------------------------------------------------- 汇总
print(f"PASS: {len(PASS)}  FAIL: {len(FAIL)}")
for n in PASS:
    print(f"  PASS  {n}")
for n in FAIL:
    print(f"  FAIL  {n}")
sys.exit(1 if FAIL else 0)