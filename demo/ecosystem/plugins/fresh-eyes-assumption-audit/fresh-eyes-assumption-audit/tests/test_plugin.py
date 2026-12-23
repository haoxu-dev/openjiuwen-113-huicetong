# coding: utf-8
"""零历史假设审计插件测试套件（unittest，≥36 项）。

覆盖：Tool 合同（isinstance/card.id/importlib/asyncio/stream/dict+对象/坏输入）、
pack 确定性、history 注入输出不变、空/超长输入 error、diff 解析（多文件多 hunk/
CRLF/0-based anchor/测试与注释跳过）、10 类检测器正例与 STATED 抑制反例、
CONTRADICTED 反例、pack_hash 校验、确定性、Rail 全路径、无网络。

运行：
  PYTHONPATH=<sdk> python -m unittest discover -s tests -v
"""

from __future__ import annotations

import asyncio
import importlib.util
import inspect
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_PKG_DIR = _HERE.parent  # fresh-eyes-assumption-audit/（内层）
_LIB_DIR = _PKG_DIR / "lib"
_TOOLS_DIR = _PKG_DIR / "tools"
_RAILS_DIR = _PKG_DIR / "rails"

for _d in (str(_LIB_DIR), str(_TOOLS_DIR), str(_RAILS_DIR)):
    if _d not in sys.path:
        sys.path.insert(0, _d)

import assumption_audit_core as core  # noqa: E402
from fresh_eyes_pack import FreshEyesPackTool  # noqa: E402
from assumption_signal_scan import AssumptionSignalScanTool  # noqa: E402
from fresh_eyes_assumption_rail import FreshEyesAssumptionRail  # noqa: E402

from openjiuwen.core.foundation.tool import Tool  # noqa: E402
from openjiuwen.core.single_agent.rail import AgentRail, AgentCallbackEvent  # noqa: E402


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------------------
# 测试用 diff 素材
# ---------------------------------------------------------------------------

DIFF_SIZE = ("--- a/uploader.py\n+++ b/uploader.py\n@@ -10,2 +10,3 @@\n"
             " def upload(f):\n"
             "+    MAX_UPLOAD_SIZE = 2 * 1024 ** 3\n"
             "     return f\n")

DIFF_LOCK = ("--- a/store.py\n+++ b/store.py\n@@ -1,1 +1,2 @@\n"
             " def incr():\n"
             "+    lock = threading.Lock()\n")

DIFF_CACHE = ("--- a/memo.py\n+++ b/memo.py\n@@ -1,1 +1,2 @@\n"
             " def calc():\n"
             "+    @functools.lru_cache(maxsize=128)\n")

# 裸 @lru_cache（无 functools. 前缀）：回归 _CACHING_PATTERNS 漏检缺陷
DIFF_CACHE_BARE = ("--- a/memo.py\n+++ b/memo.py\n@@ -1,1 +1,2 @@\n"
                   " def calc():\n"
                   "+    @lru_cache(maxsize=128)\n")

DIFF_CONFIG = ("--- a/cfg.py\n+++ b/cfg.py\n@@ -1,1 +1,2 @@\n"
             " # module\n"
             "+CACHE_TTL = int(os.getenv(\"CACHE_TTL\", \"300\"))\n")

DIFF_EXCEPT_PASS = ("--- a/ops.py\n+++ b/ops.py\n@@ -1,1 +1,4 @@\n"
                   " def run():\n"
                   "+    try:\n"
                   "+    except Exception:\n"
                   "+        pass\n")

DIFF_SIG_CHANGE = ("--- a/p.py\n+++ b/p.py\n@@ -1,2 +1,2 @@\n"
                   "-def parse(text):\n"
                   "+def parse(text, page=1):\n"
                   "     return text\n")

DIFF_SIG_DELETE = ("--- a/p.py\n+++ b/p.py\n@@ -1,3 +1,2 @@\n"
                   " def keep():\n"
                   "+    pass\n"
                   "-def legacy_api(x):\n"
                   "     return 1\n")

DIFF_REQ_CHANGE = ("--- a/requirements.txt\n+++ b/requirements.txt\n@@ -1,1 +1,1 @@\n"
                   "-requests==2.31.0\n"
                   "+requests>=2.32\n")

DIFF_PAGE = ("--- a/q.py\n+++ b/q.py\n@@ -1,1 +1,2 @@\n"
             " def query():\n"
             "+    rows = db.query(page_size=50)\n")

DIFF_PERM = ("--- a/v.py\n+++ b/v.py\n@@ -1,1 +1,2 @@\n"
             " def admin_view():\n"
             "+    @permission_required(\"admin\")\n")

DIFF_CSV = ("--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n"
             " def export(df):\n"
             "+    df.to_csv(\"out.csv\")\n")

DIFF_OPENW = ("--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n"
              " def run(data):\n"
              "+    open(\"data.txt\", \"w\").write(data)\n")


# ---------------------------------------------------------------------------
# fake ctx for Rail tests
# ---------------------------------------------------------------------------

class FakeResponse:
    def __init__(self, content: Any) -> None:
        self.content = content


class FakeInputs:
    def __init__(self, content: Any) -> None:
        self.response = FakeResponse(content)


class FakeCtx:
    def __init__(self, content: Any = "", extra: dict | None = None) -> None:
        self.inputs = FakeInputs(content)
        self.extra = extra if extra is not None else {}
        self.force_calls: list[dict] = []

    def request_force_finish(self, payload: dict) -> None:
        self.force_calls.append(payload)


class BoomCtx:
    """inputs 属性抛异常，用于触发 Rail 内部异常路径。"""

    def __init__(self) -> None:
        self.extra: dict = {}
        self.force_calls: list[dict] = []

    @property
    def inputs(self):  # noqa: D102
        raise RuntimeError("boom")

    def request_force_finish(self, payload: dict) -> None:
        self.force_calls.append(payload)


# ===========================================================================
# A. Tool 合同
# ===========================================================================

