# -*- coding: utf-8 -*-
"""评委开箱一键装官方 openJiuwen 运行时（不联网）。

用法：
    python setup_official_runtime.py

做的事：把 vendor/ 里随包的 openjiuwen-0.1.21 wheel 装到项目内 .sdk/，
之后 python server.py 会自动检测 .sdk/，默认以官方 Workflow 引擎运行，
/api/runtime 返回 {"active":"openjiuwen.Workflow","sdk_version":"0.1.21"}。

若 .sdk/ 已存在且版本正确，脚本直接跳过，不重复安装。
"""
from __future__ import annotations

import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
SDK = ROOT / ".sdk"
WHEEL = ROOT / "vendor" / "openjiuwen-0.1.21-py3-none-any.whl"
EXPECT = "0.1.21"


def installed_version() -> str:
    if not (SDK / "openjiuwen").is_dir():
        return ""
    sys.path.insert(0, str(SDK))
    try:
        import importlib.metadata as md
        return md.version("openjiuwen")
    except Exception:
        return ""


def main() -> int:
    v = installed_version()
    if v == EXPECT:
        print(f"[OK] 官方运行时已就绪：openjiuwen {v}（.sdk/），无需重复安装。")
        return 0
    if not WHEEL.exists():
        print("[FAIL] 找不到 vendor/openjiuwen-0.1.21-py3-none-any.whl，请把 vendor 目录一起交付。")
        return 1
    print(f"[install] 从随包 wheel 安装 openjiuwen {EXPECT} 到 .sdk/（不联网）…")
    cmd = [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(SDK), str(WHEEL)]
    rc = subprocess.call(cmd)
    if rc != 0:
        print(f"[FAIL] pip 安装失败，exit={rc}")
        return rc
    v = installed_version()
    if v != EXPECT:
        print(f"[FAIL] 安装后版本不符：期望 {EXPECT}，实际 {v or '未安装'}")
        return 1
    print(f"[OK] 官方运行时安装完成：openjiuwen {v}")
    print("      现在运行 python server.py，/api/runtime 应显示 openjiuwen.Workflow。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
