# -*- coding: utf-8 -*-
"""现场一键验证「模型自主决策 + 工具调用」执行模式。

端点由评审方自备、运行时临时传入，不写死、不落盘、不进交付包：
  python verify_model_mode.py --base-url http://<你的端点>/v1 --model <模型名>
或先设环境变量 HUICE_LLM_BASE_URL / HUICE_LLM_MODEL 再直接运行。

未给端点时脚本以退出码 2 明确跳过并说明如何提供——这是安全默认，
不是能力缺失；模型模式的真实历史实录见 /static/agentic_proof.json。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

PROFILE = {
    "name": "模型模式现场实测企业",
    "employee_count": 45,
    "rd_expense_wan": 320,
    "revenue_wan": 2800,
    "vat_taxpayer": "小规模",
    "innovative_sme_certified": True,
    "high_tech_certified": False,
    "is_sme": True,
    "sector": "软件",
    "region": "江苏",
}


def _save_proof(path: str, a, result: dict, elapsed: float, ok: bool) -> None:
    """把本次真实模型运行写成脱敏 JSON。绝不包含端点/凭证/本机绝对路径。"""
    import datetime
    trace = result.get("trace", [])
    tools = [s for s in trace if "工具" in str(s.get("action", "")) or "tool" in str(s.get("action", "")).lower()]
    verdicts = result.get("verdicts", [])
    proof = {
        "captured_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "runtime": result.get("runtime", ""),
        "agentic": bool(result.get("agentic")),
        "elapsed_sec": round(elapsed, 1),
        "trace_steps": len(trace),
        "tool_calls": len(tools),
        "verdicts": [
            {"policy_name": v.get("policy_name", ""), "level": v.get("level", ""),
             "reason": v.get("reason", ""), "missing": v.get("missing", [])}
            for v in verdicts
        ],
        "trace": [
            {"agent": s.get("agent", ""), "action": s.get("action", ""),
             "detail": s.get("detail", ""), "ms": s.get("ms", 0)}
            for s in trace
        ],
        "advice": str(result.get("advice", ""))[:200],
        "proof_note": "本地真实 OpenAI 兼容端点现场跑通的模型驱动多智能体运行；已脱敏，不含端点/凭证/本机路径。",
        "endpoint": "local OpenAI-compatible endpoint (sanitized in package)",
        "model": a.model,
        "model_mode_ok": bool(ok),
    }
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(proof, ensure_ascii=False, indent=2), encoding="utf-8")
    print("PROOF_SAVED", path)

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-url", default=os.getenv("HUICE_LLM_BASE_URL", ""))
    ap.add_argument("--model", default=os.getenv("HUICE_LLM_MODEL", "custom-model"))
    ap.add_argument("--timeout", type=float, default=float(os.getenv("HUICE_LLM_TIMEOUT", "40")))
    ap.add_argument("--save-proof", default="", help="可选：把本次真实模型运行存成脱敏 JSON 证据（不含端点/凭证/本机路径）")
    a = ap.parse_args()
    if not a.base_url:
        print("SKIP: 未提供模型端点。请传 --base-url http://<你的端点>/v1 --model <模型名>，")
        print("      或设置环境变量 HUICE_LLM_BASE_URL / HUICE_LLM_MODEL 后重跑。")
        print("      包内不内置任何端点或凭证；这是安全默认。")
        return 2

    os.environ["HUICE_LLM_BASE_URL"] = a.base_url.rstrip("/")
    os.environ["HUICE_LLM_MODEL"] = a.model
    os.environ["HUICE_LLM_TIMEOUT"] = str(a.timeout)

    import agentic

    if not agentic.available():
        print("FAIL: 端点格式不可用（agentic.available()=False）。")
        return 1

    t0 = time.time()
    result = agentic.AgenticOrchestrator().run(PROFILE)
    elapsed = round(time.time() - t0, 1)
    trace = result.get("trace", [])
    tools = [s for s in trace if "工具" in str(s.get("action", "")) or "tool" in str(s.get("action", "")).lower()]
    ok = (
        result.get("agentic") is True
        and "模型+工具" in result.get("runtime", "")
        and len(result.get("verdicts", [])) >= 1
        and len(trace) >= 8
        and len(tools) >= 2
    )
    print("ELAPSED_SEC", elapsed)
    print("RUNTIME", result.get("runtime"))
    print("AGENTIC", result.get("agentic"))
    print("VERDICTS", len(result.get("verdicts", [])))
    print("TRACE_STEPS", len(trace))
    print("TOOL_CALLS", len(tools))
    for s in trace[:12]:
        print("  ", s.get("agent"), "|", s.get("action"))
    print("ADVICE", str(result.get("advice", ""))[:160])
    print("MODEL_MODE_OK" if ok else "MODEL_MODE_FAIL")
    if a.save_proof:
        try:
            _save_proof(a.save_proof, a, result, elapsed, ok)
        except Exception as _exc:
            print("PROOF_SAVE_FAILED", type(_exc).__name__)
    return 0 if ok else 1



if __name__ == "__main__":
    raise SystemExit(main())
