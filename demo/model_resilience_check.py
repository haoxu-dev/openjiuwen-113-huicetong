# -*- coding: utf-8 -*-
"""模型模式故障注入自检：端点超时 / HTTP 500 / 脏返回时不得崩溃、不得假答。

离线可跑（仅本机回环临时服务器，不访问外网、不含任何真实端点或凭证）。
运行：python demo/model_resilience_check.py
"""
from __future__ import annotations

import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from agentic import AgenticOrchestrator, rule_run  # noqa: E402

PROFILE = {
    "name": "故障注入测试企业",
    "employee_count": 45,
    "rd_expense_wan": 320,
    "revenue_wan": 2800,
    "vat_taxpayer": "小规模",
    "innovative_sme_certified": True,
    "is_sme": True,
    "sector": "软件",
    "region": "江苏",
}


def _levels(result: dict) -> list[tuple[str, str]]:
    return [(v.get("policy_name", ""), v.get("level", "")) for v in result.get("verdicts", [])]


class _Server:
    """一次性本地回环 HTTP server：mode=timeout/500/garbage。"""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                if length:
                    self.rfile.read(length)
                if outer.mode == "timeout":
                    time.sleep(1.2)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    try:
                        self.wfile.write(b'{"choices":[{"message":{"role":"assistant","content":"late"}}]}')
                    except OSError:
                        pass
                elif outer.mode == "http_500":
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"error":"upstream failure"}')
                elif outer.mode == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:7874/v1/chat/completions")
                    self.end_headers()
                else:  # garbage
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    body = {"choices": [{"message": {
                        "role": "assistant",
                        "content": "这不是 JSON，也没有调用任何工具：随便编一个政策金额 999 万。",
                    }}]}
                    self.wfile.write(json.dumps(body, ensure_ascii=False).encode("utf-8"))

            def log_message(self, fmt, *args):  # silence
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()

    @property
    def base(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"


def main() -> int:
    baseline = rule_run(dict(PROFILE))
    base_levels = _levels(baseline)
    failures: list[str] = []
    print("baseline:", len(baseline.get("verdicts", [])), "verdicts; runtime=", baseline.get("runtime"))
    for mode, timeout in (("timeout", 0.25), ("http_500", 5.0), ("redirect", 5.0), ("garbage", 5.0)):
        srv = _Server(mode)
        try:
            t0 = time.time()
            res = AgenticOrchestrator(
                llm_base=srv.base, llm_model="fault-test", llm_timeout=timeout
            ).run(dict(PROFILE))
            elapsed = round(time.time() - t0, 2)
            levels = _levels(res)
            if mode in ("timeout", "http_500", "redirect"):
                ok_runtime = "offline" in str(res.get("runtime", "")) and res.get("agentic") is False
            else:
                # 脏返回：允许模型路径走完（无工具/无有效 JSON），但不得编造政策结论
                ok_runtime = len(levels) == len(base_levels) and levels == base_levels
            ok_levels = levels == base_levels
            ok = ok_runtime and ok_levels and not any("999" in json.dumps(v, ensure_ascii=False) for v in res.get("verdicts", []))
            print(f"[{mode}] elapsed={elapsed}s runtime={res.get('runtime')} agentic={res.get('agentic')} "
                  f"levels_same={ok_levels} pass={ok}")
            if not ok:
                failures.append(mode)
        finally:
            srv.close()
    if failures:
        print("RESILIENCE_FAIL:", failures)
        return 1
    print("RESILIENCE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
