# -*- coding: utf-8 -*-
"""园区批量版：一次给多家企业跑同一套判定内核，统计强匹配/需确认/不适用。

每一条明细保留原文锚点与判定理由；只输出清单，不代企业提交任何申报。
"""
from __future__ import annotations

from typing import Any

from core import CHECK, NA, STRONG, Corpus, Matcher, Profile


def batch_match(profiles: list[dict[str, Any]]) -> dict[str, Any]:
    matcher = Matcher(Corpus())
    results: list[dict[str, Any]] = []
    for raw in profiles:
        profile = Profile.from_dict(raw)
        verdicts = matcher.run_all(profile)
        strong = sum(1 for v in verdicts if v.level == STRONG)
        check = sum(1 for v in verdicts if v.level == CHECK)
        na = sum(1 for v in verdicts if v.level == NA)
        results.append({
            "name": profile.name,
            "strong": strong,
            "check": check,
            "na": na,
            "level": STRONG if strong else (CHECK if check else NA),
            "verdicts": [
                {
                    "policy_key": v.policy_key,
                    "title": v.policy_name,
                    "level": v.level,
                    "reason": v.reason,
                    "evidence": [c.anchor for c in v.evidence],
                }
                for v in verdicts
            ],
        })
    return {
        "summary": {
            "total": len(results),
            "strong": sum(r["strong"] for r in results),
            "check": sum(r["check"] for r in results),
            "na": sum(r["na"] for r in results),
        },
        "results": results,
    }
