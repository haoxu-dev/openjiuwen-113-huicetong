# -*- coding: utf-8 -*-
"""惠策通 · 政策修订影响评估专家团（SwarmSkill）离线入口。

不依赖任何平台与第三方包，本地即可跑完整协作流程：

    python swarm.py --old examples/snapshot_2024.json --new examples/snapshot_2026.json
    python swarm.py --old 旧.json --new 新.json --format md      # 人读摘要
    python swarm.py --old 旧.json --new 新.json --no-review     # 跳过复核（降级）
    python swarm.py --check                                      # 自测

stdout 输出 JSON（--format json，默认）或 Markdown（--format md），
每环节的执行记录写 stderr，不污染 stdout。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from policy_core import render_markdown, run_swarm  # noqa: E402


def _load(path_or_none: str | None, label: str) -> dict:
    if not path_or_none:
        raise SystemExit(f"缺少快照：请用 --{label} 指定快照 JSON 文件")
    p = pathlib.Path(path_or_none)
    if not p.exists():
        raise SystemExit(f"快照文件不存在：{p}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise SystemExit(f"快照不是合法 JSON（{p}）：{e}")


def _run_check() -> int:
    """离线自测：跑一遍示例对，校验报告关键不变量。"""
    old_raw = json.loads((HERE / "examples" / "snapshot_2024.json")
                         .read_text(encoding="utf-8"))
    new_raw = json.loads((HERE / "examples" / "snapshot_2026.json")
                         .read_text(encoding="utf-8"))
    report = run_swarm(old_raw, new_raw)
    checks = [
        ("差异总数为4", report["summary"]["total"] == 4),
        ("修改2/新增1/删除1",
         report["summary"]["by_kind"] ==
         {"modified": 2, "added": 1, "removed": 1}),
        ("高影响>=2", report["summary"]["by_severity"]["high"] >= 2),
        ("每条带锚点", all(c["anchor"] for c in report["clauses"])),
        ("未变条款零输出",
         {c["clause_id"] for c in report["clauses"]} == {"1", "4", "5", "6"}),
        ("待办只收high",
         all(a["severity"] == "high" for a in report["actions"])),
        ("high条款全有待办",
         {a["clause_id"] for a in report["actions"]} ==
         {c["clause_id"] for c in report["clauses"
                                  ] if c["severity"] == "high"}),
        ("复核覆盖全部high",
         {r["clause_id"] for r in report["review"]["reviews"]} ==
         {c["clause_id"] for c in report["clauses"]
          if c["severity"] == "high"}),
        ("steps五环节齐全",
         set(report["steps"]) ==
         {"collector", "differ", "impact-analyst", "risk-reviewer"}),
        ("Markdown可渲染", render_markdown(report).startswith("# 政策修订")),
    ]
    failed = [name for name, ok in checks if not ok]
    for name, ok in checks:
        print(f"[{'OK' if ok else 'FAIL'}] {name}", file=sys.stderr)
    if failed:
        print(f"自测失败 {len(failed)} 项：{failed}", file=sys.stderr)
        return 1
    print("swarm.py --check 全部通过", file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="惠策通政策修订影响评估专家团（离线运行）")
    ap.add_argument("--old", help="旧版本快照 JSON 文件路径")
    ap.add_argument("--new", help="新版本快照 JSON 文件路径")
    ap.add_argument("--format", choices=["json", "md"], default="json",
                    help="输出格式：json（默认）或 md 人读摘要")
    ap.add_argument("--no-review", action="store_true",
                    help="跳过 risk-reviewer 复核环节（bind.md 降级模式）")
    ap.add_argument("--check", action="store_true", help="跑内置离线自测")
    ap.add_argument("--pretty", action="store_true", help="JSON 缩进输出")
    args = ap.parse_args()

    if args.check:
        return _run_check()

    old_raw = _load(args.old, "old")
    new_raw = _load(args.new, "new")

    report = run_swarm(old_raw, new_raw, do_review=not args.no_review)

    if args.format == "md":
        print(render_markdown(report))
    else:
        print(json.dumps(report, ensure_ascii=False,
                         indent=2 if args.pretty else None))

    # 各环节执行记录写 stderr，不污染 stdout
    steps = report["steps"]
    s = report["summary"]
    rv = steps.get("risk-reviewer", {})
    rv_note = ("降级跳过" if rv.get("skipped")
               else f"复核 {rv.get('reviewed_high', 0)} 条")
    print(
        f"[huicetong-policy-revision-swarm] "
        f"{report['meta']['old_version']} -> {report['meta']['new_version']}: "
        f"collector 对齐 {steps['collector']['aligned_count']} 条，"
        f"differ 差异 {s['total']} 条，"
        f"impact-analyst high={s['by_severity']['high']}，"
        f"risk-reviewer {rv_note}。",
        file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())