# -*- coding: utf-8 -*-
"""官方 LongTermMemory 跨进程持久化自检（可失败）。

用法（两个独立进程，共享同一个 HUICETONG_MEMORY_DB）：
    python selftest_memory_persist.py write
    python selftest_memory_persist.py read

write 阶段写入 1 条经验并断言 records==1；read 阶段在**新进程**里重开记忆，
断言 records>=2 且能读到上次缺失字段的提示。若 store 只在内存里，read 阶段
会拿到 records==1 而失败——这正是本测试要抓住的缺陷。
"""
from __future__ import annotations

import asyncio
import os
import pathlib
import sys

# 两个进程必须共享同一个文件型 store；写到临时目录，不污染 Demo 目录。
os.environ.setdefault("HUICETONG_MEMORY_DB", str(
    pathlib.Path(__file__).parent / ".memory_test_db" / "experience"))

for _p in (os.getenv("OPENJIUWEN_SDK_PATH"),
           str(pathlib.Path(__file__).parent / ".sdk")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

from official_memory import NAME, OfficialExperienceMemory

PROFILE = {"name": "持久化自检企业", "employees": 30}
VERDICTS = [
    {"policy_key": "vat_exemption", "level": "需确认",
     "missing": ["vat_taxpayer"], "reason": ""},
]


async def main() -> None:
    phase = sys.argv[1] if len(sys.argv) > 1 else "read"
    mem = OfficialExperienceMemory()
    res = await mem.build(PROFILE, VERDICTS)
    status = mem.status()
    assert res is not None, "官方 SDK 可用时不应返回 None"
    assert res["backend"] == NAME, res["backend"]
    assert status["persistent"] is True, (
        "官方记忆必须使用可持久化 store，实测 status=%s" % status)
    records = res["experience"]["records"]
    hints = res["experience"]["hints"]
    print("PHASE=%s RECORDS=%d HINTS=%s" % (phase, records, hints))
    if phase == "write":
        assert records == 1, "首次写入应为 1 条，实际 %d" % records
        print("WRITE_OK")
    else:
        assert records >= 2, (
            "跨进程重启后应读到上次经验（records>=2），实际 records=%d；"
            "说明 store 只在内存里，服务重启即丢" % records)
        assert any("vat_taxpayer" in h for h in hints), hints
        print("PERSIST_OK")


if __name__ == "__main__":
    asyncio.run(main())
