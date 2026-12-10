# -*- coding: utf-8 -*-
"""第三领域替换实测的 CLI：协议与原 Skill 一致。"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from core import Corpus, Matcher, Profile  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description="绿色制造奖励匹配（第三领域替换实测）")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--profile", help="画像 JSON 文件路径")
    src.add_argument("--inline", help="直接传画像 JSON 字符串")
    ap.add_argument("--corpus", help="替换语料路径（默认随包 corpus.json）")
    ap.add_argument("--pretty", action="store_true")
    args = ap.parse_args()

    if args.profile:
        raw = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    else:
        raw = json.loads(args.inline)
    corpus = Corpus(Path(args.corpus) if args.corpus else HERE / "corpus.json")
    verdicts = Matcher(corpus).run_all(Profile.from_dict(raw))
    payload = {"profile": raw, "verdicts": [v.to_dict() for v in verdicts],
               "domain": "green_manufacturing"}
    print(json.dumps(payload, ensure_ascii=False,
                     indent=2 if args.pretty else None))
    summary = "/".join(v.level for v in verdicts)
    print(f"领域=绿色制造 判定={summary}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
