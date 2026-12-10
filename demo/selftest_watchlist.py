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

# 产品化链路：本地政策源巡检 → 正文抽取 → SimHash 去重 → 增量入库。
from policy_pipeline import (extract_text, incremental_ingest, simhash64,
                             source_id, watch_sources)
from pathlib import Path
import tempfile

sample_dir = Path(tempfile.mkdtemp(prefix="huicetong-source-"))
(sample_dir / "note.txt").write_text("政策原文：小型微利企业年度应纳税所得额不超过300万元。", encoding="utf-8")
(sample_dir / "README.md").write_text("这是目录说明，不是政策正文。", encoding="utf-8")
sources = watch_sources(sample_dir)
check("本地政策源巡检只收 .txt 与 .pdf", len(sources) == 1 and sources[0].suffix == ".txt",
      str([x.name for x in sources]))
raw = sources[0].read_text(encoding="utf-8")
text, meta = extract_text(sources[0])
check("正文抽取拿到原文、记录抽取器类型", "300万元" in text and meta["extractor"] == "text",
      str(meta))
check("SimHash 对同一正文稳定", simhash64(text) == simhash64(text))
check("SimHash 对改动正文不同", simhash64(text) != simhash64(text + "补充一句。"))
db = sample_dir / "ingested.json"
first = incremental_ingest(sources, db)
check("首次巡检全部判定为新政策", first["new"] == 1 and first["duplicate"] == 0, str(first))
second = incremental_ingest(sources, db)
check("再次巡检以 SimHash 去重、不重复入库", second["new"] == 0 and second["duplicate"] == 1, str(second))
(sample_dir / "note.txt").write_text("政策原文：小型微利企业年度应纳税所得额不超过500万元。", encoding="utf-8")
third = incremental_ingest(watch_sources(sample_dir), db)
check("原文改动后作为新版本入库", third["new"] == 1, str(third))

# 园区批量画像：逐个走同一判定内核，输出可汇总的统计与明细。
from batch import batch_match
profiles = [
    {"name": "A", "industry": "制造业", "employees": 128,
     "assets_wan": 3000, "taxable_income_wan": 268, "annual_sales_wan": 2000,
     "vat_taxpayer": "小规模"},
    {"name": "B", "industry": "制造业", "employees": 420,
     "assets_wan": 8000, "taxable_income_wan": 680, "annual_sales_wan": 5000,
     "vat_taxpayer": "一般"},
]
brep = batch_match(profiles)
check("园区批量返回两条明细", len(brep["results"]) == 2, str(len(brep["results"])))
check("批量统计与明细一致",
      brep["summary"]["total"] == 2
      and brep["summary"]["strong"] == sum(r["strong"] for r in brep["results"])
      and brep["summary"]["check"] == sum(r["check"] for r in brep["results"])
      and brep["summary"]["na"] == sum(r["na"] for r in brep["results"]),
      str(brep["summary"]))
check("批量画像逐项带原文锚点",
      all(v["evidence"] for r in brep["results"] for v in r["verdicts"]))

# IM 通道 payload：只做模板，不接真实账号、不伪造调用记录。
from ecosystem_channels import (build_notification, render_feishu_card,
                                render_wecom_markdown, render_dingtalk_markdown,
                                vector_memory)
channels = build_notification("小型微利企业所得税优惠", "2027-12-31", "F2023-12#L7",
                              "https://www.gov.cn/zhengce/zhengceku/202308/content_6896379.htm")
check("三通道通知均带原文锚点与核验链接",
      all("F2023-12#L7" in channels[k] and "gov.cn" in channels[k]
          for k in ("wecom", "dingtalk", "feishu")), str(list(channels)))
check("企业微信 Markdown 模板含截止日", "2027-12-31" in render_wecom_markdown(channels))
import json as _json
check("飞书卡片模板是合法 JSON",
      _json.loads(render_feishu_card(channels))["msg_type"] == "interactive")
vm = vector_memory()
vm.add("F2023-12#L7", "小型微利企业所得税优惠，年度应纳税所得额不超过300万元",
       {"doc_id": "F2023-12"})
hits = vm.search("应纳税所得额 300 万元", top_k=1)
check("本地向量记忆适配器按主题检索到锚点",
      bool(hits) and hits[0]["anchor"] == "F2023-12#L7", str(hits))

print("盯窗/经验层自检：通过 %d 项，失败 %d 项" % (len(PASS), len(FAIL)))
for f in FAIL:
    print("  FAILED:", f)
sys.exit(1 if FAIL else 0)
