# -*- coding: utf-8 -*-
"""第二领域替换实测的可失败自检。

跑法：python selftest.py
退出码 0 且打印 SECOND_DOMAIN_OK，才算替换实测通过。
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

    check("画像A：租房补贴强匹配、安家费不适用、培训补贴强匹配",
          [v.level for v in va] == ["强匹配", "不适用", "强匹配"],
          str([v.level for v in va]))
    check("画像B：博士安家费强匹配、租房因年龄不适用",
          vb[1].level == "强匹配" and vb[0].level == "不适用",
          str([v.level for v in vb]))
    check("画像C：缺社保月数进入需确认并列出字段名",
          vc[0].level == "需确认" and "social_months" in vc[0].missing,
          str(vc[0].to_dict()))

    # 锚点逐字可回查：evidence.anchor = doc_id#L行号，text 与语料该行完全相同
    anchor_ok = True
    for v in va + vb + vc:
        for c in v.evidence:
            line_no = int(c.anchor.split("#L")[1])
            if corpus.lines(c.doc_id)[line_no] != c.text:
                anchor_ok = False
    check("所有判定锚点逐字回查原文", anchor_ok)

    # 金额口径：每条带金额的判定必须写 amount_label
    labeled = all(v.amount_label for vs in (va, vb, vc) for v in vs if v.amount is not None)
    check("金额字段必须配口径标注", labeled)

    # 抽不到门槛必须抛 LookupError，不允许静默降级
    bad = json.loads(json.dumps(corpus.raw))
    bad["T2024-01"]["lines"][2] = "一、补贴对象为本园区青年人才。"
    with tempfile.TemporaryDirectory(prefix="talent-reuse-") as td:
        bad_path = Path(td) / "corpus.json"
        bad_path.write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
        try:
            Matcher(Corpus(bad_path)).rent_subsidy(Profile.from_dict(raw_a))
            raised = False
        except LookupError:
            raised = True
        check("门槛抽不到抛 LookupError（不默认值兜底）", raised)

        # 改语料数字，输出必须跟随变化：年龄上限 35 -> 30，画像A(33)由强匹配变不适用
        changed = json.loads(json.dumps(corpus.raw))
        changed["T2024-01"]["lines"][2] = changed["T2024-01"]["lines"][2].replace("35", "30")
        ch_path = Path(td) / "changed.json"
        ch_path.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
        ch_v = Matcher(Corpus(ch_path)).rent_subsidy(Profile.from_dict(raw_a))
        check("改语料数字后输出跟随变化（35→30 使画像A不适用）",
              ch_v.level == "不适用", ch_v.level)

        # CLI 协议：stdout 纯 JSON，两次同画像逐字一致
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
                  payload.get("domain") == "talent_housing" and len(payload["verdicts"]) == 3)
        except Exception as exc:
            check("CLI stdout 是可解析 JSON 且三值判定齐全", False, repr(exc))

    print(f"通过 {PASS} 项，失败 {FAIL} 项")
    if FAIL:
        print("SECOND_DOMAIN_FAILED")
        return 1
    print("SECOND_DOMAIN_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
