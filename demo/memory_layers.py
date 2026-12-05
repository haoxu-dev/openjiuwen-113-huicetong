# -*- coding: utf-8 -*-
"""三层记忆库（PPT 第 6 页路线图第 3 项）的可跑实现。

- 事实层：企业画像里**真实填过**的字段，缺的就标缺，不补默认值。
- 条款层：本次判定真正引用过的原文锚点（doc_id#L行号），可点回原文。
- 经验层：复用 watchlist.ExperienceLayer，只回写真实判定里出现过的缺失字段。

三层都只保留「当前任务相关的最小子集」：不做向量库、不接真实账号，
所以离线可跑、可断言、可随包复核。
"""
from __future__ import annotations

import json
from typing import Any

from watchlist import ExperienceLayer


class MemoryLayers:
    def __init__(self) -> None:
        self.experience = ExperienceLayer()

    @staticmethod
    def fact_layer(profile: dict[str, Any]) -> dict[str, Any]:
        filled = {k: v for k, v in profile.items() if v not in (None, "", [])}
        missing = sorted(k for k, v in profile.items() if v in (None, "", []))
        return {"filled": filled, "missing": missing,
                "note": "只存企业本轮真实填写的字段；缺字段如实标出，不猜、不落盘到第三方"}

    @staticmethod
    def clause_layer(verdicts: list[dict[str, Any]]) -> dict[str, Any]:
        anchors: dict[str, dict[str, Any]] = {}
        for v in verdicts:
            for ev in v.get("evidence", []):
                a = ev.get("anchor")
                if not a:
                    continue
                anchors[a] = {
                    "anchor": a,
                    "doc_id": ev.get("doc_id"),
                    "line_no": ev.get("line_no"),
                    "url": ev.get("url"),
                    "used_by": sorted(set(anchors.get(a, {}).get("used_by", [])
                                          + [v.get("policy_key", "")])),
                }
        return {"anchors": [anchors[k] for k in sorted(anchors)],
                "count": len(anchors),
                "note": "只保留本次判定实际引用的条款，按原文锚点去重"}

    def build(self, profile: dict[str, Any], verdicts: list[dict[str, Any]]) -> dict[str, Any]:
        # 先按历史取提示，再把本轮写回：否则第一次请求就把自己刚记录的缺失
        # 当成"上次缺失"注入，说的和做的不一致。
        hints = self.experience.hints_for(profile)
        self.experience.record(profile, verdicts)
        return {
            "fact": self.fact_layer(profile),
            "clause": self.clause_layer(verdicts),
            "experience": {"records": len(self.experience), "hints": hints},
        }

    def to_json(self) -> str:
        return json.dumps({
            "fact": "见 build() 返回，按每次任务重建，不做跨会话持久化",
            "experience": self.experience.to_json(),
        }, ensure_ascii=False, indent=2)