class TestToolContract(unittest.TestCase):
    def test_tool1_isinstance_tool(self):
        self.assertIsInstance(FreshEyesPackTool(), Tool)

    def test_tool2_isinstance_tool(self):
        self.assertIsInstance(AssumptionSignalScanTool(), Tool)

    def test_tool1_card_id(self):
        self.assertEqual(FreshEyesPackTool().card.id, "fresh_eyes_pack")

    def test_tool2_card_id(self):
        self.assertEqual(AssumptionSignalScanTool().card.id, "assumption_signal_scan")

    def test_tools_importable_by_path(self):
        for path, mod_name in ((_TOOLS_DIR / "fresh_eyes_pack.py", "t1"),
                              (_TOOLS_DIR / "assumption_signal_scan.py", "t2"),
                              (_RAILS_DIR / "fresh_eyes_assumption_rail.py", "t3")):
            self.assertTrue(path.exists(), f"missing {path}")
            spec = importlib.util.spec_from_file_location(mod_name, str(path))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            self.assertTrue(hasattr(mod, (
                "FreshEyesPackTool", "AssumptionSignalScanTool", "FreshEyesAssumptionRail"
            )[("t1", "t2", "t3").index(mod_name)]))

    def test_tool1_invoke_is_coroutine(self):
        t = FreshEyesPackTool()
        self.assertTrue(asyncio.iscoroutinefunction(t.invoke))
        # stream 是异步生成器函数（yield 单个结果），用 isasyncgenfunction 判定
        self.assertTrue(inspect.isasyncgenfunction(t.stream))

    def test_tool2_invoke_is_coroutine(self):
        t = AssumptionSignalScanTool()
        self.assertTrue(asyncio.iscoroutinefunction(t.invoke))
        self.assertTrue(inspect.isasyncgenfunction(t.stream))

    def test_tool1_dict_input(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        self.assertTrue(r["success"])

    def test_tool1_object_input(self):
        class Obj:
            requirement = "需求"
            diff = DIFF_SIZE
            constraints = None
        r = run(FreshEyesPackTool().invoke(Obj()))
        self.assertTrue(r["success"])

    def test_tool1_stream_yields(self):
        t = FreshEyesPackTool()

        async def collect():
            return [c async for c in t.stream({"requirement": "需求", "diff": DIFF_SIZE})]
        chunks = run(collect())
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0]["success"])

    def test_tool1_empty_requirement_error(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "", "diff": DIFF_SIZE}))
        self.assertFalse(r["success"])
        self.assertIn("requirement", r["error"])

    def test_tool1_empty_diff_error(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": ""}))
        self.assertFalse(r["success"])
        self.assertIn("diff", r["error"])

    def test_tool1_nonstring_error(self):
        r = run(FreshEyesPackTool().invoke({"requirement": 123, "diff": DIFF_SIZE}))
        self.assertFalse(r["success"])

    def test_tool1_overlong_requirement_error(self):
        r = run(FreshEyesPackTool().invoke(
            {"requirement": "x" * 200_001, "diff": DIFF_SIZE}))
        self.assertFalse(r["success"])
        self.assertIn("超长", r["error"])

    def test_tool1_overlong_diff_error(self):
        r = run(FreshEyesPackTool().invoke(
            {"requirement": "需求", "diff": "x" * 500_001}))
        self.assertFalse(r["success"])

    def test_tool2_bad_schema_error(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"pack": {"schema": "wrong", "materials": {}}}))
        self.assertFalse(r["success"])
        self.assertIn("schema", r["error"])

    def test_tool2_no_input_error(self):
        r = run(AssumptionSignalScanTool().invoke({}))
        self.assertFalse(r["success"])

    def test_rail_isinstance_agentrail(self):
        self.assertIsInstance(FreshEyesAssumptionRail(), AgentRail)

    def test_rail_get_callbacks_contains_after_model_call(self):
        rail = FreshEyesAssumptionRail()
        cb = rail.get_callbacks()
        self.assertIn(AgentCallbackEvent.AFTER_MODEL_CALL, cb)

    def test_rail_priority_85(self):
        self.assertEqual(FreshEyesAssumptionRail.priority, 85)


# ===========================================================================
# B. pack 构造：确定性 / history 注入 / 规范化
# ===========================================================================

