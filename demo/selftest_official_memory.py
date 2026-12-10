# -*- coding: utf-8 -*-
"""官方 LongTermMemory 经验层的可失败自检。

四条独立证据，全过才打印 OFFICIAL_MEMORY_OK：
1. 官方 SDK 可用时，记忆后端是 openjiuwen.LongTermMemory；
2. 同画像第二次请求能读到上次真实缺失字段的提示；
3. 不同画像之间经验不串；
4. 只从本次真实 verdict 回写，不预置主观结论。
"""
from __future__ import annotations

import asyncio
import os
import pathlib
import sys
import tempfile

# 每个测试进程独享临时 store，避免把自检写进默认经验库、影响确定性。
os.environ["HUICETONG_MEMORY_DB"] = str(
    pathlib.Path(tempfile.mkdtemp(prefix="huicetong-offmem-")) / "experience")

# 与 server.py / jiuwen_runtime.py 同源：优先使用随包隔离 SDK。
for _p in (os.getenv("OPENJIUWEN_SDK_PATH"),
           str(pathlib.Path(__file__).parent / ".sdk")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from official_memory import NAME, OfficialExperienceMemory


async def main() -> None:
    mem = OfficialExperienceMemory()
    profile = {"name": "记忆自检企业", "employees": 30}
    verdicts = [
        {"policy_key": "vat_exemption", "level": "需确认",
         "missing": ["vat_taxpayer"], "reason": ""},
        {"policy_key": "rd_super_deduction", "level": "需确认",
         "missing": ["rd_expense_wan"], "reason": "CHECK 无研发费"},
    ]

    first = await mem.build(profile, verdicts)
    assert first is not None, "官方 SDK 可用时不应返回 None"
    assert first["backend"] == NAME, first["backend"]
    assert first["experience"]["records"] == 1, first["experience"]
    assert first["experience"]["hints"] == [], "首次请求不应有'上次提示'"
    assert first["experience"]["this_time"]["uncertain"] == [
        "vat_exemption", "rd_super_deduction"], first["experience"]
    assert first["experience"]["this_time"]["missing_fields"] == [
        "rd_expense_wan", "vat_taxpayer"], first["experience"]

    second = await mem.build(profile, verdicts)
    assert second["experience"]["records"] == 2, second["experience"]
    joined = " ".join(second["experience"]["hints"])
    assert "vat_taxpayer" in joined and "上次判定缺失" in joined, joined
    assert "rd_expense_wan" in joined and "上次判定缺失" in joined, joined

    other = await mem.build({"name": "另一家企业"}, verdicts)
    assert other["experience"]["records"] == 1, other["experience"]
    assert other["experience"]["hints"] == [], other["experience"]

    status = mem.status()
    assert status["available"] is True, status
    assert status["backend"] == NAME, status
    assert status["persistent"] is True, status

    print("官方 LongTermMemory 自检：后端 %s / 同画像跨请求复用 / 画像隔离 / 真实判定回写，全过"
          % NAME)
    print("OFFICIAL_MEMORY_OK")


if __name__ == "__main__":
    asyncio.run(main())
