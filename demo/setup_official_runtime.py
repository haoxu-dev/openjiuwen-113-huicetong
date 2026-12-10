# -*- coding: utf-8 -*-
"""评委开箱一键装官方 openJiuwen 运行时（不联网）。

用法：
    python setup_official_runtime.py

做的事：把 vendor/ 里随包的 openjiuwen-0.1.21 wheel 装到项目内 .sdk/，
之后 python server.py 会自动检测 .sdk/，默认以官方 Workflow 引擎运行，
/api/runtime 返回 {"active":"openjiuwen.Workflow","sdk_version":"0.1.21"}。

安装顺序：先直接用 zipfile 把 wheel 解到 .sdk/；这不创建系统临时目录，
不需要联网，也不需要 pip，避免评测机临时目录无写权限时降级到离线内核。
若解包失败，再尝试 pip 作为兜底，但只要 wheel 完整就能成功。

若 .sdk/ 已存在且版本正确，脚本直接跳过，不重复安装。
"""
from __future__ import annotations

import pathlib
import subprocess
import sys
import zipfile

ROOT = pathlib.Path(__file__).parent
SDK = ROOT / ".sdk"
WHEEL = ROOT / "vendor" / "openjiuwen-0.1.21-py3-none-any.whl"
EXPECT = "0.1.21"


def dist_version() -> str:
    """只读 dist-info 目录名，不依赖 importlib.metadata 的临时缓存。"""
    prefix = "openjiuwen-"
    for d in SDK.glob(f"{prefix}*.dist-info"):
        v = d.name[len(prefix):-len(".dist-info")]
        if (d / "METADATA").is_file():
            return v
    return ""


def installed_version() -> str:
    if not (SDK / "openjiuwen").is_dir():
        return ""
    v = dist_version()
    if v:
        return v
    sys.path.insert(0, str(SDK))
    try:
        import importlib.metadata as md
        return md.version("openjiuwen")
    except Exception:
        return ""


def unpack_wheel() -> str:
    """不调用 pip、不写系统临时目录，直接把 wheel 解进项目内 .sdk/。"""
    SDK.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(WHEEL) as zf:
        bad = zf.testzip()
        if bad:
            raise ValueError(f"wheel 内文件损坏：{bad}")
        names = zf.namelist()
        if not any(n.startswith("openjiuwen/") for n in names):
            raise ValueError("wheel 内没有 openjiuwen/ 包")
        if not any(n.startswith("openjiuwen-") and ".dist-info/METADATA" in n for n in names):
            raise ValueError("wheel 内没有 openjiuwen dist-info")
        zf.extractall(SDK)
    return dist_version()


def install() -> str:
    """优先无 pip 解包；pip 只作为最后兜底，失败也不影响主路径。"""
    try:
        return unpack_wheel()
    except Exception as exc:
        print(f"[fallback] wheel 直接解包未成功：{exc}；尝试 pip --target 作为兜底…")
    cmd = [sys.executable, "-m", "pip", "install", "--no-deps", "--target", str(SDK), str(WHEEL)]
    rc = subprocess.call(cmd)
    if rc != 0:
        raise RuntimeError(f"pip 安装失败，exit={rc}")
    return dist_version()


def main() -> int:
    v = installed_version()
    if v == EXPECT:
        print(f"[OK] 官方运行时已就绪：openjiuwen {v}（.sdk/），无需重复安装。")
        return 0
    if not WHEEL.exists():
        print("[FAIL] 找不到 vendor/openjiuwen-0.1.21-py3-none-any.whl，请把 vendor 目录一起交付。")
        return 1
    print(f"[install] 从随包 wheel 安装 openjiuwen {EXPECT} 到 .sdk/（不联网、不依赖 pip 临时目录）…")
    try:
        v = install()
    except Exception as exc:
        print(f"[FAIL] 官方运行时安装失败：{exc}")
        return 1
    if v != EXPECT:
        print(f"[FAIL] 安装后版本不符：期望 {EXPECT}，实际 {v or '未安装'}")
        return 1
    print(f"[OK] 官方运行时安装完成：openjiuwen {v}")
    print("      现在运行 python server.py，/api/runtime 应显示 openjiuwen.Workflow。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