class TestPackBuilding(unittest.TestCase):
    def test_pack_schema_and_fields(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        pack = r["pack"]
        self.assertEqual(pack["schema"], "fresh-eyes-pack/v1")
        self.assertEqual(pack["used_inputs"], ["requirement", "diff", "constraints"])
        self.assertEqual(pack["excluded_sources"], [
            "conversation_history", "readme", "prior_conclusions",
            "session_memory", "other_repository_docs"])
        self.assertIn("blinding_rule", pack)
        self.assertEqual(set(pack["materials"].keys()),
                         {"requirement", "diff", "constraints"})

    def test_pack_deterministic_same_hash(self):
        t = FreshEyesPackTool()
        inp = {"requirement": "需求", "diff": DIFF_SIZE, "constraints": "约束"}
        r1 = run(t.invoke(inp))
        r2 = run(t.invoke(inp))
        self.assertEqual(r1["pack_id"], r2["pack_id"])
        self.assertEqual(r1["pack"], r2["pack"])
        self.assertEqual(r1["zero_history_brief"], r2["zero_history_brief"])

    def test_pack_hash_matches_recompute(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        self.assertEqual(r["pack_id"], r["pack"]["pack_hash"])
        self.assertEqual(len(r["pack_id"]), 64)

    def test_history_injection_output_identical(self):
        t = FreshEyesPackTool()
        base = {"requirement": "需求", "diff": DIFF_SIZE}
        injected = dict(base)
        injected["history"] = "SECRET-HISTORY-MARKER"
        injected["conversation_history"] = "SECRET-CONV"
        injected["readme"] = "SECRET-README"
        injected["prior_conclusions"] = "SECRET-PRIOR"
        injected["memory"] = "SECRET-MEMORY"
        r_clean = run(t.invoke(base))
        r_dirty = run(t.invoke(injected))
        self.assertEqual(json.dumps(r_clean, sort_keys=True, ensure_ascii=False),
                         json.dumps(r_dirty, sort_keys=True, ensure_ascii=False))
        self.assertNotIn("SECRET", json.dumps(r_dirty, ensure_ascii=False))

    def test_crlf_bom_normalized(self):
        diff_crlf = "\ufeff--- a/u.py\r\n+++ b/u.py\r\n@@ -1,1 +1,2 @@\r\n def up():\r\n+    pass\r\n"
        r = run(FreshEyesPackTool().invoke({"requirement": "\ufeff需求\r\n次行", "diff": diff_crlf}))
        mat = r["pack"]["materials"]
        self.assertFalse(mat["requirement"].startswith("\ufeff"))
        self.assertNotIn("\r", mat["requirement"])
        self.assertNotIn("\r", mat["diff"])
        self.assertNotIn("\ufeff", mat["requirement"])

    def test_constraints_empty_kept_field(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        self.assertIn("constraints", r["pack"]["materials"])
        self.assertEqual(r["pack"]["materials"]["constraints"], "")

    def test_zero_history_brief_content(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        brief = r["zero_history_brief"]
        self.assertIn("## 需求", brief)
        self.assertIn("## 约束（可选）", brief)
        self.assertIn("## 变更（unified diff）", brief)
        self.assertIn("支持大文件上传", brief)  # 原文嵌入不改写
        self.assertIn("只允许使用本包", brief)

    def test_zero_history_brief_no_history_text(self):
        r = run(FreshEyesPackTool().invoke(
            {"requirement": "需求", "diff": DIFF_SIZE, "history": "LEAK-CHECK"}))
        self.assertNotIn("LEAK-CHECK", r["zero_history_brief"])

    def test_validate_pack_roundtrip(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        ok, err = core.validate_pack(r["pack"])
        self.assertTrue(ok, err)

    def test_validate_pack_tampered_hash(self):
        r = run(FreshEyesPackTool().invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        bad = dict(r["pack"])
        bad["pack_hash"] = "a" * 64
        ok, err = core.validate_pack(bad)
        self.assertFalse(ok)
        self.assertIn("pack_hash", err)


# ===========================================================================
# C. diff 解析
# ===========================================================================

class TestDiffParsing(unittest.TestCase):
    def test_multi_file_multi_hunk(self):
        diff = ("--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n def f():\n+    x = 1\n"
                "--- b/b.py\n+++ b/b.py\n@@ -5,2 +5,3 @@\n def g():\n+    y = 2\n")
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0]["file"], "a.py")
        self.assertEqual(files[1]["file"], "b.py")
        self.assertEqual(files[0]["hunks"][0]["lines"][1]["new_no"], 1)
        self.assertEqual(files[1]["hunks"][0]["lines"][1]["new_no"], 5)

    def test_optional_hunk_counts(self):
        diff = "--- a/a.py\n+++ b/a.py\n@@ -1 +1,2 @@\n def f():\n+    pass\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0]["hunks"][0]["new_start"], 1)

    def test_zero_based_anchor(self):
        diff = ("--- a/a.py\n+++ b/a.py\n@@ -10,3 +10,4 @@\n line9\n"
                "+added_at_10\n line10\n")
        files = core.parse_unified_diff(diff)
        added = [l for l in files[0]["hunks"][0]["lines"] if l["kind"] == "add"][0]
        self.assertEqual(added["new_no"], 10)  # 0-based：新侧行号
        # @@ -3,2 的 3 是 1-based 旧侧起点 -> 0-based 为 2
        deleted_diff = "--- a/a.py\n+++ b/a.py\n@@ -3,2 +3,1 @@\n-removed_at_3\n keep\n"
        fd = core.parse_unified_diff(deleted_diff)
        deleted = [l for l in fd[0]["hunks"][0]["lines"] if l["kind"] == "del"][0]
        self.assertEqual(deleted["old_no"], 2)

    def test_dev_null_and_prefixes(self):
        diff = "--- /dev/null\n+++ b/newfile.py\n@@ -0,0 +1,1 @@\n+content\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0]["new_path"], "newfile.py")
        self.assertEqual(files[0]["old_path"], None)

    def test_crlf_diff_parsed(self):
        diff = "--- a/a.py\r\n+++ b/a.py\r\n@@ -1,1 +1,2 @@\r\n def f():\r\n+    pass\r\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["hunks"][0]["lines"][1]["text"], "    pass")

    def test_fence_stripped(self):
        diff = "```diff\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\n def f():\n+    pass\n```"
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)

    def test_test_paths_skipped(self):
        for path in ("tests/test_a.py", "src/test/mod.py", "a/test_thing.py",
                     "spec/foo.spec.ts", "foo.test.js", "a/b_test.py"):
            self.assertTrue(core._is_test_path(path), path)
        self.assertFalse(core._is_test_path("src/main.py"))

    def test_scan_skips_test_file(self):
        diff = ("--- a/tests/test_u.py\n+++ b/tests/test_u.py\n@@ -1,1 +1,2 @@\n"
                " def test_up():\n+    MAX_UPLOAD_SIZE = 999\n")
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "随便", "diff": diff}))
        self.assertTrue(r["success"])
        self.assertEqual(len(r["candidates"]), 0)
        self.assertTrue(any("测试路径" in n for n in r["scan_notes"]))

    def test_scan_skips_comment_lines(self):
        diff = ("--- a/y.py\n+++ b/y.py\n@@ -1,1 +1,2 @@\n def f():\n"
                "+    # MAX_UPLOAD_SIZE = 999 只是注释\n")
        r = run(AssumptionSignalScanTool().invoke({"requirement": "随便", "diff": diff}))
        self.assertEqual(len(r["candidates"]), 0)

    def test_scan_skips_comment_line_bare_lru_cache(self):
        # 回归护栏：裸 @lru_cache 修复后，纯注释行仍不得报候选（不误伤）
        diff = ("--- a/y.py\n+++ b/y.py\n@@ -1,1 +1,2 @@\n def f():\n"
                "+    # @lru_cache(maxsize=128) 只是注释\n")
        r = run(AssumptionSignalScanTool().invoke({"requirement": "禁用缓存", "diff": diff}))
        self.assertTrue(r["success"])
        self.assertEqual(len(r["candidates"]), 0)

    def test_no_hunk_error(self):
        r = run(AssumptionSignalScanTool().invoke({"requirement": "需求", "diff": "not a diff"}))
        self.assertFalse(r["success"])
        self.assertIn("hunk", r["error"])

    def test_deleted_sql_comment_not_misread_as_file_header(self):
        # 回归：删除 SQL 注释 `-- old comment` 的 diff 行是 `--- old comment`，
        # 必须按 hunk 删除行消费，不能被 `--- ` 文件头判断改路径/清空 hunk。
        diff = (
            "diff --git a/db/schema.sql b/db/schema.sql\n"
            "--- a/db/schema.sql\n+++ b/db/schema.sql\n"
            "@@ -1,3 +1,2 @@\n"
            "--- old comment\n"
            " SELECT 1;\n"
            "-  SELECT 2;\n"
            "+  SELECT 3;\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)
        f = files[0]
        self.assertEqual(f["old_path"], "db/schema.sql")
        self.assertEqual(f["new_path"], "db/schema.sql")
        lines = f["hunks"][0]["lines"]
        self.assertEqual(
            [(l["kind"], l["text"]) for l in lines],
            [("del", "-- old comment"), ("ctx", "SELECT 1;"),
             ("del", "  SELECT 2;"), ("add", "  SELECT 3;")],
        )

    def test_added_double_plus_not_misread_as_file_header(self):
        # 回归：新增内容 `++ added heading` 的 diff 行是 `+++ added heading`，
        # 必须按 hunk 新增行消费，不能被 `+++ ` 文件头判断改路径并截断 hunk。
        diff = (
            "diff --git a/notes.md b/notes.md\n"
            "--- a/notes.md\n+++ b/notes.md\n"
            "@@ -1,2 +1,3 @@\n"
            " title\n"
            "+++ added heading\n"
            " body\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)
        f = files[0]
        self.assertEqual(f["old_path"], "notes.md")
        self.assertEqual(f["new_path"], "notes.md")
        lines = f["hunks"][0]["lines"]
        self.assertEqual(
            [(l["kind"], l["text"]) for l in lines],
            [("ctx", "title"), ("add", "++ added heading"), ("ctx", "body")],
        )


# ===========================================================================
# D. 10 类检测器：UNSTATED 正例
# ===========================================================================

class TestDetectorsUnstated(unittest.TestCase):
    def _scan(self, req, diff, cons=None):
        inp = {"requirement": req, "diff": diff}
        if cons:
            inp["constraints"] = cons
        return run(AssumptionSignalScanTool().invoke(inp))

    def test_numeric_limit_unstated(self):
        r = self._scan("支持大文件上传", DIFF_SIZE)
        self.assertEqual(len(r["candidates"]), 1)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "numeric_limit")
        self.assertEqual(c["spec_status"], "UNSTATED")
        self.assertIn("2 GiB", c["assumption"])
        self.assertEqual(c["anchor"], "uploader.py#L10")

    def test_concurrency_unstated(self):
        r = self._scan("优化计数性能", DIFF_LOCK)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "concurrency")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_caching_unstated(self):
        r = self._scan("加速计算", DIFF_CACHE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "caching")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_caching_bare_lru_cache_unstated(self):
        # 回归：需求只谈性能 + 裸 @lru_cache -> UNSTATED（\blru_cache\b 修复）
        r = self._scan("优化计算性能", DIFF_CACHE_BARE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "caching")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_persistence_unstated(self):
        r = self._scan("处理数据", DIFF_CSV)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "persistence")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_resource_budget_unstated(self):
        r = self._scan("查询数据", DIFF_PAGE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "resource_budget")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_config_default_unstated(self):
        # 需求只说“支持缓存”，未提配置/默认值 -> 配置前提未声明
        r = self._scan("支持缓存", DIFF_CONFIG)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "config_default")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_error_fallback_unstated(self):
        # 泛泛“处理错误”不算已声明
        r = self._scan("处理各种错误情况", DIFF_EXCEPT_PASS)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "error_fallback")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_security_privacy_unstated(self):
        r = self._scan("新增导出接口", DIFF_PERM)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "security_privacy")
        self.assertEqual(c["spec_status"], "UNSTATED")

    def test_api_compatibility_unstated(self):
        r = self._scan("优化解析功能", DIFF_SIG_CHANGE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "api_compatibility")
        self.assertEqual(c["spec_status"], "UNSTATED")
        self.assertEqual(c["side"], "new")

    def test_api_deleted_unstated_old_side(self):
        r = self._scan("清理代码", DIFF_SIG_DELETE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "api_compatibility")
        self.assertEqual(c["spec_status"], "UNSTATED")
        self.assertEqual(c["side"], "old")

    def test_dependency_version_unstated(self):
        r = self._scan("修复网络请求问题", DIFF_REQ_CHANGE)
        c = r["candidates"][0]
        self.assertEqual(c["category"], "dependency_version")
        self.assertEqual(c["spec_status"], "UNSTATED")
        self.assertIn("requests", c["assumption"])

    def test_dependency_new_pkg_not_reported(self):
        # 全新依赖新增不归本插件（归 yagni-scope-gate），必须跳过
        diff = ("--- a/requirements.txt\n+++ b/requirements.txt\n@@ -1,1 +1,2 @@\n"
                " flask==2.0\n+numpy>=1.24\n")
        r = self._scan("加个科学计算功能", diff)
        cats = [c["category"] for c in r["candidates"]]
        self.assertNotIn("dependency_version", cats)

    def test_unresolved_numeric_expr(self):
        diff = ("--- a/z.py\n+++ b/z.py\n@@ -1,1 +1,2 @@\n def f():\n"
                "+    MAX_DEPTH = compute_depth()\n")
        # 不可算且名字像边界声明 -> UNRESOLVED 或按实现不报；此处断言不产生 STATED
        r = self._scan("随便", diff)
        for c in r["candidates"]:
            self.assertNotEqual(c["spec_status"], "STATED")


