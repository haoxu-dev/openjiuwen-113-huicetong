# -*- coding: utf-8 -*-
"""huicetong-policy-revision-swarm 离线自测：纯标准库断言。

运行：python tests/test_swarm.py
任何一条红即退出码非 0。
"""
from __future__ import annotations

import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

from policy_core import (Clause, Snapshot, assess, collect, diff,  # noqa: E402
                        extract_dates, extract_numbers, normalize_number,
                        render_markdown, review, run_swarm)

PASS = 0
FAIL = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"[FAIL] {name} {detail}", file=sys.stderr)


# ---------------------------------------------------------------- collector

ex_dir = HERE.parent / "examples"
old_raw = json.loads((ex_dir / "snapshot_2024.json").read_text(encoding="utf-8"))
new_raw = json.loads((ex_dir / "snapshot_2026.json").read_text(encoding="utf-8"))
old_snap = Snapshot.from_dict(old_raw)
new_snap = Snapshot.from_dict(new_raw)

coll = collect(old_snap, new_snap)
check("采集-对齐数>=5", coll["aligned_count"] >= 5, f"got {coll['aligned_count']}")
statuses = {a["clause_id"]: a["status"] for a in coll["aligned"]}
check("采集-条款1 modified", statuses.get("1") == "modified")
check("采集-条款5 removed", statuses.get("5") == "removed")
check("采集-条款6 added", statuses.get("6") == "added")
check("采集-条款2 unchanged", statuses.get("2") == "unchanged")
check("采集-带版本标题",
      coll["old_version"] == "2024" and coll["new_version"] == "2026")

# 缺失 clause_id 自动补全为 L 编号
no_id = Snapshot.from_dict({"version": "x", "docs": [
    {"doc_id": "D1", "clauses": [{"text": "a"}, {"text": "b"}]}]})
check("采集-缺编号补L1/L2",
      [c.clause_id for c in no_id.docs] == ["L1", "L2"]
      and all(c.auto_generated for c in no_id.docs))

# 非法输入抛 ValueError（coordinator 门控依据）
try:
    Snapshot.from_dict({"docs": []})
    check("门控-缺version报错", False)
except ValueError:
    check("门控-缺version报错", True)

# ---------------------------------------------------------------- differ

diffs = diff(old_snap, new_snap, coll)
by_id = {d["clause_id"]: d for d in diffs["diffs"]}
check("差异-总数4", diffs["diff_count"] == 4, f"got {diffs['diff_count']}")
check("差异-未变条款2不输出", "2" not in by_id and "3" not in by_id)
check("差异-条款1修改", by_id.get("1", {}).get("kind") == "modified")
check("差异-条款5删除", by_id.get("5", {}).get("kind") == "removed")
check("差异-条款6新增", by_id.get("6", {}).get("kind") == "added")
check("差异-每条带锚点url",
      all(d["anchor"] and d["url"] for d in diffs["diffs"]))

d1 = by_id.get("1")
if d1:
    chg = {(c["type"], c["change"]) for c in d1["changes"]}
    check("差异-条款1有300万删除", ("number", "removed") in chg)
    check("差异-条款1有500万新增",
          any(c["type"] == "number" and "500" in c["value"]
              for c in d1["changes"]))
    check("差异-changes顺序稳定",
          [c["anchor"] for c in d1["changes"]] ==
          sorted(c["anchor"] for c in d1["changes"]))

d4 = by_id.get("4")
if d4:
    check("差异-条款4纯日期变化",
          all(c["type"] == "date" for c in d4["changes"]) and d4["changes"],
          f"got {d4['changes']}")

# 数值抽取回归（与单 Skill 内核同契约）
check("抽取-日期内数字不重复计数",
      extract_numbers("本公告执行期限至2027年12月31日。") == [])
check("抽取-日期iso", extract_dates("至2028年12月31日")[0]["iso"] == "2028-12-31")
check("归一-亿到万", normalize_number(1.5, "亿") == (15000.0, "万"))

# ---------------------------------------------------------------- impact-analyst

