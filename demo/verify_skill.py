# -*- coding: utf-8 -*-
"""在真实 JiuwenSwarm 框架里加载惠策通 Skill，并跑一遍入口脚本。

只读地用 SkillManager 解析，不改动任何全局状态。
运行：
  python verify_skill.py

运行前提：需在装有 JiuwenSwarm 0.2.3 的平台环境执行；缺少该框架时脚本以退出码 2
明确跳过（这是环境说明，不是断言失败）。Skill 包本身可用 core.py/run.py 独立离线复核。
"""
from __future__ import annotations

import asyncio
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
SKILL_DIR = HERE / "jiuwenswarm_skill" / "huicetong-policy-matcher"

PASS, FAIL = [], []


def check(name: str, cond: bool, detail: str = "") -> None:
    (PASS if cond else FAIL).append(name)
    print(("  ok  " if cond else "  FAIL") + f"  {name}" + (f"   [{detail}]" if detail else ""))


def main() -> int:
    try:
        from jiuwenswarm.server.runtime.skill.skill_manager import SkillManager
    except Exception as e:  # noqa: BLE001
        print(f"未安装 jiuwenswarm，跳过框架验证：{e!r}")
        return 2

    # 用临时 workspace，不碰用户真实 ~/.jiuwenswarm
    ws = pathlib.Path(tempfile.mkdtemp(prefix="jw_verify_"))
    skills = ws / "skills"
    skills.mkdir(parents=True)
    dst = skills / SKILL_DIR.name
    dst.mkdir()
    for f in SKILL_DIR.rglob("*"):
        if f.is_file():
            rel = f.relative_to(SKILL_DIR)
            tgt = dst / rel
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_bytes(f.read_bytes())

    print(f"临时 workspace: {ws}")
    sm = SkillManager(workspace_dir=str(ws))
    out = asyncio.run(sm.handle_skills_list({}))

    me = [s for s in out["skills"] if s.get("name") == "huicetong-policy-matcher"]
    check("SkillManager 扫描到 huicetong-policy-matcher", len(me) == 1,
          f"共 {len(out['skills'])} 个 skill")
    if me:
        s = me[0]
        check("source 判定为 local", s.get("source") == "local", str(s.get("source")))
        desc = str(s.get("description") or "")
        check("frontmatter description 被正确解析", "政策兑现" in desc, desc[:42])
        check("description 长度适合触发匹配", 40 <= len(desc) <= 1024, str(len(desc)))

    # 入口脚本在框架临时目录里也真能跑
    py = sys.executable
    r = subprocess.run(
        [py, str(dst / "run.py"), "--profile", str(dst / "examples" / "profile_a.json")],
        capture_output=True, text=True, encoding="utf-8", timeout=120,
    )
    check("run.py 退出码 0", r.returncode == 0, str(r.returncode))
    try:
        data = json.loads(r.stdout)
        ok_json = True
    except Exception:  # noqa: BLE001
        data, ok_json = {}, False
    check("stdout 是可解析的 JSON", ok_json)
    if ok_json:
        check("返回 5 条判定", len(data.get("verdicts", [])) == 5,
              str(len(data.get("verdicts", []))))
        check("强匹配项带金额", any(v.get("amount_wan") for v in data.get("verdicts", [])))
        n_gates = len(data.get("gates", {}))
        check("门槛 ≥ 10 个", n_gates >= 10, str(n_gates))
        check("trace 被记录", len(data.get("trace", [])) >= 25, str(len(data.get("trace", []))))

    print("\n" + "=" * 56)
    print(f"通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        for f in FAIL:
            print("  FAILED:", f)
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