# ===========================================================================
# E. STATED 抑制反例（必须 0 open candidates）
# ===========================================================================

class TestStatedSuppression(unittest.TestCase):
    def _scan(self, req, diff, cons=None):
        inp = {"requirement": req, "diff": diff}
        if cons:
            inp["constraints"] = cons
        return run(AssumptionSignalScanTool().invoke(inp))

    def assert_zero_candidates(self, r):
        self.assertTrue(r["success"], r)
        self.assertEqual(len(r["candidates"]), 0, r["candidates"])
        self.assertGreaterEqual(r["summary"]["stated_suppressed"], 1)

    def test_stated_2gib_limit(self):
        r = self._scan("上传大小上限 2 GiB", DIFF_SIZE)
        self.assert_zero_candidates(r)

    def test_stated_2gib_expression_equivalence(self):
        # 需求“2 GiB” 与 2 * 1024**3 等值
        r = self._scan("上传大小上限 2GiB", DIFF_SIZE)
        self.assert_zero_candidates(r)

    def test_stated_lock(self):
        r = self._scan("并发安全，使用互斥锁保护计数", DIFF_LOCK)
        self.assert_zero_candidates(r)

    def test_stated_cache(self):
        r = self._scan("允许缓存结果", DIFF_CACHE)
        self.assert_zero_candidates(r)

    def test_stated_cache_bare_lru_cache(self):
        # 回归：需求“允许缓存结果” + 裸 @lru_cache -> STATED 抑制，0 open candidates
        r = self._scan("允许缓存结果", DIFF_CACHE_BARE)
        self.assert_zero_candidates(r)

    def test_stated_config_env_key(self):
        r = self._scan("通过环境变量 CACHE_TTL 配置缓存过期时间", DIFF_CONFIG)
        self.assert_zero_candidates(r)

    def test_stated_error_fallback(self):
        r = self._scan("忽略异常并返回默认值", DIFF_EXCEPT_PASS)
        self.assert_zero_candidates(r)

    def test_stated_api_signature(self):
        r = self._scan("给 parse 加 page 参数", DIFF_SIG_CHANGE)
        self.assert_zero_candidates(r)

    def test_stated_dep_upgrade(self):
        r = self._scan("升级 requests 到至少 2.32", DIFF_REQ_CHANGE)
        self.assert_zero_candidates(r)

    def test_stated_pagination(self):
        r = self._scan("支持分页", DIFF_PAGE)
        self.assert_zero_candidates(r)

    def test_stated_admin_only(self):
        r = self._scan("新增 /admin 接口，仅管理员可访问", DIFF_PERM)
        self.assert_zero_candidates(r)

    def test_stated_csv_save(self):
        r = self._scan("保存 CSV 到文件", DIFF_CSV)
        self.assert_zero_candidates(r)

    def test_stated_timeout_seconds(self):
        diff = ("--- a/c.py\n+++ b/c.py\n@@ -1,1 +1,2 @@\n def call():\n"
                "+    resp = client.get(url, timeout=30)\n")
        r = self._scan("请求超时 30 秒", diff)
        self.assert_zero_candidates(r)

    def test_stated_retry_count(self):
        diff = ("--- a/r.py\n+++ b/r.py\n@@ -1,1 +1,2 @@\n def fetch():\n"
                "+    resp = client.get(url, max_retries=3)\n")
        r = self._scan("失败重试 3 次", diff)
        self.assert_zero_candidates(r)


# ===========================================================================
# F. CONTRADICTED 反例
# ===========================================================================