rep = assess(diffs)
s = rep["summary"]
check("影响-总数4", s["total"] == 4)
check("影响-high>=2", s["by_severity"]["high"] >= 2, f"got {s}")
check("影响-标签覆盖门槛", "门槛" in s["by_tag"], f"got {s['by_tag']}")

c1 = next(c for c in rep["clauses"] if c["clause_id"] == "1")
check("影响-条款1 high", c1["severity"] == "high")
check("影响-条款1标签含门槛资格",
      "门槛" in c1["tags"] and "资格" in c1["tags"], f"got {c1['tags']}")
c6 = next(c for c in rep["clauses"] if c["clause_id"] == "6")
check("影响-新增条款 medium", c6["severity"] == "medium")

actions = rep["actions"]
check("待办-只收high", all(a["severity"] == "high" for a in actions))
check("待办-条款1在列", any(a["clause_id"] == "1" for a in actions))
check("待办-条款4在列", any(a["clause_id"] == "4" for a in actions))
check("待办-低中影响不产生",
      {a["clause_id"] for a in actions} <=
      {c["clause_id"] for c in rep["clauses"] if c["severity"] == "high"})

# ---------------------------------------------------------------- risk-reviewer

rv = review(rep)
high_ids = {c["clause_id"] for c in rep["clauses"] if c["severity"] == "high"}
check("复核-覆盖全部high",
      {r["clause_id"] for r in rv["reviews"]} == high_ids,
      f"got {rv['reviews']}")
check("复核-每条带verdict与理由",
      all(r["verdict"] in ("confirmed", "questioned") and r["reason"]
          for r in rv["reviews"]))
check("复核-无缺失待办", rv["missing_actions"] == [],
      f"got {rv['missing_actions']}")

# 人为制造 high 无待办的缺口：复核者必须报 missing
fake = {"summary": {}, "clauses": [
    {"clause_id": "9", "severity": "high", "tags": ["门槛"],
     "changes": [{"type": "number", "change": "added", "value": "1万"}],
     "anchor": "D#9", "kind": "modified"}],
    "actions": []}
rv2 = review(fake)
check("复核-缺失待办被报出",
      [m["clause_id"] for m in rv2["missing_actions"]] == ["9"],
      f"got {rv2['missing_actions']}")

# ---------------------------------------------------------------- run_swarm 全链路

report = run_swarm(old_raw, new_raw)
check("全链路-skill标识", report["skill"] == "huicetong-policy-revision-swarm")
check("全链路-steps四角色",
      set(report["steps"]) ==
      {"collector", "differ", "impact-analyst", "risk-reviewer"})
check("全链路-每个step带role字段",
      all(v.get("role") == k for k, v in report["steps"].items()))
check("全链路-meta带版本",
      report["meta"]["old_version"] == "2024"
      and report["meta"]["new_version"] == "2026")

# 降级模式：跳过复核
report_nr = run_swarm(old_raw, new_raw, do_review=False)
check("降级-复核标记skipped",
      report_nr["review"].get("skipped") is True)

# 相同快照零差异
report_same = run_swarm(old_raw, old_raw)
check("边界-相同快照零差异", report_same["summary"]["total"] == 0)
check("边界-零差异无待办", report_same["actions"] == [])

# 空快照不崩
report_empty = run_swarm({"version": "a", "docs": []},
                         {"version": "b", "docs": []})
check("边界-双空快照零差异", report_empty["summary"]["total"] == 0)

# ---------------------------------------------------------------- Markdown 渲染

md = render_markdown(report)
check("MD-标题", md.startswith("# 政策修订影响评估报告"))
check("MD-含差异统计", "## 差异统计" in md)
check("MD-含高影响条款锚点", "MOF-2024-12#1" in md)
check("MD-含待办动作", "## 待办动作" in md)
check("MD-含复核意见", "## 复核意见" in md)
check("MD-无残留占位符", "<" not in md.replace("<=", ""))

# ---------------------------------------------------------------- 汇总

print(f"PASS={PASS} FAIL={FAIL}")
sys.exit(1 if FAIL else 0)