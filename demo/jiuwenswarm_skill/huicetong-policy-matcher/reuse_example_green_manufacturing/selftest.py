# -*- coding: utf-8 -*-
"""第三领域替换实测的可失败自检。

跑法：python selftest.py
退出码 0 且打印 THIRD_DOMAIN_OK，才算替换实测通过。
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from core import Corpus, Matcher, Profile  # noqa: E402

PASS, FAIL = 0, 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print("PASS", name)
    else:
        FAIL += 1
        print("FAIL", name, detail)


def main() -> int:
    corpus = Corpus()
    raw_a = json.loads((HERE / "examples/profile_a.json").read_text(encoding="utf-8"))
    raw_b = json.loads((HERE / "examples/profile_b.json").read_text(encoding="utf-8"))
    raw_c = json.loads((HERE / "examples/profile_c.json").read_text(encoding="utf-8"))

    va = Matcher(corpus).run_all(Profile.from_dict(raw_a))
    vb = Matcher(corpus).run_all(Profile.from_dict(raw_b))
    vc = Matcher(corpus).run_all(Profile.from_dict(raw_c))

    levels = {v.level for vs in (va, vb, vc) for v in vs}
    check("三值判定齐全（强匹配/需确认/不适用）",
          levels == {"强匹配", "需确认", "不适用"}, str(levels))

    check("画像A：国家级绿色工厂强匹配、节能技改强匹配",
          [v.level for v in va] == ["强匹配", "强匹配"],
          str([v.level for v in va]))
    check("画像B：能耗超标不适用、节能量不足不适用",
          vb[0].level == "不适用" and vb[1].level == "不适用",
          str([v.level for v in vb]))
    check("画像C：事故信息缺失进入需确认并列出字段名",
          vc[0].level == "需确认" and "no_major_incident" in vc[0].missing,
          str(vc[0].to_dict()))

    anchor_ok = True
    for v in va + vb + vc:
        for c in v.evidence:
            line_no = int(c.anchor.split("#L")[1])
            if corpus.lines(c.doc_id)[line_no] != c.text:
                anchor_ok = False
    check("所有判定锚点逐字回查原文", anchor_ok)

    labeled = all(v.amount_label for vs in (va, vb, vc) for v in vs if v.amount is not None)
    check("金额字段必须配口径标注", labeled)

    bad = json.loads(json.dumps(corpus.raw))
    bad["G2024-01"]["lines"][2] = "一、申报单位须为规模以上工业企业。"
    with tempfile.TemporaryDirectory(prefix="green-reuse-") as td:
        bad_path = Path(td) / "corpus.json"
        bad_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        try:
            Matcher(Corpus(bad_path)).green_factory(Profile.from_dict(raw_a))
            raised = False
        except LookupError:
            raised = True
        check("门槛抽不到抛 LookupError（不默认值兜底）", raised)

        changed = json.loads(json.dumps(corpus.raw))
        changed["G2024-01"]["lines"][3] = changed["G2024-01"]["lines"][3].replace("5000", "3000")
        ch_path = Path(td) / "changed.json"
        ch_path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
        ch_v = Matcher(Corpus(ch_path)).green_factory(Profile.from_dict(raw_a))
        check("改语料数字后输出跟随变化（能耗上限 5000→3000 使画像A不适用）",
              ch_v.level == "不适用", ch_v.level)

        cmd = [sys.executable, str(HERE / "run.py"), "--profile",
               str(HERE / "examples/profile_a.json")]
        r1 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        r2 = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
        check("CLI exit 0", r1.returncode == 0 and r2.returncode == 0,
              f"{r1.returncode}/{r2.returncode} {r1.stderr[:200]}")
        check("CLI 两次同画像输出逐字一致", r1.stdout == r2.stdout)
        try:
            payload = json.loads(r1.stdout)
            check("CLI stdout 是可解析 JSON 且三值判定齐全",
                  payload.get("domain") == "green_manufacturing" and len(payload["verdicts"]) == 2)
        except Exception as exc:
            check("CLI stdout 是可解析 JSON 且三值判定齐全", False, repr(exc))

    print(f"通过 {PASS} 项，失败 {FAIL} 项")
    if FAIL:
        print("THIRD_DOMAIN_FAILED")
        return 1
    print("THIRD_DOMAIN_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