class TestContradicted(unittest.TestCase):
    def _scan(self, req, diff):
        return run(AssumptionSignalScanTool().invoke({"requirement": req, "diff": diff}))

    def _first(self, r):
        self.assertTrue(r["success"], r)
        self.assertGreaterEqual(len(r["candidates"]), 1)
        return r["candidates"][0]

    def test_contradicted_1gib_vs_2gib(self):
        c = self._first(self._scan("上传大小上限 1 GiB", DIFF_SIZE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "numeric_limit")
        self.assertIsNotNone(c["spec_evidence"])

    def test_contradicted_no_limit_vs_cap(self):
        c = self._first(self._scan("不限制文件大小", DIFF_SIZE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")

    def test_contradicted_timeout_60_vs_30(self):
        diff = ("--- a/c.py\n+++ b/c.py\n@@ -1,1 +1,2 @@\n def call():\n"
                "+    resp = client.get(url, timeout=60)\n")
        c = self._first(self._scan("请求超时 30 秒", diff))
        self.assertEqual(c["spec_status"], "CONTRADICTED")

    def test_contradicted_retry_5_vs_3(self):
        diff = ("--- a/r.py\n+++ b/r.py\n@@ -1,1 +1,2 @@\n def fetch():\n"
                "+    resp = client.get(url, max_retries=5)\n")
        c = self._first(self._scan("失败重试 3 次", diff))
        self.assertEqual(c["spec_status"], "CONTRADICTED")

    def test_contradicted_lock_vs_single_thread(self):
        c = self._first(self._scan("单线程即可，无需并发控制", DIFF_LOCK))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "concurrency")

    def test_contradicted_cache_disabled(self):
        c = self._first(self._scan("禁用缓存，每次实时计算", DIFF_CACHE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "caching")

    def test_contradicted_cache_disabled_bare_lru_cache(self):
        # 回归缺陷：需求“禁用缓存” + 裸 @lru_cache -> 必须 CONTRADICTED（修复前返回 0 candidates）
        c = self._first(self._scan("禁用缓存", DIFF_CACHE_BARE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "caching")

    def test_contradicted_must_raise_vs_except_pass(self):
        c = self._first(self._scan("失败必须报错，不得吞异常", DIFF_EXCEPT_PASS))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "error_fallback")

    def test_contradicted_no_pagination_vs_page_size(self):
        c = self._first(self._scan("不分页，一次性返回全部", DIFF_PAGE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "resource_budget")

    def test_contradicted_no_file_write_vs_open_w(self):
        c = self._first(self._scan("不写文件，只在内存中处理", DIFF_OPENW))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "persistence")

    def test_contradicted_fixed_231_vs_ge_232(self):
        c = self._first(self._scan("固定 requests 2.31", DIFF_REQ_CHANGE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "dependency_version")

    def test_contradicted_keep_compatible_vs_delete(self):
        c = self._first(self._scan("保持向后兼容，不删除任何接口", DIFF_SIG_DELETE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")
        self.assertEqual(c["category"], "api_compatibility")

    def test_contradicted_common_negative_wordings(self):
        # 回归：同一反向前提的常见说法不能因含核心词被误判 STATED 而漏报冲突
        cases = [
            ("不需要缓存", DIFF_CACHE_BARE, "caching"),
            ("不得使用缓存", DIFF_CACHE_BARE, "caching"),
            ("无需加锁", DIFF_LOCK, "concurrency"),
            ("不需要鉴权", DIFF_PERM, "security_privacy"),
            ("不要写文件", DIFF_CSV, "persistence"),
            ("不要分页", DIFF_PAGE, "resource_budget"),
            ("不要读环境变量", DIFF_CONFIG, "config_default"),
            ("异常不要吞掉", DIFF_EXCEPT_PASS, "error_fallback"),
        ]
        for req, diff, cat in cases:
            c = self._first(self._scan(req, diff))
            self.assertEqual(c["spec_status"], "CONTRADICTED", req)
            self.assertEqual(c["category"], cat, req)

    def test_contradicted_keep_compatible_vs_signature(self):
        c = self._first(self._scan("保持向后兼容，不改变接口", DIFF_SIG_CHANGE))
        self.assertEqual(c["spec_status"], "CONTRADICTED")


# ===========================================================================
# G. 输出结构与账本
# ===========================================================================

class TestOutputStructure(unittest.TestCase):
    def test_scan_output_keys(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        for key in ("success", "pack_id", "candidates", "open_questions",
                    "summary", "ledger_md", "scan_notes"):
            self.assertIn(key, r)

    def test_candidate_fields(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        c = r["candidates"][0]
        for key in ("id", "category", "assumption", "rule", "file", "hunk_index",
                    "side", "line_no", "anchor", "diff_quote", "spec_status",
                    "spec_evidence", "severity", "question_to_author", "why_candidate"):
            self.assertIn(key, c)
        self.assertTrue(c["id"].startswith("A"))
        self.assertEqual(c["side"], "new")
        self.assertIsInstance(c["line_no"], int)
        self.assertGreaterEqual(c["line_no"], 0)
        # diff_quote 不含 +/- 前缀
        self.assertFalse(c["diff_quote"].startswith("+"))
        self.assertFalse(c["diff_quote"].startswith("-"))

    def test_summary_keys_and_counts(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        s = r["summary"]
        for key in ("signals_detected", "stated_suppressed", "candidates",
                    "unstated", "contradicted", "unresolved", "by_category"):
            self.assertIn(key, s)
        # 10 类 key 全量出现
        for cat in core.CATEGORY_ORDER:
            self.assertIn(cat, s["by_category"])
        self.assertEqual(s["candidates"], len(r["candidates"]))
        self.assertEqual(s["unstated"] + s["contradicted"] + s["unresolved"],
                         s["candidates"])

    def test_open_questions_match_candidates(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        self.assertEqual(r["open_questions"],
                         [c["question_to_author"] for c in r["candidates"]])

    def test_ledger_md_structure(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": DIFF_SIZE}))
        md = r["ledger_md"]
        self.assertIn("零历史假设账本（候选信号，需作者确认）", md)
        self.assertIn(core.LEDGER_FOOTER, md)
        self.assertIn("A1", md)
        self.assertIn("问作者", md)

    def test_ledger_md_empty_note(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "上传大小上限 2 GiB", "diff": DIFF_SIZE}))
        self.assertEqual(len(r["candidates"]), 0)
        self.assertIn(core.LEDGER_EMPTY_NOTE, r["ledger_md"])
        self.assertIn(core.LEDGER_FOOTER, r["ledger_md"])

    def test_no_stated_in_candidates(self):
        # 混合需求：部分声明部分未声明 -> candidates 只含非 STATED
        diff = (DIFF_SIZE + DIFF_LOCK)
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "上传大小上限 2 GiB\n并发安全，使用互斥锁", "diff": diff}))
        for c in r["candidates"]:
            self.assertNotEqual(c["spec_status"], "STATED")
        self.assertEqual(r["summary"]["stated_suppressed"], 2)
        self.assertEqual(len(r["candidates"]), 0)

    def test_spec_evidence_quote_is_substring(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "上传大小上限 1 GiB\n第二行说明", "diff": DIFF_SIZE}))
        ev = r["candidates"][0]["spec_evidence"]
        self.assertIsNotNone(ev)
        self.assertIn(ev["quote"], "上传大小上限 1 GiB\n第二行说明")

    def test_safe_eval_numeric(self):
        self.assertEqual(core.safe_eval_numeric("2 * 1024 ** 3"), 2 * 1024 ** 3)
        self.assertEqual(core.safe_eval_numeric("(1 + 2) * 3"), 9)
        self.assertIsNone(core.safe_eval_numeric("__import__('os').getcwd()"))
        self.assertIsNone(core.safe_eval_numeric("foo()"))
        self.assertIsNone(core.safe_eval_numeric("x + 1"))

    def test_pack_via_tool2_matches_tool1(self):
        t1 = FreshEyesPackTool()
        r1 = run(t1.invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        r2 = run(AssumptionSignalScanTool().invoke({"pack": r1["pack"]}))
        self.assertTrue(r2["success"])
        self.assertEqual(r2["pack_id"], r1["pack_id"])

    def test_tool2_extra_pack_fields_ignored(self):
        t1 = FreshEyesPackTool()
        r1 = run(t1.invoke({"requirement": "需求", "diff": DIFF_SIZE}))
        dirty = dict(r1["pack"])
        dirty["history"] = "LEAK"
        dirty["materials"] = dict(r1["pack"]["materials"])
        dirty["materials"]["history"] = "LEAK2"
        # materials 多了 history 字段：重算 hash 会不一致 -> 应报错而非静默使用
        r = run(AssumptionSignalScanTool().invoke({"pack": dirty}))
        self.assertFalse(r["success"])


# ===========================================================================
# H. Rail 行为
# ===========================================================================

class TestRailBehavior(unittest.TestCase):
    def _run(self, content, extra=None, strict=True):
        rail = FreshEyesAssumptionRail(strict=strict)
        ctx = FakeCtx(content, extra)
        run(rail.after_model_call(ctx))
        return rail, ctx

    def test_block_lgtm_with_diff_no_ledger(self):
        rail, ctx = self._run("代码审查结果：LGTM\n```diff\n--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,2 @@\ndef f():\n+    pass\n```")
        self.assertEqual(rail.last_audit["status"], "BLOCKED_MISSING_LEDGER")
        self.assertEqual(len(ctx.force_calls), 1)
        p = ctx.force_calls[0]
        self.assertEqual(p["reason"], "missing_assumption_ledger")
        self.assertEqual(p["result_type"], "answer")
        self.assertTrue(p["fresh_eyes_blocked"])
        self.assertIn("假设清单", p["output"])
        self.assertIn("required_action", p)

    def test_block_review_context_no_diff(self):
        rail, ctx = self._run("评审结论：LGTM")
        self.assertEqual(rail.last_audit["status"], "BLOCKED_MISSING_LEDGER")
        self.assertEqual(len(ctx.force_calls), 1)

    def test_ledger_title_passes(self):
        rail, ctx = self._run("审查结论：LGTM\n### 假设清单\n- A1 某假设")
        self.assertEqual(rail.last_audit["status"], "LEDGER_PRESENT")
        self.assertEqual(ctx.force_calls, [])
        self.assertFalse(ctx.extra["fresh_eyes_assumption_audit"]["blocked"])

    def test_no_assumption_declaration_passes(self):
        rail, ctx = self._run("review：可以合并。经核对未发现未声明假设。")
        self.assertEqual(rail.last_audit["status"], "LEDGER_PRESENT")
        self.assertEqual(ctx.force_calls, [])

    def test_english_no_assumptions_passes(self):
        rail, ctx = self._run("PR review: approved. No unstated assumptions found.")
        self.assertEqual(rail.last_audit["status"], "LEDGER_PRESENT")
        self.assertEqual(ctx.force_calls, [])

    def test_ctx_extra_ledger_passes(self):
        rail, ctx = self._run("PR 审查通过，建议合并", {"fresh_eyes_ledger": [{"id": "A1"}]})
        self.assertEqual(rail.last_audit["status"], "LEDGER_PRESENT")
        self.assertEqual(ctx.force_calls, [])

    def test_fresh_eyes_ledger_marker_passes(self):
        rail, ctx = self._run("审查通过，可以合并\nFRESH_EYES_LEDGER: none")
        self.assertEqual(rail.last_audit["status"], "LEDGER_PRESENT")
        self.assertEqual(ctx.force_calls, [])

    def test_no_approval_no_block(self):
        rail, ctx = self._run("代码审查：建议补充测试")
        self.assertEqual(rail.last_audit["status"], "SKIPPED_NO_APPROVAL")
        self.assertEqual(ctx.force_calls, [])

    def test_no_review_context_no_block(self):
        rail, ctx = self._run("今天没有问题")
        self.assertIsNone(rail.last_audit)
        self.assertEqual(ctx.force_calls, [])

    def test_question_form_not_approval(self):
        rail, ctx = self._run("代码审查：可以合并吗？")
        self.assertEqual(rail.last_audit["status"], "SKIPPED_NO_APPROVAL")
        self.assertEqual(ctx.force_calls, [])

    def test_conditional_not_approval(self):
        rail, ctx = self._run("代码审查：如果没有问题就可以合并")
        self.assertEqual(rail.last_audit["status"], "SKIPPED_NO_APPROVAL")
        self.assertEqual(ctx.force_calls, [])

    def test_negation_question_not_approval(self):
        rail, ctx = self._run("审查：这个改动没有问题吗？")
        self.assertEqual(rail.last_audit["status"], "SKIPPED_NO_APPROVAL")
        self.assertEqual(ctx.force_calls, [])

    def test_strict_off_no_block_but_records(self):
        rail, ctx = self._run("评审结论：LGTM", strict=False)
        self.assertEqual(rail.last_audit["status"], "LEDGER_MISSING_STRICT_OFF")
        self.assertEqual(ctx.force_calls, [])
        self.assertFalse(ctx.extra["fresh_eyes_assumption_audit"]["blocked"])

    def test_empty_content_no_block(self):
        rail, ctx = self._run("")
        self.assertIsNone(rail.last_audit)
        self.assertEqual(ctx.force_calls, [])

    def test_tool_calls_only_no_block(self):
        rail = FreshEyesAssumptionRail()
        ctx = FakeCtx("")
        ctx.inputs.response.content = None  # 仅 tool_calls 场景
        run(rail.after_model_call(ctx))
        self.assertIsNone(rail.last_audit)
        self.assertEqual(ctx.force_calls, [])

    def test_custom_fallback_message(self):
        rail = FreshEyesAssumptionRail(fallback_message="自定义兜底文案")
        ctx = FakeCtx("评审结论：LGTM")
        run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls[0]["output"], "自定义兜底文案")

    def test_exception_strict_fail_closed(self):
        rail = FreshEyesAssumptionRail(strict=True)
        ctx = BoomCtx()
        run(rail.after_model_call(ctx))
        self.assertEqual(rail.last_audit["status"], "ERROR")
        self.assertEqual(len(ctx.force_calls), 1)
        self.assertEqual(ctx.force_calls[0]["reason"], "audit_error")

    def test_exception_strict_off_no_block(self):
        rail = FreshEyesAssumptionRail(strict=False)
        ctx = BoomCtx()
        run(rail.after_model_call(ctx))
        self.assertEqual(rail.last_audit["status"], "ERROR")
        self.assertEqual(ctx.force_calls, [])


# ===========================================================================
# H2. 第 1 轮红队审计回归
# ===========================================================================

class TestRound1AuditRegressions(unittest.TestCase):
    """第 1 轮红队发现并确认的缺陷回归。"""

    def test_malformed_hunk_then_file_header_raises(self):
        diff = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,5 +1,5 @@\n ctx\n+add\n"
            "--- a/b.py\n+++ b/b.py\n@@ -1,1 +1,1 @@\n-old\n+new\n"
        )
        with self.assertRaises(ValueError):
            core.parse_unified_diff(diff)

    def test_hunk_code_lines_look_like_file_header_not_misdetected(self):
        diff = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,2 @@\n"
            "--- a/x\n+++ b/x\n ctx\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["new_path"], "a.py")
        self.assertEqual(
            [l["text"] for l in files[0]["hunks"][0]["lines"]],
            ["-- a/x", "++ b/x", "ctx"],
        )

    def test_safe_eval_limits_recursion_and_huge_power(self):
        self.assertIsNone(core.safe_eval_numeric("1+" * 999 + "1"))
        self.assertIsNone(core.safe_eval_numeric("10 ** 10 ** 10"))
        self.assertEqual(core.safe_eval_numeric("2 ** 10"), 1024)

    def test_ascii_term_word_boundary_no_substring_false_suppression(self):
        self.assertFalse(core._term_in_text("lock", "不要 block 主线程"))
        self.assertTrue(core._term_in_text("lock", "with lock:"))
        self.assertFalse(core._term_in_text("auth", "author = 'me'"))
        self.assertNotIn("块", core._BUDGET_STATED)

    def test_max_page_size_detected_as_resource_budget(self):
        diff = "--- a/pager.py\n+++ b/pager.py\n@@ -0,0 +1,1 @@\n+MAX_PAGE_SIZE = 5000\n"
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": diff}))
        cats = [(c["category"], c["spec_status"]) for c in r["candidates"]]
        self.assertIn(("resource_budget", "UNSTATED"), cats)
        quote = [c["diff_quote"] for c in r["candidates"] if c["category"] == "resource_budget"][0]
        self.assertIn("MAX_PAGE_SIZE", quote)

    def test_inline_comment_not_scanned_for_detectors(self):
        r1 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传",
             "diff": "--- a/run.py\n+++ b/run.py\n@@ -0,0 +1,1 @@\n+    run()  # timeout=30\n"}))
        self.assertFalse(any(c["category"] == "numeric_limit" for c in r1["candidates"]))
        r2 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传",
             "diff": "--- a/cache.py\n+++ b/cache.py\n@@ -0,0 +1,1 @@\n+x = 1  # @lru_cache\n"}))
        self.assertFalse(any(c["category"] == "caching" for c in r2["candidates"]))
        self.assertEqual(core._strip_inline_comment('x = 1  # @lru_cache'), "x = 1")

    def test_except_log_then_return_none_detected(self):
        diff = (
            "--- a/task.py\n+++ b/task.py\n@@ -0,0 +1,6 @@\n"
            "+def f():\n+    try:\n+        return do()\n"
            "+    except Exception:\n+        log.error('boom')\n+        return None\n"
        )
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "任务失败时把错误抛给上层处理", "diff": diff}))
        cats = [c["category"] for c in r["candidates"]]
        self.assertIn("error_fallback", cats)

    def test_config_default_not_grabbed_from_outside_call(self):
        info = core._detect_config_default('print(config.get("delay"), "x")')[0]
        self.assertIsNone(info["default"])
        info2 = core._detect_config_default('timeout = config.get("timeout", "")')[0]
        self.assertEqual(info2["default"], "")
        self.assertIn("''", info2["assumption"])

    def test_time_unit_ms_matches_seconds_numeric(self):
        diff = (
            "--- a/client.py\n+++ b/client.py\n@@ -0,0 +1,2 @@\n"
            "+def fetch():\n+    return call(timeout=0.5)\n"
        )
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "请求超时为 500ms", "diff": diff}))
        self.assertGreaterEqual(r["summary"]["stated_suppressed"], 1)
        self.assertFalse(any(c["category"] == "numeric_limit" for c in r["candidates"]))


