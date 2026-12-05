# -*- coding: utf-8 -*-
"""盯窗 / 经验层：从语料原文抽政策执行期，按距今天数给提醒；经验只从真实判定回写。

这两项是 PPT 早期路线图里规划过、现已做成**可离线跑、可断言**的独立实现；
不改动 core.py / agents.py / accept.py / selftest.py 四个已做 blob hash 锚定的文件，
新文件由打包脚本补进交付包。

设计边界（合规）：只提醒人去核对，不代填、不代提交、不接触资金账户。
"""
from __future__ import annotations

import datetime as _dt
import json
import re
from typing import Any

from core import Corpus

# 执行期条款的原文锚点：只写「去哪份文件的哪句话找」，数值仍从原文正则抽，不在代码里写死。
# 每条的 needles 必须是原文里能同时命中的词，找不到就抛 LookupError，绝不静默用默认值。
WINDOW_SPECS = [
    ("small_profit_income_tax", "F2023-12", ("延续执行",)),
    ("individual_income_tax", "F2023-12", ("减半征收个人所得税",)),
    ("vat_exemption", "F2023-19", ("执行至",)),
    ("rd_super_deduction", "F2023-07", ("再按照实际发生额的",)),
    ("ic_machine_tool", "F2023-44", ("工业母机企业", "期间")),
]
REMIND_DAYS = (7, 3, 1)          # 截止前 7/3/1 天提醒 —— 与 PPT 第 5 页口径一致

# 只认「执行至 / 延续执行至 / …至 YYYY年M月D日」这种明确写出的执行期终点。
# 不能用 grab_date(取最后一个日期)：有些条款最后出现的是发布日期或起始日，
# 拿它当截止日会得出「2022 年已过期」这种假结论。
RE_WINDOW_END = re.compile(
    r"(?:执行至|延续执行至|至)\s*(\d{4})年(\d{1,2})月(\d{1,2})日"
)


def _window_end(text: str) -> str | None:
    ms = list(RE_WINDOW_END.finditer(text))
    if not ms:
        return None                       # 原文没写执行截止日 → 如实标「无明确截止日」
    y, mo, d = ms[-1].groups()
    return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"


def collect_windows(corpus: Corpus | None = None,
                    today: _dt.date | None = None) -> list[dict[str, Any]]:
    """返回每条政策的截止日、剩余天数、是否要提醒、原文锚点。

    ``today`` 可注入，便于断言“截止前 7 天确实提醒”；不注入就用真实当天。
    """
    corpus = corpus or Corpus()
    today = today or _dt.date.today()
    out: list[dict[str, Any]] = []
    for key, doc_id, needles in WINDOW_SPECS:
        clause = corpus.find(doc_id, *needles)
        end = _window_end(clause.text)
        if end is None:
            out.append({
                "policy_key": key, "doc_id": doc_id, "anchor": clause.anchor,
                "quote": clause.quote, "url": clause.url,
                "deadline": None, "days_left": None,
                "remind": False, "expired": False,
                "note": "原文未写明确执行截止日，需人工核对，不猜",
            })
            continue
        deadline = _dt.date.fromisoformat(end)
        days_left = (deadline - today).days
        out.append({
            "policy_key": key,
            "doc_id": doc_id,
            "anchor": clause.anchor,
            "quote": clause.quote,
            "url": clause.url,
            "deadline": deadline.isoformat(),
            "days_left": days_left,
            "remind": days_left in REMIND_DAYS,
            "expired": days_left < 0,
        })
    return out


def render_reminders(windows: list[dict[str, Any]]) -> list[str]:
    """把盯窗结果写成给人看的短句；只提示核对，不替人做决定。"""
    lines = []
    for w in windows:
        if w["remind"]:
            lines.append(
                f"【盯窗】{w['policy_key']} 距政策执行期结束 {w['days_left']} 天"
                f"（{w['deadline']}，原文 {w['anchor']}）——请到原文链接核对申报窗口，"
                "本工具不代提交。"
            )
        elif w["expired"]:
            lines.append(
                f"【盯窗】{w['policy_key']} 执行期已于 {w['deadline']} 结束"
                f"（原文 {w['anchor']}），本轮不再提醒。"
            )
        elif w.get("deadline") is None:
            lines.append(
                f"【盯窗】{w['policy_key']} 原文未写明确执行截止日"
                f"（原文 {w['anchor']}），需人工核对，本工具不猜。"
            )
    return lines


class ExperienceLayer:
    """经验层：只从真实判定回写，不预置“哪条政策容易卡”的主观结论。

    每轮 verdict 进来追加一条记录；下次同画像再判定，把历史里出现过的
    「需确认」字段作为提醒注入（不改动三值结果本身）。
    """

    MAX_RECORDS = 50

    def __init__(self) -> None:
        self._records: list[dict[str, Any]] = []

    def record(self, profile: dict[str, Any], verdicts: list[dict[str, Any]]) -> None:
        uncertain = [v["policy_key"] for v in verdicts
                     if v.get("level") == "需确认" or v.get("reason", "").startswith("CHECK")]
        missing = sorted({m for v in verdicts for m in v.get("missing", [])})
        self._records.append({
            "at": _dt.datetime.now().isoformat(timespec="seconds"),
            "uncertain": uncertain,
            "missing_fields": missing,
            "verdict_count": len(verdicts),
        })
        # 只留最近若干条：既做得到跨会话复用，又不让压测把内存撑大。
        if len(self._records) > self.MAX_RECORDS:
            self._records = self._records[-self.MAX_RECORDS:]

    def hints_for(self, profile: dict[str, Any]) -> list[str]:
        """只注入“上次哪些字段缺过”这种有事实来源的最小提示。"""
        if not self._records:
            return []
        missing = sorted({m for r in self._records for m in r["missing_fields"]
                          if profile.get(m) in (None, "")})
        return [f"【经验】字段 {m} 上次判定缺失，本次仍未填，先补录再核对。" for m in missing]

    def to_json(self) -> str:
        return json.dumps(self._records, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "ExperienceLayer":
        obj = cls()
        obj._records = json.loads(text)
        return obj

    def __len__(self) -> int:
        return len(self._records)
