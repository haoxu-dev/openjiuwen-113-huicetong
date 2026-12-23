# coding: utf-8
"""示例生成器：用真实 SDK 环境运行 scope_diff_audit，产出 examples/ 下 3 个示例 JSON。

用法（在插件根目录 build/yagni-scope-gate/yagni-scope-gate 下）：
    PYTHONPATH=<sdk> python tools/make_examples.py

示例 output 为工具真实返回值，非手写。测试会重新调用并断言一致。
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent          # .../yagni-scope-gate/tools
_ROOT = _HERE.parent                              # .../yagni-scope-gate（内层包根）
sys.path.insert(0, str(_ROOT / "lib"))
sys.path.insert(0, str(_HERE))

from scope_contract_build import ScopeContractBuildTool  # noqa: E402
from scope_diff_audit import ScopeDiffAuditTool  # noqa: E402

_EXAMPLES_DIR = _ROOT / "examples"

# ---------------------------------------------------------------------------
# 示例 1：合规 —— 需求 /health + 路由 diff -> PASS
# ---------------------------------------------------------------------------
REQ_HEALTH = (
    "# 需求：健康检查端点\n"
    "- 为服务添加 /health 健康检查端点；\n"
    "- 返回 200 和 JSON 状态；\n"
    "非目标：不改数据库 schema。\n"
)

DIFF_HEALTH = """diff --git a/app.py b/app.py
index 111..222 100644
--- a/app.py
+++ b/app.py
@@ -8,6 +8,9 @@ def create_app():
     app = Flask(__name__)

+    @app.get("/health")
+    def health():
+        return {"status": "ok"}, 200
+
     @app.get("/orders")
     def orders():
         return list_orders()
"""

# ---------------------------------------------------------------------------
# 示例 2：越界 —— 需求 /health + requirements 加依赖 -> OUT_OF_SCOPE
# ---------------------------------------------------------------------------
DIFF_DEP = """diff --git a/requirements.txt b/requirements.txt
index 333..444 100644
--- a/requirements.txt
+++ b/requirements.txt
@@ -1,2 +1,3 @@
 flask==2.3.0
+httpx==0.27.0
 gunicorn==21.2.0
"""

# ---------------------------------------------------------------------------
# 示例 3：中性/未确认 —— 仅缩进变化 -> NEUTRAL；无匹配内部改动 -> UNRESOLVED
# ---------------------------------------------------------------------------
DIFF_NEUTRAL = """diff --git a/app.py b/app.py
index 555..666 100644
--- a/app.py
+++ b/app.py
@@ -8,3 +8,3 @@ def create_app():
-        app = Flask(__name__)
+            app = Flask(__name__)
"""

# 无匹配内部改动：模块级常量与内部 import，不触发规则 3-8，也无 clause 匹配
DIFF_UNRESOLVED = """diff --git a/internal_config.py b/internal_config.py
index 777..888 100644
--- a/internal_config.py
+++ b/internal_config.py
@@ -1,2 +1,4 @@
 DEFAULT_TIMEOUT = 30
+MAX_RETRIES = 5
+BACKOFF_FACTOR = 2.0
+LOG_FORMAT = "%(asctime)s %(levelname)s %(message)s"
"""


async def _build_contract(tool: ScopeContractBuildTool, requirement_text: str,
                          non_goals: list[str] | None = None) -> dict:
    inputs: dict = {"requirement_text": requirement_text}
    if non_goals:
        inputs["non_goals"] = non_goals
    r = await tool.invoke(inputs)
    if not r.get("success"):
        raise RuntimeError(f"contract build failed: {r}")
    return r["contract"]


async def _audit(tool: ScopeDiffAuditTool, diff: str, contract: dict) -> dict:
    r = await tool.invoke({"diff": diff, "contract": contract})
    if not r.get("success"):
        raise RuntimeError(f"audit failed: {r}")
    return r


async def main() -> None:
    _EXAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    contract_tool = ScopeContractBuildTool()
    audit_tool = ScopeDiffAuditTool()

    contract_health = await _build_contract(contract_tool, REQ_HEALTH)

    # 示例 1：PASS
    out1 = await _audit(audit_tool, DIFF_HEALTH, contract_health)
    assert out1["verdict"] == "PASS", out1["verdict"]
    ex1 = {
        "name": "in_scope_health_route",
        "description": "合规示例：需求授权 /health 健康检查端点，路由 diff 命中条款 -> PASS",
        "tool": "scope_diff_audit",
        "contract": contract_health,
        "input": {"diff": DIFF_HEALTH, "contract": contract_health},
        "output": out1,
    }

    # 示例 2：OUT_OF_SCOPE
    out2 = await _audit(audit_tool, DIFF_DEP, contract_health)
    assert out2["verdict"] == "OUT_OF_SCOPE", out2["verdict"]
    assert any(f["rule"] == "NEW_DEPENDENCY" for f in out2["findings"]), out2["findings"]
    ex2 = {
        "name": "out_of_scope_dependency",
        "description": "越界示例：需求只授权 /health 端点，requirements.txt 新增 httpx 依赖未获授权 -> OUT_OF_SCOPE",
        "tool": "scope_diff_audit",
        "contract": contract_health,
        "input": {"diff": DIFF_DEP, "contract": contract_health},
        "output": out2,
    }

    # 示例 3a：NEUTRAL（仅格式化）
    out3a = await _audit(audit_tool, DIFF_NEUTRAL, contract_health)
    assert out3a["verdict"] == "NEUTRAL", out3a["verdict"]
    # 示例 3b：UNRESOLVED（无匹配内部改动，不拦）
    out3b = await _audit(audit_tool, DIFF_UNRESOLVED, contract_health)
    assert out3b["verdict"] == "UNRESOLVED", out3b["verdict"]
    assert not any(f["status"] == "OUT_OF_SCOPE" for f in out3b["findings"])
    ex3 = {
        "name": "neutral_or_unresolved",
        "description": "边界示例：仅格式化 -> NEUTRAL；无确定性匹配的内部改动 -> UNRESOLVED（只记录不拦截）",
        "tool": "scope_diff_audit",
        "contract": contract_health,
        "input_neutral": {"diff": DIFF_NEUTRAL, "contract": contract_health},
        "input_unresolved": {"diff": DIFF_UNRESOLVED, "contract": contract_health},
        "output_neutral": out3a,
        "output_unresolved": out3b,
    }

    for name, payload in (
        ("in_scope_health_route.json", ex1),
        ("out_of_scope_dependency.json", ex2),
        ("neutral_or_unresolved.json", ex3),
    ):
        path = _EXAMPLES_DIR / name
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"written: {path} ({path.stat().st_size} bytes)")

    print("verdicts:", out1["verdict"], out2["verdict"], out3a["verdict"], out3b["verdict"])


if __name__ == "__main__":
    asyncio.run(main())