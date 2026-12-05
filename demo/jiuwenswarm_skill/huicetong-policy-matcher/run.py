# -*- coding: utf-8 -*-
"""惠策通 Skill 入口：画像进，三值判定出。

被 JiuwenSwarm 加载时，智能体会照 SKILL.md 里的说明调用本文件：

    python run.py --profile examples/profile_a.json
    python run.py --inline '{"employees":86, ...}'

输出一份 JSON 到 stdout，人看的摘要写到 stderr，两者都能被智能体读走。
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agents import Orchestrator  # noqa: E402
from core import Profile  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="惠策通 · 政策兑现匹配")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--profile", help="企业画像 JSON 文件路径")
    src.add_argument("--inline", help="直接给一段企业画像 JSON")
    ap.add_argument("--pretty", action="store_true", help="缩进输出")
    args = ap.parse_args()

    if args.profile:
        raw = json.loads(pathlib.Path(args.profile).read_text(encoding="utf-8"))
    else:
        raw = json.loads(args.inline)

    result = Orchestrator().run(Profile.from_dict(raw))
    print(json.dumps(result, ensure_ascii=False,
                     indent=2 if args.pretty else None))

    # 摘要写 stderr，不污染 stdout 的 JSON
    strong = [v for v in result["verdicts"] if v["level"] == "强匹配"]
    check = [v for v in result["verdicts"] if v["level"] == "需确认"]
    # 不同口径的金额不可相加：按 amount_label 分组，各报各的
    buckets: dict[str, float] = {}
    for v in strong:
        if v.get("amount_wan"):
            label = v.get("amount_label") or "口径未标注"
            buckets[label] = buckets.get(label, 0.0) + v["amount_wan"]
    lines = [f"{k}：{t:.2f} 万元" for k, t in buckets.items()]
    print(f"\n强匹配 {len(strong)} 条 / 需确认 {len(check)} 条 / "
          f"共 {len(result['verdicts'])} 条"
          + ("\n" + "\n".join(lines) if lines else ""),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