# ===========================================================================
# H3. 第 2 轮红队审计回归
# ===========================================================================

class TestRound2AuditRegressions(unittest.TestCase):
    """第 2 轮红队发现并确认的缺陷回归。"""

    @staticmethod
    def _diff(body: str, path: str = "x.py") -> str:
        n = body.count("\n")
        return f"--- a/{path}\n+++ b/{path}\n@@ -0,0 +1,{n} @@\n" + body

    def _scan(self, req: str, body: str):
        return run(AssumptionSignalScanTool().invoke(
            {"requirement": req, "diff": self._diff(body)}))

    def test_english_negated_cache_requirement_is_contradicted(self):
        r = self._scan("Do not use cache for user data",
                       "+@lru_cache(maxsize=128)\n+def load():\n+    pass\n")
        cands = [(c["category"], c["spec_status"]) for c in r["candidates"]]
        self.assertIn(("caching", "CONTRADICTED"), cands)
        self.assertEqual(r["summary"]["stated_suppressed"], 0)

    def test_english_negated_compat_requirement_not_contradicted(self):
        diff = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,1 @@\n"
            "-def parse(a):\n+def parse(a, b):\n"
        )
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "not backward compatible; change signature", "diff": diff}))
        self.assertFalse(any(c["category"] == "api_compatibility" for c in r["candidates"]))
        self.assertGreaterEqual(r["summary"]["stated_suppressed"], 1)

    def test_const_name_requires_underscore_token_boundary(self):
        for line in ("MAXIMIZE_FLAG = True", "MINOR_VERSION = 2", "DEPTHEST_NAME = 'a'"):
            r = self._scan("支持大文件上传", f"+{line}\n")
            self.assertEqual(r["candidates"], [], line)

    def test_connection_timeout_routed_to_numeric_limit(self):
        r = self._scan("支持大文件上传", "+CONNECTION_TIMEOUT = 30\n")
        cats = [(c["category"], c["spec_status"]) for c in r["candidates"]]
        self.assertEqual(cats, [("numeric_limit", "UNSTATED")])

    def test_config_defaults_bound_to_own_key_and_nonstring(self):
        info = core._detect_config_default('x = os.getenv("A") or os.getenv("B", "fallback")')[0]
        self.assertIsNone(info["default"])
        self.assertEqual(info["defaults"], {"B": "fallback"})
        self.assertIn("B 默认值 'fallback'", info["assumption"])
        self.assertNotIn("A 默认值", info["assumption"])
        for line, expect in (('n = os.getenv("N", 30)', "30"),
                             ('os.environ.get("X", True)', "True")):
            info2 = core._detect_config_default(line)[0]
            self.assertEqual(info2["default"], expect, line)
        info3 = core._detect_config_default('v = os.environ["K"]')[0]
        self.assertEqual(info3["defaults"], {})
        self.assertNotIn("默认值", info3["assumption"])

    def test_trailing_header_like_code_pair_before_next_hunk(self):
        # 预算恰剩 1/1 时遇到明确文件头对且后面是 @@：按“前 hunk 截断/畸形”报错，
        # 不把新文件头吞成正文（否则新增文件路径会挂到旧文件上绕过 allowed_paths）。
        diff = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,1 @@\n"
            "--- a/old\n+++ b/new\n"
            "@@ -10,1 +10,2 @@\n ctx\n+x\n"
        )
        with self.assertRaises(ValueError):
            core.parse_unified_diff(diff)

    def test_numeric_unit_lowercase_and_normalization(self):
        r = self._scan("限制 2 GB", "+max_size = 2 gb\n")
        self.assertEqual(r["summary"]["stated_suppressed"], 1)
        self.assertEqual(r["candidates"], [])
        r2 = self._scan("超时 500ms", "+timeout_ms = 500 ms\n")
        self.assertEqual(r2["summary"]["stated_suppressed"], 1)
        r3 = self._scan("限制 2 GB", "+x = 500 ms\n")
        self.assertEqual([(c["category"], c["spec_status"]) for c in r3["candidates"]],
                         [("numeric_limit", "UNSTATED")])
        r4 = self._scan("等待 5 分钟", "+wait = 5 min\n")
        self.assertEqual(r4["summary"]["stated_suppressed"], 1)

    def test_git_quoted_octal_path_decoded(self):
        diff = (
            r'--- "a/caf\303\251.py"' + "\n"
            r'+++ "b/caf\303\251.py"' + "\n"
            "@@ -0,0 +1,1 @@\n+@lru_cache()\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0]["new_path"], "café.py")
        self.assertEqual(core._strip_path_prefix(r'"b/\344\270\255.py"' + "\t2024"), "中.py")


# ===========================================================================
# H4. 第 2 轮红队（含独立子代理）回归
# ===========================================================================

class TestRound2AgentRegressions(unittest.TestCase):
    @staticmethod
    def _diff(path, body):
        return f"--- a/{path}\n+++ b/{path}\n@@ -0,0 +1,{body.count(chr(10))} @@\n" + body

    def _scan(self, req, body, path="p.py"):
        return run(AssumptionSignalScanTool().invoke(
            {"requirement": req, "diff": self._diff(path, body)}))

    def test_api_compat_negation_misread_fixed(self):
        diff_del = "--- a/p.py\n+++ b/p.py\n@@ -0,0 +1,1 @@\n-def legacy_api(x):\n"
        # 删除旧接口但 hunk 计数为 +0/-1 不合法，改用 -1,1 +0,0
        diff_del = "--- a/p.py\n+++ b/p.py\n@@ -1,1 +0,0 @@\n-def legacy_api(x):\n"
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "保留旧接口，不得删除旧接口。", "diff": diff_del}))
        cands = [(c["category"], c["spec_status"]) for c in r["candidates"]]
        self.assertIn(("api_compatibility", "CONTRADICTED"), cands)
        diff_sig = "--- a/p.py\n+++ b/p.py\n@@ -1,1 +1,1 @@\n-def parse(a):\n+def parse(a, b):\n"
        r2 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "本次不修改接口，只重构内部实现。", "diff": diff_sig}))
        self.assertIn(("api_compatibility", "CONTRADICTED"),
                      [(c["category"], c["spec_status"]) for c in r2["candidates"]])

    def test_multiline_signature_change_detected(self):
        diff = ("--- a/p.py\n+++ b/p.py\n@@ -1,4 +1,4 @@\n def parse(\n     text,\n"
                "-    page=1,\n+    page=2,\n ):\n")
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "保持兼容。", "diff": diff}))
        self.assertIn(("api_compatibility", "CONTRADICTED"),
                      [(c["category"], c["spec_status"]) for c in r["candidates"]])

    def test_malformed_diff_tool_returns_error_dict(self):
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "实现功能", "diff": "some notes\n+ stray added line\n"}))
        self.assertFalse(r["success"])
        self.assertIn("malformed", r["error"])
        r2 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "实现功能",
             "diff": "--- a/a.py\n+++ b/a.py\n@@ -1,5 +1,5 @@\n ctx\n+add\n"
                     "--- a/b.py\n+++ b/b.py\n@@ -1,1 +1,1 @@\n-old\n+new\n"}))
        self.assertFalse(r2["success"])

    def test_config_default_stated_requires_config_concept_and_key(self):
        r = self._scan("Add cache support for reads.",
                       '+CACHE_TTL = int(os.getenv("CACHE_TTL", "300"))\n')
        self.assertEqual([(c["category"], c["spec_status"]) for c in r["candidates"]],
                         [("config_default", "UNSTATED")])
        r2 = self._scan("修复配置文件解析逻辑。",
                        '+MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))\n')
        self.assertEqual([(c["category"], c["spec_status"]) for c in r2["candidates"]],
                         [("config_default", "UNSTATED")])
        r3 = self._scan("通过环境变量 MAX_RETRIES 配置重试次数。",
                        '+MAX_RETRIES = int(os.getenv("MAX_RETRIES", "3"))\n')
        self.assertEqual(r3["candidates"], [])

    def test_suppressed_line_does_not_occupy_and_side_keys_distinct(self):
        diff_sig = ("--- a/p.py\n+++ b/p.py\n@@ -1,1 +1,1 @@\n"
                    "-def fetch(url, timeout=10):\n+def fetch(url, timeout=30):\n")
        r = run(AssumptionSignalScanTool().invoke(
            {"requirement": "请求超时设为 30 秒。", "diff": diff_sig}))
        self.assertIn(("api_compatibility", "UNSTATED"),
                      [(c["category"], c["spec_status"]) for c in r["candidates"]])
        diff_del = ("--- a/p.py\n+++ b/p.py\n@@ -1,1 +1,1 @@\n"
                    "-def legacy_api(x):\n+timeout = 30\n")
        r2 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "重构 fetch 实现。", "diff": diff_del}))
        cats = sorted(c["category"] for c in r2["candidates"])
        self.assertIn("api_compatibility", cats)
        self.assertIn("numeric_limit", cats)

    def test_numeric_time_units_and_clause_scoped_no_limit(self):
        r = self._scan("请求超时为 30 分钟。", "+return call(timeout=30)\n")
        self.assertEqual([(c["category"], c["spec_status"]) for c in r["candidates"]],
                         [("numeric_limit", "CONTRADICTED")])
        r2 = self._scan("超时时间为 2 小时。", "+TIMEOUT = 7200\n")
        self.assertEqual(r2["candidates"], [])
        self.assertEqual(r2["summary"]["stated_suppressed"], 1)
        r3 = self._scan("查询结果不分页，不限制返回条数。请求超时设为 30 秒。", "+TIMEOUT = 30\n")
        self.assertEqual(r3["candidates"], [])
        self.assertEqual(r3["summary"]["stated_suppressed"], 1)
        r4 = self._scan("上传大小需要有上限。前端 resize 需支持 50 张图。",
                        "+MAX_UPLOAD_SIZE = 2 * 1024 ** 3\n")
        self.assertNotEqual([c["spec_status"] for c in r4["candidates"]], ["CONTRADICTED"])

    def test_negation_scope_does_not_cross_clause(self):
        body = "+@functools.lru_cache(maxsize=128)\n"
        r = self._scan("不要修改接口签名，新增缓存以提升读取性能。", body)
        self.assertEqual(r["candidates"], [])
        self.assertEqual(r["summary"]["stated_suppressed"], 1)
        r2 = self._scan("Do not change the API; add cache for reads.", body)
        self.assertEqual(r2["candidates"], [])
        self.assertEqual(r2["summary"]["stated_suppressed"], 1)

    def test_dependency_versions_multi_manifest(self):
        cases = [
            ("package.json", ' "lodash": "^4.17.20",\n', ' "lodash": "^4.17.21",\n'),
            ("go.mod", "github.com/pkg/errors v0.9.0\n", "github.com/pkg/errors v0.9.1\n"),
            ("Cargo.toml", 'serde = "1.0.100"\n', 'serde = "1.0.200"\n'),
            ("requirements.txt", "requests[security]==2.31.0\n", "requests[security]==2.32.0\n"),
        ]
        for path, old, new in cases:
            diff = f"--- a/{path}\n+++ b/{path}\n@@ -1,1 +1,1 @@\n-{old}+{new}"
            r = run(AssumptionSignalScanTool().invoke(
                {"requirement": "依赖版本保持不变。", "diff": diff}))
            self.assertIn("dependency_version", [c["category"] for c in r["candidates"]], path)

    def test_rail_negated_ledger_blocks(self):
        rail = FreshEyesAssumptionRail(strict=True)
        ctx = FakeCtx("评审通过，但没有假设清单，可以直接合并。")
        run(rail.after_model_call(ctx))
        self.assertEqual(rail.last_audit["status"], "BLOCKED_MISSING_LEDGER")
        self.assertEqual(len(ctx.force_calls), 1)
        rail2 = FreshEyesAssumptionRail(strict=True)
        ctx2 = FakeCtx("review：可以合并。没有未声明假设。")
        run(rail2.after_model_call(ctx2))
        self.assertEqual(rail2.last_audit["status"], "LEDGER_PRESENT")

    def test_comment_lines_in_python_and_ts_ignored(self):
        r = self._scan("支持缓存和重试",
                       "+# if redis cache unavailable, fallback to default\n"
                       "+# else: fallback to default\n")
        self.assertEqual(r["candidates"], [])
        diff_ts = ("--- a/a.ts\n+++ b/a.ts\n@@ -0,0 +1,1 @@\n"
                   "+const t = 1; // timeout=30 @lru_cache\n")
        r2 = run(AssumptionSignalScanTool().invoke(
            {"requirement": "支持大文件上传", "diff": diff_ts}))
        self.assertEqual(r2["candidates"], [])

    def test_pack_validate_limits_on_untrusted_pack(self):
        from fresh_eyes_pack import FreshEyesPackTool
        pack_out = run(FreshEyesPackTool().invoke(
            {"requirement": "需求", "diff": self._diff("a.py", "+x = 1\n")}))
        pack = pack_out["pack"]
        pack["materials"]["requirement"] = "超" * 200_001
        pack["pack_hash"] = core.compute_pack_hash(pack["materials"])
        r = run(AssumptionSignalScanTool().invoke({"pack": pack}))
        self.assertFalse(r["success"])


