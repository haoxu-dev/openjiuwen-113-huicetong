# -*- coding: utf-8 -*-
"""惠策通 · 评委开箱一键启动（本地运行，不需要 GPU / 外网 / 模型 API）。

用法：
    python start.py

它依次做两件事：
  1. 若官方 openJiuwen SDK 尚未就绪，先运行 setup_official_runtime.py
     （从随包 vendor/ 的 wheel 直接解包到项目内 .sdk/，不联网、不依赖 pip
     临时目录；幂等，已装则秒过）。
  2. 启动 server.py（端口可用环境变量 HUICE_PORT 覆盖，默认 8848）。

若随包 wheel 缺失或损坏，server.py 会自动回退离线内核，判定结果仍一致；
此时 /api/runtime 显示 offline.Orchestrator，是异常保底而非正常路径。
"""
from __future__ import annotations

import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).parent
PORT = os.getenv("HUICE_PORT", "8848")


def _say(msg: str) -> None:
    print(msg, flush=True)


def main() -> int:
    _say("=" * 62)
    _say("惠策通 · 一键启动（本地运行，不需要 GPU / 外网 / 模型 API）")
    _say("=" * 62)

    setup = ROOT / "setup_official_runtime.py"
    if setup.exists():
        _say("[1/2] 准备官方 openJiuwen 运行时（随包 wheel，本地安装）…")
        rc = subprocess.call([sys.executable, str(setup)])
        if rc != 0:
            _say(f"[警告] 官方运行时安装返回 {rc}；将使用离线内核。检查 vendor/ 是否完整。")
    else:
        _say("[提示] 未找到 setup_official_runtime.py，跳过安装步骤。")

    _say(f"[2/2] 启动服务，端口 {PORT} …")
    proc = subprocess.Popen([sys.executable, str(ROOT / "server.py")], cwd=str(ROOT))
    _say(f"      浏览器打开 http://127.0.0.1:{PORT}/")
    _say(f"      核验运行时：curl http://127.0.0.1:{PORT}/api/runtime")
    _say("      Ctrl+C 停止服务。")
    try:
        return proc.wait()
    except KeyboardInterrupt:
        _say("\n[停止] 已收到 Ctrl+C。")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
