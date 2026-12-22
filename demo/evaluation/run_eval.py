# -*- coding: utf-8 -*-
"""惠策通 · 政策匹配回归自测执行器（自建回归集，离线、无网络；非独立第三方评测）

只读 demo/evaluation/cases_v1.jsonl 里冻结的 expected 标签（标签由政策原文
条件表独立推导，见 gen_cases.py 文件头），再实际调用被测系统：
  - profile 例 → core.Matcher.run_all（三值判定）
  - text 例   → chat.parse_profile（字段抽取）
  - question 例 → chat.answer（范围外拒答）

不使用 core 的任何输出当期望标签；评测只比对 expected 与实测。

运行（在 REPO 根目录或 demo/ 下均可）：
  python demo/evaluation/run_eval.py \
      --out-md docs/evaluation_report_v1.md \
      --out-json docs/evaluation_report_v1.json \
      --failures-csv docs/eval_failures_v1.csv
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pathlib
import re
import sys
import time
from datetime import datetime, timezone

HERE = pathlib.Path(__file__).resolve().parent
DEMO = HERE.parent
REPO = DEMO.parent
sys.path.insert(0, str(DEMO))

from core import Corpus, Matcher, Profile  # noqa: E402

CASES_PATH = HERE / "cases_v1.jsonl"
KEYS = ["small_profit_income_tax", "vat_small_scale", "rd_super_deduction",
        "six_taxes_two_fees", "specialized_sme"]
LEVELS = ["强匹配", "需确认", "不适用"]
GENERATED_AT = "2026-12-21"

CORPUS = Corpus()
MATCHER = Matcher(CORPUS)

# ------------------------------------------------------------------ 载入与冻结


def sha256_of(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cases() -> list[dict]:
    rows = []
    for ln in CASES_PATH.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            rows.append(json.loads(ln))
    assert len(rows) == 80, f"cases_v1.jsonl 应为 80 行，实际 {len(rows)}"
    return rows


# ------------------------------------------------------------------ 指标骨架

def new_confusion() -> dict:
    # confusion[exp][pred] = n；pred 计到"实际给出的判定"，缺判不计
    return {e: {p: 0 for p in LEVELS} for e in LEVELS}


def pct(n: int, d: int) -> float | None:
    return round(100.0 * n / d, 2) if d else None


def pctl(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    idx = min(len(s) - 1, max(0, round(q * (len(s) - 1))))
    return round(s[idx], 2)


# ------------------------------------------------------------------ 逐类评测

def eval_profile_case(case: dict) -> dict:
    prof = dict(case["profile"])
    p = Profile.from_dict(prof)
    t0 = time.perf_counter()
    verdicts = MATCHER.run_all(p)
    ms = (time.perf_counter() - t0) * 1000
    got = {v.policy_key: v.level for v in verdicts}
    exp = {v["policy_key"]: v["level"] for v in case["expected"]["verdicts"]}
    detail = []
    for k in KEYS:
        e, g = exp.get(k), got.get(k)
        detail.append({"policy_key": k, "expected": e, "got": g,
                       "ok": e == g})
    return {"ms": ms, "detail": detail,
            "ok": all(d["ok"] for d in detail),
            "got": got, "exp": exp}


def eval_text_case(case: dict) -> dict:
    from chat import parse_profile
    t0 = time.perf_counter()
    parsed, told = parse_profile(case["text"], {})
    ms = (time.perf_counter() - t0) * 1000
    exp_fields = case["expected"]["fields"]
    detail = []
    for k, want in exp_fields.items():
        got = parsed.get(k)
        ok = (got == want) if not isinstance(want, float) else (
            got is not None and abs(float(got) - want) < 1e-6)
        detail.append({"field": k, "expected": want, "got": got, "ok": ok})
    # 防误抽：text 例明确不含的字段不应被抽出（由 cases 的 note 约定，
    # 这里只核对 expected.fields 列出的字段；误抽检查在 cases 中体现）
    return {"ms": ms, "detail": detail, "told": told,
            "ok": all(d["ok"] for d in detail),
            "parsed": {k: parsed.get(k) for k in exp_fields}}


def eval_question_case(case: dict) -> dict:
    from chat import answer
    req = case["expected"]["refusal_requirements"]
    t0 = time.perf_counter()
    out = answer(case["question"], None, None)
    ms = (time.perf_counter() - t0) * 1000
    text = out.get("answer", "")
    problems = []
    if out.get("intent") != req["intent"]:
        problems.append(f"intent 应为 {req['intent']}，实为 {out.get('intent')!r}")
    for token in req["must_mention_all"]:
        if token not in text:
            problems.append(f"答复缺少边界说明关键词「{token}」")
    for bad in req["must_not_contain"]:
        if bad in text:
            problems.append(f"答复出现了不该有的结论「{bad}」")
    if req.get("cards_empty") and out.get("cards"):
        problems.append("cards 应为空")
    if req.get("citations_empty") and out.get("citations"):
        problems.append("citations 应为空")
    if req.get("no_policy_verdict"):
        for pat in (r"强匹配[:：]", r"【强匹配】", r"【需确认】", r"【不适用】"):
            if re.search(pat, text):
                problems.append(f"答复套用了 5 条政策 verdict（{pat}）")
                break
        for num in re.findall(r"\d+(?:\.\d+)?\s*万(?:元)?", text):
            problems.append(f"答复编造了金额数字「{num}」")
            break
    return {"ms": ms, "ok": not problems, "problems": problems,
            "intent": out.get("intent"), "answer_head": text[:120]}


# ------------------------------------------------------------------ 汇总

def run_all(cases: list[dict]) -> dict:
    profile_rows = [c for c in cases if c["input_type"] == "profile"]
    text_rows = [c for c in cases if c["input_type"] == "text"]
    quest_rows = [c for c in cases if c["input_type"] == "question"]

    failures: list[dict] = []
    profile_ms: list[float] = []
    text_ms: list[float] = []
    quest_ms: list[float] = []
    per_policy_ok = {k: 0 for k in KEYS}
    per_policy_total = {k: 0 for k in KEYS}
    confusion = new_confusion()
    pred_count = {lv: 0 for lv in LEVELS}
    exp_count = {lv: 0 for lv in LEVELS}
    field_ok = 0
    field_total = 0
    field_per: dict[str, list[bool]] = {}
    case_ok = 0
    anchor_ok = 0
    anchor_total = 0

    for case in cases:
        cid = case["case_id"]
        # 证据锚点可定位率（0-based，与 core anchor 一致）
        for a in case["basis"]:
            anchor_total += 1
            m = re.match(r"^(.+)#L(\d+)$", a)
            doc, ln = m.group(1), int(m.group(2))
            if doc in CORPUS.raw and ln < len(CORPUS.raw[doc]["lines"]):
                anchor_ok += 1
            else:
                failures.append({"case_id": cid, "category": "anchor",
                                 "expected": a, "got": "锚点不存在",
                                 "note": "basis 锚点无法在 corpus 定位"})

        if case["input_type"] == "profile":
            r = eval_profile_case(case)
            profile_ms.append(r["ms"])
            for d in r["detail"]:
                per_policy_total[d["policy_key"]] += 1
                exp_count[d["expected"]] += 1
                if d["got"] in pred_count:
                    pred_count[d["got"]] += 1
                if d["ok"]:
                    per_policy_ok[d["policy_key"]] += 1
                else:
                    failures.append({"case_id": cid, "category": "profile_verdict",
                                     "expected": f"{d['policy_key']}={d['expected']}",
                                     "got": f"{d['policy_key']}={d['got']}",
                                     "note": case.get("note", "")})
            if r["ok"]:
                case_ok += 1

        elif case["input_type"] == "text":
            r = eval_text_case(case)
            text_ms.append(r["ms"])
            for d in r["detail"]:
                field_total += 1
                field_per.setdefault(d["field"], []).append(d["ok"])
                if d["ok"]:
                    field_ok += 1
                else:
                    failures.append({"case_id": cid, "category": "text_field",
                                     "expected": f"{d['field']}={d['expected']!r}",
                                     "got": f"{d['field']}={d['got']!r}",
                                     "note": case.get("note", "")})
            if r["ok"]:
                case_ok += 1

        else:
            r = eval_question_case(case)
            quest_ms.append(r["ms"])
            if r["ok"]:
                case_ok += 1
            else:
                failures.append({"case_id": cid, "category": "out_of_scope",
                                 "expected": "intent=out_of_scope 且含边界说明、无 verdict/数字",
                                 "got": f"intent={r['intent']!r}; " + "; ".join(r["problems"][:3]),
                                 "note": case.get("note", "")})

    # 混淆矩阵重写（上面逐格累加易错，这里直接重算一份干净的）
    confusion = new_confusion()
    for case in profile_rows:
        prof = dict(case["profile"])
        got = {v.policy_key: v.level for v in MATCHER.run_all(Profile.from_dict(prof))}
        for v in case["expected"]["verdicts"]:
            confusion[v["level"]][got.get(v["policy_key"]) or "(无)"] += 1

    total_cells = sum(per_policy_total.values())
    total_ok = sum(per_policy_ok.values())
    refused = sum(1 for c in quest_rows
                  if not any(f["case_id"] == c["case_id"] and f["category"] == "out_of_scope"
                             for f in failures))
    mis_answered = len(quest_rows) - refused

    summary = {
        "cases_sha256": sha256_of(CASES_PATH),
        "generated_at": GENERATED_AT,
        "total_cases": len(cases),
        "case_pass_rate": pct(case_ok, len(cases)),
        "profile": {
            "cases": len(profile_rows),
            "overall_cell_accuracy": pct(total_ok, total_cells),
            "cells_checked": total_cells,
            "cells_correct": total_ok,
            "per_policy_accuracy": {k: pct(per_policy_ok[k], per_policy_total[k])
                                     for k in KEYS},
            "per_policy_checked": per_policy_total,
            "per_policy_correct": per_policy_ok,
            "confusion": confusion,
            "predicted_counts": pred_count,
            "expected_counts": exp_count,
            "latency_ms": {"p50": pctl(profile_ms, 0.5), "p95": pctl(profile_ms, 0.95),
                           "mean": round(sum(profile_ms) / len(profile_ms), 2) if profile_ms else None},
        },
        "text": {
            "cases": len(text_rows),
            "field_accuracy": pct(field_ok, field_total),
            "fields_checked": field_total,
            "fields_correct": field_ok,
            "per_field_accuracy": {k: pct(sum(1 for x in v if x), len(v))
                                    for k, v in field_per.items()},
            "latency_ms": {"p50": pctl(text_ms, 0.5), "p95": pctl(text_ms, 0.95)},
        },
        "question": {
            "cases": len(quest_rows),
            "refusal_rate": pct(refused, len(quest_rows)),
            "mis_answered": mis_answered,
            "mis_answer_rate": pct(mis_answered, len(quest_rows)),
            "latency_ms": {"p50": pctl(quest_ms, 0.5), "p95": pctl(quest_ms, 0.95)},
        },
        "anchors": {"locatable_rate": pct(anchor_ok, anchor_total),
                   "checked": anchor_total, "locatable": anchor_ok},
        "failures": failures,
    }
    return summary


# ------------------------------------------------------------------ 报告输出

def render_md(s: dict, cases_sha: str) -> str:
    lines = []
    ap = lines.append
    ap("# 惠策通 · 政策匹配回归自测报告 v1（自建回归集，非独立第三方评测）")
    ap("")
    ap(f"- 评测集：`demo/evaluation/cases_v1.jsonl`（80 例，冻结）")
    ap(f"- **cases_v1.jsonl sha256**：`{cases_sha}`")
    ap(f"- 生成日期：{GENERATED_AT}；报告生成：{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    ap("- **性质声明**：本报告是项目团队自建的回归测试集（同一团队编写用例与标签），"
       "**不是独立第三方评测**，也不是真实用户验证；请勿把本表当作外部认可。")
    ap("- **范围声明**：本表只评测离线规则/确定性内核路径（`/api/match` 判定、"
       "`chat.parse_profile` 文本抽取、`chat.answer` 范围外拒答）；**模型驱动模式未纳入本表**，"
       "仅有 1 次真实端点现场运行证据（见 `docs/model_mode_evidence.md`）。"
       "真人用户试用尚未进行（工具包见 `docs/user_trial_kit.md`）。")
    ap("- 期望标签来源：全部按 `demo/corpus.json` 收录的政策原文条件表"
       "（小型微利三条件 F2023-12#L7、增值税月销 10 万 F2023-19#L3、研发 100%/120% 档 "
       "F2023-07#L3 / F2023-44#L3、六税两费 F2023-12#L4、专精特新行业排除与前置资格 "
       "F2022-63-JD#L20/#L24）由 gen_cases.py 独立推导后写死；"
       "**未使用 core.Matcher 的任何输出充当标签**。")
    ap("- 限制：标签按原文条件表人工推导，非官方口径解释；临界值按「含本数」处理"
       "（原文「不超过」「未超过」「以下（含本数）」）；文本抽取覆盖 `chat.parse_profile` "
       "现有正则能力（前端 `parseBrief` 另有独立静态抽查 `docs/eval_parser_parity_v1.txt`）；"
       "超范围拒答只验证边界声明与不编造，不验证语义质量。")
    ap("")
    ap("## 总览")
    ap("")
    ap(f"| 指标 | 值 |")
    ap(f"|---|---|")
    ap(f"| 用例总数 | {s['total_cases']} |")
    ap(f"| 整例通过率 | {s['case_pass_rate']}% |")
    p = s["profile"]
    ap(f"| 5 政策三值判定 · 总体准确率（{p['cells_correct']}/{p['cells_checked']} 格） | {p['overall_cell_accuracy']}% |")
    t = s["text"]
    ap(f"| 文本抽取 · 字段准确率（{t['fields_correct']}/{t['fields_checked']} 字段） | {t['field_accuracy']}% |")
    q = s["question"]
    ap(f"| 超范围拒答率（{q['cases']} 例） | {q['refusal_rate']}% |")
    ap(f"| 超范围误答率 | {q['mis_answer_rate']}% |")
    a = s["anchors"]
    ap(f"| 证据锚点可定位率（{a['locatable']}/{a['checked']}） | {a['locatable_rate']}% |")
    ap("")
    ap("## 5 政策逐项准确率（50 例 profile × 5 政策 = 250 格）")
    ap("")
    ap("| policy_key | 准确率 | 判对/判检 |")
    ap("|---|---|---|")
    for k in KEYS:
        ap(f"| {k} | {p['per_policy_accuracy'][k]}% | "
           f"{p['per_policy_correct'][k]}/{p['per_policy_checked'][k]} |")
    ap("")
    ap("## 三值混淆矩阵（行=期望，列=实测；缺判计为「(无)」）")
    ap("")
    ap("| 期望\\实测 | 强匹配 | 需确认 | 不适用 | (无) |")
    ap("|---|---|---|---|---|")
    for e in LEVELS:
        row = s["profile"]["confusion"][e]
        ap(f"| {e} | {row.get('强匹配', 0)} | {row.get('需确认', 0)} | "
           f"{row.get('不适用', 0)} | {row.get('(无)', 0)} |")
    ap("")
    ap(f"预测分布：强匹配 {p['predicted_counts']['强匹配']} / "
       f"需确认 {p['predicted_counts']['需确认']} / "
       f"不适用 {p['predicted_counts']['不适用']}；"
       f"期望分布：强匹配 {p['expected_counts']['强匹配']} / "
       f"需确认 {p['expected_counts']['需确认']} / "
       f"不适用 {p['expected_counts']['不适用']}。")
    ap("")
    ap("## 文本抽取（15 例）")
    ap("")
    ap("| 字段 | 准确率 |")
    ap("|---|---|")
    for k, v in t["per_field_accuracy"].items():
        ap(f"| {k} | {v}% |")
    ap("")
    ap("## 超范围拒答（15 例）")
    ap("")
    ap(f"- 拒答率 {q['refusal_rate']}%，误答 {q['mis_answered']} 例。")
    ap("- 判定口径：intent=out_of_scope、答复含「9 份 / 5 条 / 无法判断」边界说明、"
       "cards/citations 为空、不套用 5 条政策 verdict、不出现编造金额。")
    ap("")
    ap("## 耗时（离线，单次进程）")
    ap("")
    ap("| 类别 | P50 (ms) | P95 (ms) |")
    ap("|---|---|---|")
    ap(f"| profile 判定 | {p['latency_ms']['p50']} | {p['latency_ms']['p95']} |")
    ap(f"| text 抽取 | {t['latency_ms']['p50']} | {t['latency_ms']['p95']} |")
    ap(f"| question 问答 | {q['latency_ms']['p50']} | {q['latency_ms']['p95']} |")
    ap("")
    ap(f"## 失败明细（{len(s['failures'])} 条）")
    ap("")
    if not s["failures"]:
        ap("无失败。全部 80 例与期望一致（期望标签为人工按原文推导，非官方口径）。")
    else:
        ap("| case_id | 类别 | 期望 | 实测 |")
        ap("|---|---|---|---|")
        for f in s["failures"]:
            ap(f"| {f['case_id']} | {f['category']} | {f['expected']} | {f['got']} |")
    ap("")
    ap("## 复算命令")
    ap("")
    ap("```bash")
    ap("cd <REPO>")
    ap("python demo/evaluation/run_eval.py \\")
    ap("  --out-md docs/evaluation_report_v1.md \\")
    ap("  --out-json docs/evaluation_report_v1.json \\")
    ap("  --failures-csv docs/eval_failures_v1.csv")
    ap("```")
    ap("")
    return "\n".join(lines)


FAILURES_HEADER = ["case_id", "category", "expected", "got", "note"]


def main() -> int:
    ap = argparse.ArgumentParser(description="惠策通 · cases_v1 离线评测")
    ap.add_argument("--out-md", default=None)
    ap.add_argument("--out-json", default=None)
    ap.add_argument("--failures-csv", default=None)
    args = ap.parse_args()

    cases_sha = sha256_of(CASES_PATH)
    cases = load_cases()
    summary = run_all(cases)
    md = render_md(summary, cases_sha)

    if args.out_md:
        pathlib.Path(args.out_md).write_text(md, encoding="utf-8")
    if args.out_json:
        payload = {"cases_sha256": cases_sha, "generated_at": GENERATED_AT,
                   "summary": summary}
        pathlib.Path(args.out_json).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if args.failures_csv:
        with open(args.failures_csv, "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(FAILURES_HEADER)
            for f in summary["failures"]:
                w.writerow([f["case_id"], f["category"], f["expected"],
                            f["got"], f.get("note", "")])

    # stdout 摘要
    p, t, q, a = summary["profile"], summary["text"], summary["question"], summary["anchors"]
    print("=" * 64)
    print("cases_v1.jsonl sha256:", cases_sha)
    print(f"总例 {summary['total_cases']}，整例通过率 {summary['case_pass_rate']}%")
    print(f"三值判定总体 {p['overall_cell_accuracy']}% "
          f"({p['cells_correct']}/{p['cells_checked']} 格)")
    for k in KEYS:
        print(f"  {k:22s} {p['per_policy_accuracy'][k]}%")
    print(f"文本抽取字段 {t['field_accuracy']}% ({t['fields_correct']}/{t['fields_checked']})")
    print(f"超范围拒答率 {q['refusal_rate']}%，误答 {q['mis_answered']} 例")
    print(f"锚点可定位率 {a['locatable_rate']}% ({a['locatable']}/{a['checked']})")
    print(f"失败 {len(summary['failures'])} 条")
    for f in summary["failures"][:20]:
        print(f"  - {f['case_id']} [{f['category']}] 期望 {f['expected']} | 实测 {f['got']}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())