# ===========================================================================
# I. 无网络 / 无副作用
# ===========================================================================

class TestNoNetwork(unittest.TestCase):
    def test_no_socket_during_scan(self):
        import socket

        # 先显式建立事件循环（socketpair 等本地 IPC 在循环建立时完成），
        # 之后才上连接级护栏：任何对外 connect/sendto 都会触发断言。
        loop = asyncio.new_event_loop()
        try:
            real_connect = socket.socket.connect
            real_sendto = socket.socket.sendto

            def _guard(*a, **kw):
                raise AssertionError("network access attempted during scan")

            socket.socket.connect = _guard  # type: ignore[method-assign]
            socket.socket.sendto = _guard  # type: ignore[method-assign]
            try:
                async def _all():
                    r = await AssumptionSignalScanTool().invoke(
                        {"requirement": "支持大文件上传", "diff": DIFF_SIZE})
                    r2 = await FreshEyesPackTool().invoke(
                        {"requirement": "需求", "diff": DIFF_SIZE})
                    r3 = await AssumptionSignalScanTool().invoke(
                        {"requirement": "支持大文件上传", "diff": DIFF_SIZE, "constraints": "c"})
                    return r, r2, r3
                results = loop.run_until_complete(_all())
            finally:
                socket.socket.connect = real_connect  # type: ignore[method-assign]
                socket.socket.sendto = real_sendto  # type: ignore[method-assign]
            for r in results:
                self.assertTrue(r["success"])
        finally:
            loop.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)