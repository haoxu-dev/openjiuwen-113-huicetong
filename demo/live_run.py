# -*- coding: utf-8 -*-
"""在真实 JiuwenSwarm 里跑一次「平台自己决定要不要调用本 Skill」。

和 verify_skill.py 的区别：
  verify_skill.py 只证明「SkillManager 能扫到 + 入口脚本能跑」；
  本脚本证明的是「平台智能体读 description 之后，自己选择调用这个 Skill」。

它做的事（全部在临时目录，不碰你的 ~/.jiuwenswarm）：
  1. 建一个隔离 workspace，skills/ 下只放本 Skill
  2. 写一份 config/.env，把模型指到你给的 OpenAI 兼容端点
  3. 起 agentserver / gateway（用独占端口，不和你已开的实例打架）
  4. 用 `jiuwenswarm chat` 提一个自然语言问题（不点名 Skill）
  5. 从会话 history.jsonl 里把 tool_call 序列抽出来，判断有没有 skill_tool
  6. 收工：停掉自己起的服务，打印证据文件路径

运行（必须有装了 jiuwenswarm 0.2.3 的 venv）：
  python live_run.py --api-base http://<你的模型端点>/v1 --model <模型名>

参数 --api-base / --model 不给时读环境变量 API_BASE / MODEL_NAME。
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

HERE = pathlib.Path(__file__).resolve().parent
SKILL_DIR = HERE / "jiuwenswarm_skill" / "huicetong-policy-matcher"

DEFAULT_PROMPT = (
    "苏州恒锐智能装备有限公司，制造业，从业人数 128 人，资产总额 4680 万元，"
    "年应纳税所得额 268 万元，年销售额 4100 万元，一般纳税人，研发费用 186 万元。"
    "请判断这家企业能享受哪些税收优惠，逐条给出理由和原文依据。"
)


def free_port(start: int) -> int:
    for p in range(start, start + 60):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise RuntimeError("找不到空闲端口")


def gateway_ws_port(log_path: pathlib.Path) -> int | None:
    """平台会在日志里写明 TUI 网关真实监听的端口，直接读它比猜端口可靠。"""
    import re
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return None
    hits = re.findall(r"Gateway server started: ws://127\.0\.0\.1:(\d+)", text)
    return int(hits[-1]) if hits else None


def all_ports_from_log(log_path: pathlib.Path) -> set[int]:
    """日志里会写明它实际绑了哪些端口（配置可能覆盖我们给的环境变量），全捞出来。"""
    import re
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return set()
    found = re.findall(r"127\.0\.0\.1:(\d{4,5})", text)
    return {int(p) for p in found if 1024 <= int(p) <= 65535}


def wait_gateway(log_path: pathlib.Path, timeout: float = 240.0) -> int | None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        port = gateway_ws_port(log_path)
        if port:
            with socket.socket() as s:
                if s.connect_ex(("127.0.0.1", port)) == 0:
                    return port
        time.sleep(2)
    return None


def find_jiuwenswarm_bin() -> pathlib.Path:
    """优先用当前 python 所在 venv 的 Scripts/jiuwenswarm.exe。"""
    cand = pathlib.Path(sys.executable).with_name("jiuwenswarm.exe")
    if cand.exists():
        return cand
    cand = pathlib.Path(sys.executable).with_name("jiuwenswarm")
    if cand.exists():
        return cand
    raise RuntimeError("找不到 jiuwenswarm 可执行文件，请用装了 jiuwenswarm 的 venv 跑本脚本")


def wait_port(port: int, timeout: float = 180.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(2)
    return False


def pids_on_ports(ports: set[int]) -> set[int]:
    """netstat 里找这些端口上的监听进程 —— 只碰本脚本自己挑的端口，不误伤别的服务。"""
    out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                         text=True, errors="replace").stdout
    pids: set[int] = set()
    for line in out.splitlines():
        parts = line.split()
        if len(parts) < 5 or parts[3] != "LISTENING":
            continue
        try:
            port = int(parts[1].rsplit(":", 1)[1])
            pid = int(parts[4])
        except (IndexError, ValueError):
            continue
        if port in ports and pid > 0:
            pids.add(pid)
    return pids


def kill_pids(pids: set[int]) -> None:
    """按 PID 精确结束自己起的进程（不用 taskkill /IM，不按名字杀）。"""
    import ctypes
    PROCESS_TERMINATE = 0x0001
    for pid in pids:
        h = ctypes.windll.kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
        if h:
            ctypes.windll.kernel32.TerminateProcess(h, 1)
            ctypes.windll.kernel32.CloseHandle(h)


def stop_services(ports: set[int]) -> None:
    for _ in range(3):
        pids = pids_on_ports(ports)
        if not pids:
            return
        kill_pids(pids)
        time.sleep(2)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api-base", default=os.getenv("API_BASE", ""))
    ap.add_argument("--api-key", default=os.getenv("API_KEY", "dummy"))
    ap.add_argument("--model", default=os.getenv("MODEL_NAME", ""))
    ap.add_argument("--prompt", default=DEFAULT_PROMPT)
    ap.add_argument("--timeout", type=int, default=420)
    ap.add_argument("--keep", action="store_true", help="跑完不删临时目录")
    args = ap.parse_args()

    if not args.api_base or not args.model:
        print("必须给 --api-base 和 --model（或设 API_BASE / MODEL_NAME 环境变量）")
        return 2
    if not SKILL_DIR.is_dir():
        print(f"找不到 Skill 目录：{SKILL_DIR}")
        return 2

    jw = find_jiuwenswarm_bin()
    # 每次都用全新目录：上一次的 workspace 可能还有句柄没释放，删不掉也别踩进去
    ws = pathlib.Path(tempfile.mkdtemp(prefix="jw_live_proof_" if args.keep else "jw_live_"))

    skills = ws / "agent" / "workspace" / "skills"
    skills.mkdir(parents=True)
    dst = skills / SKILL_DIR.name
    shutil.copytree(SKILL_DIR, dst)

    # 平台配置模板：起服务时会自动从安装包里生成 config/，先生成一次再改 .env
    env_ports = {
        "AGENT_SERVER_PORT": free_port(18192),
        "WEB_PORT": free_port(19100),
        "GATEWAY_PORT": free_port(19101),
    }
    print(f"临时 workspace: {ws}")
    print(f"端口: {env_ports}")

    env = dict(os.environ)
    env["JIUWENSWARM_DATA_DIR"] = str(ws)
    env.update({k: str(v) for k, v in env_ports.items()})

    start_bin = pathlib.Path(sys.executable).with_name("jiuwenswarm-start.exe")
    if not start_bin.exists():
        start_bin = pathlib.Path(sys.executable).with_name("jiuwenswarm-start")
    svc_log = ws / "svc.log"

    def start_services() -> subprocess.Popen:
        fh = open(svc_log, "ab")
        return subprocess.Popen([str(start_bin), "app"], env=env,
                                stdout=fh, stderr=subprocess.STDOUT)

    # 第一次启动只为让平台把 config/ 模板铺出来，铺完把模型指到本地端点再重启
    proc = start_services()
    print("等网关起来 …")
    gw_port = wait_gateway(svc_log)
    if not gw_port:
        print("网关没起来，日志尾部：")
        print(svc_log.read_text(encoding="utf-8", errors="replace")[-2000:])
        proc.terminate()
        return 1

    cfg_env = ws / "config" / ".env"
    if cfg_env.exists():
        t = cfg_env.read_text(encoding="utf-8-sig")
        patched = t.replace('API_BASE="https://example.com/compatible-mode/v1"',
                            f'API_BASE="{args.api_base}"') \
                   .replace('MODEL_NAME="your-model-name"', f'MODEL_NAME="{args.model}"')
        # 模板里的 API_KEY 默认值是占位字符串，这里整体替换成实参
        patched = re.sub(r'API_KEY="[^"]*"', f'API_KEY="{args.api_key}"', patched, count=1)
        if patched != t:
            cfg_env.write_text(patched, encoding="utf-8")
            print(f"已写模型配置，重启服务：{cfg_env}")
            proc.terminate()
            try:
                proc.wait(timeout=20)
            except Exception:  # noqa: BLE001
                proc.kill()
            time.sleep(3)
            proc = start_services()
            gw_port = wait_gateway(svc_log)
            if not gw_port:
                print("重启后网关没起来，日志尾部：")
                print(svc_log.read_text(encoding="utf-8", errors="replace")[-2000:])
                proc.terminate()
                return 1
    print(f"网关已就绪：ws://127.0.0.1:{gw_port}/tui，开始提问（问题里不点名 Skill）…")

    chat_cmd = [
        str(jw), "chat",
        "--mode", "agent",
        "--gateway-url", f"ws://127.0.0.1:{gw_port}/tui",
        "--cwd", str(ws),
        "--project-dir", str(ws),
        "--trusted-dir", str(ws),
        "--timeout", str(args.timeout),
        "--show-tools",
        args.prompt,
    ]

    t0 = time.time()
    r = subprocess.run(chat_cmd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace",
                       timeout=args.timeout + 60, env=env, input="Y\n")
    elapsed = time.time() - t0
    (ws / "chat_stdout.txt").write_text(r.stdout or "", encoding="utf-8")
    (ws / "chat_stderr.txt").write_text(r.stderr or "", encoding="utf-8")
    print(f"chat 退出码 {r.returncode}，耗时 {elapsed:.0f}s")

    # 收工，停掉自己起的服务（按端口找 PID，逐进程结束；子进程比父进程多，terminate 不够）
    try:
        proc.terminate()
        proc.wait(timeout=20)
    except Exception:  # noqa: BLE001
        pass
    # config.yaml 里的端口会覆盖环境变量，所以连日志里出现过的端口一起收
    dead_ports = {env_ports["AGENT_SERVER_PORT"], env_ports["WEB_PORT"],
                  env_ports["GATEWAY_PORT"], gw_port or 0}
    dead_ports |= all_ports_from_log(svc_log)
    stop_services(dead_ports)

    # 抽证据
    sessions = sorted((ws / "agent" / "sessions").glob("*/history.jsonl"),
                      key=lambda p: p.stat().st_mtime)
    if not sessions:
        print("没找到会话记录，失败")
        return 1
    hist = sessions[-1]
    rows = [json.loads(l) for l in hist.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]

    tool_calls = []
    for row in rows:
        if row.get("event_type") == "chat.tool_call":
            tc = row.get("tool_call") or {}
            tool_calls.append(tc)
    names = [tc.get("name") for tc in tool_calls]
    hit = [tc for tc in tool_calls if tc.get("name") == "skill_tool"
           and SKILL_DIR.name in str(tc.get("arguments") or "")]

    print("\n" + "=" * 60)
    print("平台工具调用序列：" + " -> ".join(str(n) for n in names))
    if hit:
        print(f"[OK] 平台自己调用了 {SKILL_DIR.name}")
        print(f"     参数 {hit[0].get('arguments')}")
    else:
        print(f"[FAIL] 平台没有调用 {SKILL_DIR.name}")

    proof = HERE / "live_proof"
    proof.mkdir(exist_ok=True)
    shutil.copyfile(hist, proof / "session_history.jsonl")
    report = {
        "workspace": str(ws),
        "model": args.model,
        "api_base": args.api_base,
        "elapsed_sec": round(elapsed, 1),
        "chat_exit": r.returncode,
        "tool_sequence": names,
        "skill_invoked": bool(hit),
        "skill_args": (hit[0].get("arguments") if hit else None),
    }
    (proof / "live_run_result.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"证据已写：{proof / 'session_history.jsonl'}")
    print(f"结果摘要：{proof / 'live_run_result.json'}")
    if not args.keep:
        print(f"（临时目录 {ws} 保留供核对，可手动删）")
    return 0 if hit else 1


if __name__ == "__main__":
    raise SystemExit(main())
