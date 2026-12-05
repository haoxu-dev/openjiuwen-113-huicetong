# -*- coding: utf-8 -*-
"""盯窗 / 经验层自检：独立文件，不改动已 blob 锚定的 selftest.py。"""
import datetime as dt
import sys

from core import Corpus
from watchlist import ExperienceLayer, collect_windows, render_reminders

PASS, FAIL = [], []


def check(name, ok, detail=""):
    (PASS if ok else FAIL).append(name + ((" :: " + detail) if detail else ""))


c = Corpus()
today = dt.date(2027, 12, 24)
w = collect_windows(c, today)
check("盯窗返回 5 条政策窗口", len(w) == 5, str(len(w)))
check("每条都带原文锚点", all(x["anchor"].startswith("F20") for x in w))
check("截止日从原文抽取（不是发布日期）",
      all(x["deadline"] == "2027-12-31" for x in w
          if x["policy_key"] != "rd_super_deduction"))
check("截止前 7 天命中提醒",
      sum(1 for x in w if x["remind"]) == 4,
      str(sum(1 for x in w if x["remind"])))
check("原文没写截止日的如实标 None",
      next(x for x in w if x["policy_key"] == "rd_super_deduction")["deadline"] is None)
lines = render_reminders(w)
check("提醒句只提示核对、不代提交", all("不代提交" in ln or "不猜" in ln for ln in lines),
      str(len(lines)))
check("截止前 1 天也命中",
      any(x["remind"] for x in collect_windows(c, dt.date(2027, 12, 30))))

e = ExperienceLayer()
e.record({}, [{"policy_key": "p", "level": "需确认", "missing": ["employees"]}])
hints = e.hints_for({"employees": None})
check("经验层只回写真实判定", len(e) == 1)
check("经验层提示缺失字段", any("employees" in h for h in hints))
check("字段补齐后不再提示", e.hints_for({"employees": 80}) == [])
roundtrip = ExperienceLayer.from_json(e.to_json())
check("经验层可序列化往返", len(roundtrip) == 1)

print("盯窗/经验层自检：通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
for f in FAIL:
    print("  FAILED:", f)
sys.exit(1 if FAIL else 0)
