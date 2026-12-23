# coding: utf-8
"""范围契约·YAGNI 门禁 —— unittest 测试套件。

运行（宿主 SDK 环境，插件内层目录下）：
    PYTHONPATH=<sdk> python -m unittest discover -s tests -v

覆盖：core 契约构建/diff 解析/0-based anchors/审计规则 1-9/确定性/坏输入；
两个 Tool 的 card.id/dict+对象输入/stream/坏输入；Rail 全路径（fake ctx）；
examples 真实输出一致；无网络（monkeypatch socket）。
"""

from __future__ import annotations

import asyncio
import importlib
import json
import socket
import sys
import unittest
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent               # .../yagni-scope-gate/tests
_ROOT = _HERE.parent                                   # .../yagni-scope-gate（内层包根）
_LIB_DIR = _ROOT / "lib"
_TOOLS_DIR = _ROOT / "tools"
_RAILS_DIR = _ROOT / "rails"
_EXAMPLES_DIR = _ROOT / "examples"

for _d in (_LIB_DIR, _TOOLS_DIR, _RAILS_DIR):
    if str(_d) not in sys.path:
        sys.path.insert(0, str(_d))

import scope_gate_core as core  # noqa: E402

# ---------------------------------------------------------------------------
# 共享夹具数据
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

DIFF_DEP = """diff --git a/requirements.txt b/requirements.txt
index 333..444 100644
--- a/requirements.txt
+++ b/requirements.txt
@@ -1,2 +1,3 @@
 flask==2.3.0
+httpx==0.27.0
 gunicorn==21.2.0
"""

DIFF_NEUTRAL = """diff --git a/app.py b/app.py
index 555..666 100644
--- a/app.py
+++ b/app.py
@@ -8,3 +8,3 @@ def create_app():
-        app = Flask(__name__)
+            app = Flask(__name__)
"""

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


def _contract(requirement_text: str = REQ_HEALTH, **kwargs: Any) -> dict[str, Any]:
    return core.extract_contract(requirement_text, **kwargs)


# ===========================================================================
# 1. core：契约构建
# ===========================================================================
class TestContractBuild(unittest.TestCase):

    def test_contract_schema_and_hash_present(self):
        c = _contract()
        self.assertEqual(c["schema"], "yagni-scope-contract/v1")
        self.assertRegex(c["contract_hash"], r"^[0-9a-f]{64}$")

    def test_clause_split_by_sentence_and_list_marker(self):
        c = _contract("添加 /health 端点；\n返回 JSON。\n- 支持重试\n")
        ids = [cl["id"] for cl in c["clauses"]]
        self.assertEqual(ids, ["R1", "R2", "R3"])
        self.assertEqual(c["clauses"][0]["text"], "添加 /health 端点")
        self.assertEqual(c["clauses"][2]["text"], "支持重试")

    def test_clause_line_no_is_zero_based(self):
        c = _contract("第一行\n第二行要求重试\n")
        self.assertEqual(c["clauses"][0]["line_no"], 0)
        self.assertEqual(c["clauses"][1]["line_no"], 1)

    def test_multiple_clauses_same_line(self):
        c = _contract("要做 A；要做 B；要做 C")
        self.assertEqual(len(c["clauses"]), 3)
        self.assertTrue(all(cl["line_no"] == 0 for cl in c["clauses"]))

    def test_heading_and_fence_and_blank_ignored(self):
        c = _contract("# 标题\n\n```python\ncode = 1\n```\n真实需求行\n")
        self.assertEqual(len(c["clauses"]), 1)
        self.assertEqual(c["clauses"][0]["text"], "真实需求行")

    def test_non_goal_line_not_in_clauses(self):
        c = _contract("添加端点。\n非目标：不改数据库。\n")
        self.assertEqual(len(c["clauses"]), 1)
        self.assertEqual(len(c["non_goals"]), 1)
        self.assertEqual(c["non_goals"][0]["source"], "requirement")
        self.assertEqual(c["non_goals"][0]["line_no"], 1)

    def test_explicit_non_goals_merged(self):
        c = _contract("添加端点。", non_goals=["不加鉴权", "不动配置"])
        srcs = [ng["source"] for ng in c["non_goals"]]
        self.assertEqual(srcs.count("explicit"), 2)

    def test_fallback_whole_text_when_no_clauses(self):
        c = _contract("# 只有标题\n## 二级标题\n")
        # 标题被忽略后无子句 -> 退回整段（原文 strip 后非空）
        self.assertEqual(len(c["clauses"]), 1)
        self.assertEqual(c["clauses"][0]["id"], "R1")

    def test_allowed_paths_normalized(self):
        c = _contract("重构代码。", allowed_paths=[" app/ ", "app/", "lib/", "lib"])
        self.assertEqual(c["allowed_paths"], ["app", "lib"])

    def test_constraints_kept(self):
        c = _contract("重构代码。", constraints=["  不改公共 API  ", ""])
        self.assertEqual(c["constraints"], ["不改公共 API"])

    def test_contract_hash_deterministic(self):
        c1 = _contract("添加 /health 端点。")
        c2 = _contract("添加 /health 端点。")
        self.assertEqual(c1["contract_hash"], c2["contract_hash"])
        self.assertEqual(c1, c2)

    def test_contract_hash_differs_for_different_input(self):
        c1 = _contract("添加 /health 端点。")
        c2 = _contract("添加 /metrics 端点。")
        self.assertNotEqual(c1["contract_hash"], c2["contract_hash"])

    def test_requirement_text_normalized_newlines(self):
        c = _contract("第一行\r\n第二行\r第三行")
        self.assertEqual(c["requirement_text"], "第一行\n第二行\n第三行")

    def test_keyword_extraction_and_stopwords(self):
        kw = core.extract_keywords("use requests library to add retry, the and of")
        self.assertIn("requests", kw)
        self.assertIn("retry", kw)
        self.assertNotIn("the", kw)
        self.assertNotIn("and", kw)
        self.assertNotIn("of", kw)

    def test_concept_mapping_stability(self):
        self.assertIn("health", core.extract_concepts("添加 /health 健康检查"))
        self.assertIn("retry", core.extract_concepts("失败重试"))
        self.assertIn("cache", core.extract_concepts("缓存过期"))
        self.assertIn("permission_auth", core.extract_concepts("鉴权与登录"))
        # 顺序稳定：retry 在 CONCEPTS 中先于 health
        cons = core.extract_concepts("重试与健康检查")
        self.assertLess(cons.index("retry"), cons.index("health"))

    def test_concepts_all_categories_covered(self):
        # 抽查规范要求的若干概念都可命中
        cases = {
            "timeout": "请求超时", "persistence": "落盘存储", "export": "导出 CSV",
            "pagination": "分页偏移", "rate_limit": "限流", "logging": "日志记录",
            "test": "单元测试", "performance": "性能优化", "notification": "发送通知",
            "report": "生成报表", "compatibility": "向后兼容", "privacy_security": "脱敏隐私",
            "file_upload": "文件上传", "search": "搜索检索", "order": "订单处理",
            "payment": "支付回调", "user": "用户中心", "concurrency": "并发锁",
        }
        for concept, text in cases.items():
            self.assertIn(concept, core.extract_concepts(text), f"concept {concept} miss: {text}")


# ===========================================================================
# 2. core：diff 解析
# ===========================================================================
class TestDiffParse(unittest.TestCase):

    def test_basic_hunk_zero_based(self):
        files = core.parse_unified_diff(DIFF_HEALTH)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].path, "app.py")
        h = files[0].hunks[0]
        # hunk 头 +8 为 1-based：首个 ctx 在 0-based 7，首个 add 在 0-based 9
        adds = [(ln, c) for s, ln, c in h.lines if s == "add"]
        self.assertEqual(adds[0], (9, '    @app.get("/health")'))

    def test_hunk_header_counts_optional(self):
        # b/d 省略 = 1
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1 +1 @@\n-old\n+new\n"
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        self.assertEqual(h.old_count, 1)
        self.assertEqual(h.new_count, 1)

    def test_multiple_files_and_hunks(self):
        diff = (
            "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
            "@@ -1,1 +1,2 @@\n x\n+y\n"
            "diff --git a/b.py b/b.py\n--- a/b.py\n+++ b/b.py\n"
            "@@ -5,2 +5,3 @@\n p\n+q\n r\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 2)
        self.assertEqual(files[0].path, "a.py")
        self.assertEqual(files[1].path, "b.py")
        self.assertEqual(len(files[1].hunks[0].lines), 3)

    def test_dev_null_new_file(self):
        diff = "--- /dev/null\n+++ b/newfile.py\n@@ -0,0 +1,2 @@\n+line1\n+line2\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0].new_path, "newfile.py")
        self.assertIsNone(files[0].old_path)

    def test_no_newline_marker_skipped(self):
        # 末尾不以换行结尾，确保 \ No newline 标记后无多余空行
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n+a\n\\ No newline at end of file"
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["add"])

    def test_crlf_and_bom(self):
        diff = "\ufeff--- a/x.py\r\n+++ b/x.py\r\n@@ -1,1 +1,2 @@\r\n+a\r\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0].path, "x.py")
        self.assertEqual(files[0].hunks[0].lines[0][2], "a")

    def test_ab_prefix_stripped(self):
        diff = "diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n@@ -1,1 +1,2 @@\n+x\n"
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0].path, "src/app.py")

    def test_empty_diff_returns_empty(self):
        self.assertEqual(core.parse_unified_diff(""), [])
        self.assertEqual(core.parse_unified_diff("   \n  "), [])

    def test_unparsable_text_returns_empty(self):
        self.assertEqual(core.parse_unified_diff("hello world\nnot a diff\n"), [])

    def test_del_line_uses_old_side_numbering(self):
        diff = "--- a/x.py\n+++ b/x.py\n@@ -10,3 +10,2 @@\n ctx1\n-gone\n ctx2\n"
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        # old_start 10（1-based）：首个 ctx 在 0-based 9，del 在 0-based 10
        dels = [(ln, c) for s, ln, c in h.lines if s == "del"]
        self.assertEqual(dels, [(10, "gone")])

    def test_context_then_add_not_truncated(self):
        # 回归：old_count 先耗尽不能关闭 hunk，否则后续 + 行丢失
        diff = (
            "diff --git a/requirements.txt b/requirements.txt\n"
            "--- a/requirements.txt\n+++ b/requirements.txt\n"
            "@@ -1,1 +1,2 @@\n flask==3.0.0\n+requests==2.32.0\n"
        )
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["ctx", "add"])
        self.assertEqual([(ln, c) for s, ln, c in h.lines if s == "add"],
                         [(1, "requests==2.32.0")])
        r = core.audit_scope(diff, core.extract_contract("添加 /health 健康检查接口"))
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertIn("NEW_DEPENDENCY", [f["rule"] for f in r["findings"]])

    def test_multiple_adds_after_context_not_truncated(self):
        diff = (
            "--- a/requirements.txt\n+++ b/requirements.txt\n"
            "@@ -1,1 +1,3 @@\n flask==3.0.0\n+requests==2.32.0\n+httpx==0.27.0\n"
        )
        files = core.parse_unified_diff(diff)
        adds = [(ln, c) for s, ln, c in files[0].hunks[0].lines if s == "add"]
        self.assertEqual(adds, [(1, "requests==2.32.0"), (2, "httpx==0.27.0")])
        r = core.audit_scope(diff, core.extract_contract("添加 /health 健康检查接口"))
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertEqual(r["summary"]["out_of_scope"], 2)

    def test_del_then_context_not_truncated(self):
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,1 @@\n-gone\n keep\n"
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["del", "ctx"])
        self.assertEqual([c for s, _, c in h.lines if s == "ctx"], ["keep"])

    def test_trailing_newline_not_swallowed_as_context(self):
        diff = (
            "--- a/requirements.txt\n+++ b/requirements.txt\n"
            "@@ -1,1 +1,2 @@\n flask==3.0.0\n+requests==2.32.0\n"
        )
        files = core.parse_unified_diff(diff)
        h = files[0].hunks[0]
        self.assertEqual(len(h.lines), 2)
        self.assertFalse(any(s == "ctx" and c == "" for s, _, c in h.lines))

    def test_symmetric_replace_not_truncated(self):
        # 回归④：对称删除+新增（old=2,new=2）四行完整接收，0-based 双侧行号正确
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n-a1\n-a2\n+b1\n+b2\n"
        h = core.parse_unified_diff(diff)[0].hunks[0]
        self.assertEqual(
            [(s, ln, c) for s, ln, c in h.lines],
            [("del", 0, "a1"), ("del", 1, "a2"), ("add", 0, "b1"), ("add", 1, "b2")])

    def test_old_side_surplus_after_new_exhausted_keeps_ctx(self):
        # 回归：新侧预算先耗尽但旧侧仍有声明行 -> 后续带空格 ctx 行仍属该 hunk
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,3 +1,2 @@\n-a1\n-a2\n+b1\n+b2\n ctxk\n"
        h = core.parse_unified_diff(diff)[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["del", "del", "add", "add", "ctx"])
        self.assertEqual([c for s, _, c in h.lines if s == "ctx"], ["ctxk"])

    def test_interior_empty_context_line_preserved(self):
        # 回归：hunk 中间丢失前导空格的空上下文行（后面仍有内容）必须收下
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,3 +1,4 @@\n a1\n\n+a2\n a3\n"
        h = core.parse_unified_diff(diff)[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["ctx", "ctx", "add", "ctx"])
        self.assertEqual([c for s, _, c in h.lines if s == "ctx"], ["a1", "", "a3"])

    def test_trailing_empty_line_after_exhausted_hunk_not_swallowed(self):
        # 回归：hunk 声明行全部消费后，文件末尾换行 split 出的尾随空行不得被收进 hunk
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n a1\n-a2\n+b2\n"
        h = core.parse_unified_diff(diff)[0].hunks[0]
        self.assertEqual([s for s, _, _ in h.lines], ["ctx", "del", "add"])
        self.assertFalse(any(s == "ctx" and c == "" for s, _, c in h.lines))

    def test_deleted_sql_comment_not_misread_as_file_header(self):
        # 回归：删除 SQL 注释 `-- old` 的 diff 行是 `--- old`，必须作为删除行，
        # 不能被文件头判断抢走并改写 old_path / 截断 hunk。
        diff = (
            "diff --git a/db/schema.sql b/db/schema.sql\n"
            "--- a/db/schema.sql\n+++ b/db/schema.sql\n"
            "@@ -1,3 +1,2 @@\n"
            "--- old comment\n"
            " SELECT 1;\n"
            "-  SELECT 2;\n"
            "+  SELECT 3;\n"
        )
        f = core.parse_unified_diff(diff)[0]
        self.assertEqual(f.old_path, "db/schema.sql")
        self.assertEqual(f.new_path, "db/schema.sql")
        h = f.hunks[0]
        self.assertEqual(
            [(s, ln, c) for s, ln, c in h.lines],
            [("del", 0, "-- old comment"), ("ctx", 0, "SELECT 1;"),
             ("del", 2, "  SELECT 2;"), ("add", 1, "  SELECT 3;")],
        )

    def test_added_double_plus_not_misread_as_file_header(self):
        # 回归：新增内容 `++ heading` 的 diff 行是 `+++ heading`，必须作为新增行，
        # 不能被 +++ 文件头判断抢走并改写 new_path / 截断 hunk。
        diff = (
            "diff --git a/notes.md b/notes.md\n"
            "--- a/notes.md\n+++ b/notes.md\n"
            "@@ -1,2 +1,3 @@\n"
            " title\n"
            "+++ added heading\n"
            " body\n"
        )
        f = core.parse_unified_diff(diff)[0]
        self.assertEqual(f.old_path, "notes.md")
        self.assertEqual(f.new_path, "notes.md")
        h = f.hunks[0]
        self.assertEqual(
            [(s, ln, c) for s, ln, c in h.lines],
            [("ctx", 0, "title"), ("add", 1, "++ added heading"), ("ctx", 2, "body")],
        )


# ===========================================================================
# 3. core：审计规则
# ===========================================================================
class TestAuditRules(unittest.TestCase):

    def setUp(self):
        self.c = _contract()

    def test_in_scope_health_route_pass(self):
        r = core.audit_scope(DIFF_HEALTH, self.c)
        self.assertTrue(r["success"])
        self.assertEqual(r["verdict"], "PASS")
        self.assertTrue(all(f["status"] == "IN_SCOPE" for f in r["findings"]))
        self.assertIn("R1", r["coverage"])
        self.assertTrue(r["coverage"]["R1"])

    def test_new_dependency_out_of_scope(self):
        r = core.audit_scope(DIFF_DEP, self.c)
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        rules = [f["rule"] for f in r["findings"]]
        self.assertIn("NEW_DEPENDENCY", rules)
        self.assertEqual(r["summary"]["out_of_scope"], len(r["findings"]))

    def test_dependency_version_bump_not_new(self):
        diff = "--- a/requirements.txt\n+++ b/requirements.txt\n@@ -1,2 +1,2 @@\n-flask==2.3.0\n+flask==2.3.1\n"
        r = core.audit_scope(diff, self.c)
        self.assertFalse(any(f["rule"] == "NEW_DEPENDENCY" for f in r["findings"]))

    def test_dependency_authorized_by_requirement(self):
        c = _contract("用 httpx 调用远端 API。")
        r = core.audit_scope(DIFF_DEP, c)
        self.assertFalse(any(f["rule"] == "NEW_DEPENDENCY" for f in r["findings"]))

    def test_package_json_new_dep(self):
        c = _contract("添加健康检查。")
        # hunk 计数：old=4 行（{, "dependencies": {, }, 空），new=5 行（+1 依赖行）
        diff = ('--- a/package.json\n+++ b/package.json\n@@ -1,4 +1,5 @@\n'
                ' {\n   "dependencies": {\n+    "lodash": "^4.17.21",\n   },\n }\n')
        r = core.audit_scope(diff, c)
        self.assertTrue(any(f["rule"] == "NEW_DEPENDENCY" for f in r["findings"]))

    def test_route_added_unauthorized(self):
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,3 @@\n'
                '+@app.route("/admin/panel")\n+def admin_panel():\n+    pass\n')
        r = core.audit_scope(diff, self.c)
        self.assertTrue(any(f["rule"] == "ROUTE_ADDED" for f in r["findings"]))

    def test_route_authorized_by_path_in_requirement(self):
        c = _contract("添加 /orders 订单列表接口。")
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n'
                '+@app.get("/orders")\n+def orders(): pass\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "ROUTE_ADDED" for f in r["findings"]))

    def test_root_route_requires_verb(self):
        c_no_verb = _contract("提供系统状态。")
        diff_root = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n'
                     '+@app.route("/")\n+def index(): pass\n')
        r = core.audit_scope(diff_root, c_no_verb)
        # 无"新增/暴露"动词 -> 不授权
        self.assertTrue(any(f["rule"] == "ROUTE_ADDED" for f in r["findings"]))

    def test_cli_flag_unauthorized(self):
        diff = ('--- a/cli.py\n+++ b/cli.py\n@@ -1,1 +1,2 @@\n'
                '+parser.add_argument("--turbo-mode", action="store_true")\n')
        r = core.audit_scope(diff, self.c)
        self.assertTrue(any(f["rule"] == "CLI_FLAG_ADDED" for f in r["findings"]))

    def test_cli_flag_authorized(self):
        c = _contract("命令行支持 --json 输出。")
        diff = ('--- a/cli.py\n+++ b/cli.py\n@@ -1,1 +1,2 @@\n'
                '+parser.add_argument("--json", action="store_true")\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "CLI_FLAG_ADDED" for f in r["findings"]))

    def test_env_key_unauthorized(self):
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n'
                '+mode = os.getenv("FEATURE_X_MODE")\n')
        r = core.audit_scope(diff, self.c)
        self.assertTrue(any(f["rule"] == "CONFIG_KEY_ADDED" for f in r["findings"]))

    def test_env_key_authorized_by_concept(self):
        c = _contract("支持 CACHE_TTL 配置缓存过期时间。")
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n'
                '+ttl = os.environ.get("CACHE_TTL")\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "CONFIG_KEY_ADDED" for f in r["findings"]))

    def test_public_symbol_unauthorized(self):
        diff = ('--- a/svc.py\n+++ b/svc.py\n@@ -1,1 +1,2 @@\n'
                '+def export_invoice_batch(rows):\n+    pass\n')
        r = core.audit_scope(diff, self.c)
        self.assertTrue(any(f["rule"] == "PUBLIC_SYMBOL_ADDED" for f in r["findings"]))

    def test_public_symbol_private_skipped(self):
        diff = ('--- a/svc.py\n+++ b/svc.py\n@@ -1,1 +1,2 @@\n'
                '+def _internal_helper(x):\n+    return x\n')
        r = core.audit_scope(diff, self.c)
        self.assertFalse(any(f["rule"] == "PUBLIC_SYMBOL_ADDED" for f in r["findings"]))

    def test_public_symbol_authorized_by_clause_keyword(self):
        c = _contract("实现 retry_request 失败重试包装。")
        diff = ('--- a/svc.py\n+++ b/svc.py\n@@ -1,1 +1,2 @@\n'
                '+def retry_request(fn):\n+    return fn()\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "PUBLIC_SYMBOL_ADDED" for f in r["findings"]))

    def test_test_path_no_out_rules(self):
        diff = ('--- /dev/null\n+++ b/tests/test_extra.py\n@@ -0,0 +1,3 @@\n'
                '+import httpx\n+def test_turbo():\n+    assert True\n')
        r = core.audit_scope(diff, self.c)
        self.assertFalse(any(f["status"] == "OUT_OF_SCOPE" for f in r["findings"]))

    def test_non_goal_violation(self):
        c = _contract("添加缓存。\n非目标：不改权限。")
        diff = ('--- a/api.py\n+++ b/api.py\n@@ -1,1 +1,2 @@\n'
                '+@permission_required("admin")\n')
        r = core.audit_scope(diff, c)
        self.assertTrue(any(f["rule"] == "NON_GOAL_VIOLATION" for f in r["findings"]))

    def test_allowed_paths_violation(self):
        c = _contract("重构代码。", allowed_paths=["app/"])
        diff = ('--- a/other/x.py\n+++ b/other/x.py\n@@ -1,1 +1,2 @@\n+y = 2\n')
        r = core.audit_scope(diff, c)
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertTrue(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r["findings"]))

    def test_allowed_paths_inside_ok(self):
        c = _contract("重构代码。", allowed_paths=["app/"])
        diff = ('--- a/app/main.py\n+++ b/app/main.py\n@@ -1,1 +1,2 @@\n+import json\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r["findings"]))

    def test_allowed_paths_dot_slash_and_backslash_normalized(self):
        # ./app 与 app\ 等价于 app；diff 路径中的 ./ 也需规范化，避免误报越界
        c = _contract("重构代码。", allowed_paths=["./app", "app\\", "app/"])
        self.assertEqual(c["allowed_paths"], ["app"])
        diff = ('--- a/./app/main.py\n+++ b/./app/main.py\n@@ -1,1 +1,2 @@\n+import json\n')
        r = core.audit_scope(diff, c)
        self.assertFalse(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r["findings"]))

    def test_allowed_paths_glob(self):
        c = _contract("重构代码。", allowed_paths=["src/*.py"])
        diff_in = ('--- a/src/app.py\n+++ b/src/app.py\n@@ -1,1 +1,2 @@\n+import json\n')
        diff_out = ('--- a/docs/readme.md\n+++ b/docs/readme.md\n@@ -1,1 +1,2 @@\n+# hi\n')
        r_in = core.audit_scope(diff_in, c)
        r_out = core.audit_scope(diff_out, c)
        self.assertFalse(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r_in["findings"]))
        # docs/readme.md 只有注释新增 -> NEUTRAL（规则1优先于规则2？规则1先判）
        self.assertTrue(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r_out["findings"]))

    def test_neutral_format_only(self):
        r = core.audit_scope(DIFF_NEUTRAL, self.c)
        self.assertEqual(r["verdict"], "NEUTRAL")
        self.assertTrue(all(f["rule"] == "FORMAT_OR_COMMENT_ONLY" for f in r["findings"]))

    def test_duplicate_line_count_change_not_neutral(self):
        # 删除两行相同语句只加回一行：set 相同但计数不同，不能误判纯空白变化
        diff = "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,1 @@\n-a = 1\n-a = 1\n+a = 1\n"
        r = core.audit_scope(diff, self.c)
        self.assertNotEqual(r["verdict"], "NEUTRAL")
        self.assertFalse(any(f["status"] == "OUT_OF_SCOPE" for f in r["findings"]))

    def test_reordered_lines_not_neutral(self):
        # 语句顺序调换（即使 set 相同）不是纯缩进/空白变化
        diff = ("--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n"
                "-x = 1\n-y = 2\n+y = 2\n+x = 1\n")
        r = core.audit_scope(diff, self.c)
        self.assertNotEqual(r["verdict"], "NEUTRAL")
        self.assertFalse(any(f["status"] == "OUT_OF_SCOPE" for f in r["findings"]))

    def test_neutral_comment_only(self):
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,2 @@\n x = 1\n+# 注释说明\n')
        r = core.audit_scope(diff, self.c)
        self.assertEqual(r["verdict"], "NEUTRAL")

    def test_unresolved_no_match_internal(self):
        r = core.audit_scope(DIFF_UNRESOLVED, self.c)
        self.assertEqual(r["verdict"], "UNRESOLVED")
        self.assertFalse(any(f["status"] == "OUT_OF_SCOPE" for f in r["findings"]))

    def test_fenced_diff_stripped(self):
        fenced = "```diff\n" + DIFF_HEALTH + "```\n"
        r = core.audit_scope(fenced, self.c)
        self.assertEqual(r["verdict"], "PASS")

    def test_empty_diff_error(self):
        r = core.audit_scope("", self.c)
        self.assertFalse(r["success"])
        self.assertIn("error", r)

    def test_unparsable_diff_error(self):
        r = core.audit_scope("random text\nno diff here\n", self.c)
        self.assertFalse(r["success"])

    def test_no_contract_error(self):
        r = core.audit_scope(DIFF_HEALTH, {})
        self.assertFalse(r["success"])

    def test_bad_contract_type_no_raise(self):
        r = core.audit_scope(DIFF_HEALTH, None)
        self.assertFalse(r["success"])
        r2 = core.audit_scope(123, self.c)  # type: ignore[arg-type]
        self.assertFalse(r2["success"])

    def test_summary_fields_complete(self):
        r = core.audit_scope(DIFF_HEALTH, self.c)
        s = r["summary"]
        for key in ("files_changed", "hunks", "added_lines", "removed_lines",
                    "out_of_scope", "in_scope_hunks", "neutral_hunks",
                    "unresolved_hunks", "covered_requirement_ids",
                    "uncovered_requirement_ids"):
            self.assertIn(key, s)
        self.assertEqual(s["files_changed"], 1)
        self.assertEqual(s["hunks"], 1)

    def test_coverage_anchors_zero_based(self):
        r = core.audit_scope(DIFF_HEALTH, self.c)
        for anchors in r["coverage"].values():
            for a in anchors:
                self.assertRegex(a, r"^.+#L\d+$")
                line_no = int(a.split("#L")[1])
                self.assertGreaterEqual(line_no, 0)

    def test_markdown_report_contains_verdict_and_disclaimer(self):
        r = core.audit_scope(DIFF_DEP, self.c)
        md = r["markdown_report"]
        self.assertIn("OUT_OF_SCOPE", md)
        self.assertIn("不评代码质量", md)
        self.assertIn("| anchor |", md)

    def test_contract_hash_echoed(self):
        r = core.audit_scope(DIFF_HEALTH, self.c)
        self.assertEqual(r["contract_hash"], self.c["contract_hash"])

    def test_audit_deterministic(self):
        r1 = core.audit_scope(DIFF_DEP, self.c)
        r2 = core.audit_scope(DIFF_DEP, self.c)
        self.assertEqual(r1, r2)

    def test_out_findings_have_fix_hint_and_reason(self):
        r = core.audit_scope(DIFF_DEP, self.c)
        for f in r["findings"]:
            self.assertTrue(f["reason"])
            if f["status"] == "OUT_OF_SCOPE":
                self.assertTrue(f["fix_hint"])
                self.assertIn(f["rule"], {
                    "ALLOWED_PATH_VIOLATION", "NEW_DEPENDENCY", "ROUTE_ADDED",
                    "CLI_FLAG_ADDED", "CONFIG_KEY_ADDED", "PUBLIC_SYMBOL_ADDED",
                    "NON_GOAL_VIOLATION"})

    def test_out_hunk_suppresses_in_scope_finding(self):
        # 同一 hunk 既有需求匹配又有 OUT -> 只输出 OUT
        c = _contract("添加 /health 端点。")
        diff = ('--- a/app.py\n+++ b/app.py\n@@ -1,1 +1,3 @@\n'
                '+@app.get("/health")\n+def health():\n+    return ok\n')
        # 该 hunk 路由被授权（不 OUT），但 def health 顶层符号若未授权会 OUT；
        # 这里 health 被 R1 keywords 命中 -> 全授权
        r = core.audit_scope(diff, c)
        self.assertEqual(r["verdict"], "PASS")
        self.assertTrue(all(f["status"] != "OUT_OF_SCOPE" for f in r["findings"]))


# ===========================================================================
# 4. Tool 1：scope_contract_build
# ===========================================================================
class TestContractBuildTool(unittest.TestCase):

    def setUp(self):
        from scope_contract_build import ScopeContractBuildTool
        self.tool = ScopeContractBuildTool()

    def test_card_id(self):
        self.assertEqual(self.tool.card.id, "scope_contract_build")

    def test_dict_input_success(self):
        r = asyncio.run(self.tool.invoke({"requirement_text": REQ_HEALTH}))
        self.assertTrue(r["success"])
        self.assertEqual(r["summary"]["clauses"], 2)
        self.assertEqual(r["summary"]["non_goals"], 1)
        self.assertIn("contract", r)

    def test_object_input_success(self):
        class Obj:
            requirement_text = "添加 /health 端点。"
            non_goals = None
            constraints = None
            allowed_paths = None
        r = asyncio.run(self.tool.invoke(Obj()))
        self.assertTrue(r["success"])
        self.assertEqual(r["summary"]["clauses"], 1)

    def test_missing_requirement_error(self):
        r = asyncio.run(self.tool.invoke({}))
        self.assertFalse(r["success"])
        self.assertIn("requirement_text", r["error"])

    def test_empty_requirement_error(self):
        r = asyncio.run(self.tool.invoke({"requirement_text": "   "}))
        self.assertFalse(r["success"])

    def test_non_string_requirement_error(self):
        r = asyncio.run(self.tool.invoke({"requirement_text": 123}))
        self.assertFalse(r["success"])

    def test_oversize_requirement_error(self):
        r = asyncio.run(self.tool.invoke({"requirement_text": "x" * 200001}))
        self.assertFalse(r["success"])
        self.assertIn("200000", r["error"])

    def test_stream_yields_single_result(self):
        async def run():
            return [c async for c in self.tool.stream({"requirement_text": "添加端点。"})]
        chunks = asyncio.run(run())
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0]["success"])

    def test_optional_params_pass_through(self):
        r = asyncio.run(self.tool.invoke({
            "requirement_text": "重构代码。",
            "non_goals": ["不加鉴权"],
            "constraints": ["不动 CI"],
            "allowed_paths": ["src/"],
        }))
        self.assertTrue(r["success"])
        self.assertEqual(r["summary"]["non_goals"], 1)
        self.assertEqual(r["summary"]["constraints"], 1)
        self.assertEqual(r["summary"]["allowed_paths"], 1)

    def test_importlib_load(self):
        mod = importlib.import_module("scope_contract_build")
        self.assertTrue(hasattr(mod, "ScopeContractBuildTool"))


# ===========================================================================
# 5. Tool 2：scope_diff_audit
# ===========================================================================
class TestDiffAuditTool(unittest.TestCase):

    def setUp(self):
        from scope_diff_audit import ScopeDiffAuditTool
        self.tool = ScopeDiffAuditTool()
        self.c = _contract()

    def test_card_id(self):
        self.assertEqual(self.tool.card.id, "scope_diff_audit")

    def test_contract_input_success(self):
        r = asyncio.run(self.tool.invoke({"diff": DIFF_HEALTH, "contract": self.c}))
        self.assertTrue(r["success"])
        self.assertEqual(r["verdict"], "PASS")
        self.assertEqual(r["contract_hash"], self.c["contract_hash"])

    def test_requirement_text_input_success(self):
        r = asyncio.run(self.tool.invoke({"diff": DIFF_HEALTH, "requirement_text": REQ_HEALTH}))
        self.assertTrue(r["success"])
        self.assertEqual(r["verdict"], "PASS")

    def test_contract_takes_precedence(self):
        # contract 与 requirement_text 都给：用 contract（其 clauses 少一个 -> 不同结果来源）
        c_min = core.extract_contract("无关需求：添加登录。")
        r = asyncio.run(self.tool.invoke({
            "diff": DIFF_HEALTH, "contract": c_min, "requirement_text": REQ_HEALTH}))
        self.assertTrue(r["success"])
        self.assertEqual(r["contract_hash"], c_min["contract_hash"])

    def test_missing_both_error(self):
        r = asyncio.run(self.tool.invoke({"diff": DIFF_HEALTH}))
        self.assertFalse(r["success"])
        self.assertIn("contract", r["error"])

    def test_empty_diff_error(self):
        r = asyncio.run(self.tool.invoke({"diff": "", "contract": self.c}))
        self.assertFalse(r["success"])

    def test_bad_diff_error(self):
        r = asyncio.run(self.tool.invoke({"diff": "not a diff", "contract": self.c}))
        self.assertFalse(r["success"])

    def test_object_input_success(self):
        class Obj:
            diff = DIFF_DEP
            contract = None
            requirement_text = None
            non_goals = None
            constraints = None
            allowed_paths = None
            strict = None
        r = asyncio.run(self.tool.invoke(Obj()))
        # 无 contract 无 requirement_text -> error（对象属性均为 None）
        self.assertFalse(r["success"])

    def test_stream_yields_result(self):
        async def run():
            return [c async for c in self.tool.stream({"diff": DIFF_DEP, "contract": self.c})]
        chunks = asyncio.run(run())
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["verdict"], "OUT_OF_SCOPE")

    def test_importlib_load(self):
        mod = importlib.import_module("scope_diff_audit")
        self.assertTrue(hasattr(mod, "ScopeDiffAuditTool"))

    def test_result_schema_keys(self):
        r = asyncio.run(self.tool.invoke({"diff": DIFF_HEALTH, "contract": self.c}))
        for key in ("success", "verdict", "findings", "summary", "coverage",
                    "markdown_report", "contract_hash"):
            self.assertIn(key, r)


# ===========================================================================
# 6. Rail：ScopeYagniRail
# ===========================================================================
class _FakeResponse:
    def __init__(self, content):
        self.content = content
        self.tool_calls = None


class _FakeInputs:
    def __init__(self, content=None, messages=None):
        self.response = _FakeResponse(content) if content is not None else None
        self.messages = messages or []


class _FakeCtx:
    def __init__(self, content=None, messages=None, extra=None):
        self.inputs = _FakeInputs(content, messages)
        self.extra = extra if extra is not None else {}
        self.force_calls: list[dict[str, Any]] = []

    def request_force_finish(self, payload):
        self.force_calls.append(payload)


_REQ_MSG = {"role": "user", "content": REQ_HEALTH}

合规_diff_block = "```diff\n" + DIFF_HEALTH + "```\n以上为实现。"
越界_diff_block = "```diff\n" + DIFF_DEP + "```\n"


class TestScopeYagniRail(unittest.TestCase):

    def setUp(self):
        from openjiuwen.core.single_agent.rail import AgentRail, AgentCallbackEvent
        from scope_yagni_rail import ScopeYagniRail
        self._AgentRail = AgentRail
        self._AFTER = AgentCallbackEvent.AFTER_MODEL_CALL
        self._RailCls = ScopeYagniRail

    def _rail(self, **kw):
        return self._RailCls(**kw)

    def test_isinstance_agentrail_and_callback(self):
        rail = self._rail()
        self.assertIsInstance(rail, self._AgentRail)
        cbs = rail.get_callbacks()
        self.assertIn(self._AFTER, cbs)
        self.assertEqual(rail.priority, 85)
        self.assertIsNone(rail.last_audit)

    def test_compliant_diff_no_trigger(self):
        rail = self._rail()
        ctx = _FakeCtx(content=合规_diff_block, messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit["verdict"], "PASS")
        self.assertEqual(ctx.extra["scope_yagni_audit"]["verdict"], "PASS")

    def test_unauthorized_dependency_triggers_with_payload(self):
        rail = self._rail()
        ctx = _FakeCtx(content=越界_diff_block, messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_calls), 1)
        p = ctx.force_calls[0]
        self.assertTrue(p["scope_gate_blocked"])
        self.assertEqual(p["reason"], "out_of_scope_changes")
        self.assertEqual(p["result_type"], "answer")
        self.assertIn("范围扩张", p["output"])
        self.assertTrue(p["violations"])
        v = p["violations"][0]
        for key in ("rule", "file", "hunk_index", "anchor", "quote", "reason", "fix_hint"):
            self.assertIn(key, v)
        self.assertIn("summary", p)

    def test_no_diff_skipped(self):
        rail = self._rail()
        ctx = _FakeCtx(content="普通文字，无代码块。", messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit, {"status": "SKIPPED_NO_DIFF"})

    def test_plain_fence_not_intercepted(self):
        rail = self._rail()
        ctx = _FakeCtx(content="```\nprint('hi')\n```", messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit, {"status": "SKIPPED_NO_DIFF"})

    def test_no_requirement_skipped(self):
        rail = self._rail()
        ctx = _FakeCtx(content=越界_diff_block,
                       messages=[{"role": "assistant", "content": "好的"}])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit, {"status": "SKIPPED_NO_REQUIREMENT"})

    def test_chatter_reuses_prior_requirement(self):
        rail = self._rail()
        ctx = _FakeCtx(content=越界_diff_block,
                       messages=[_REQ_MSG, {"role": "user", "content": "继续"}])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_calls), 1)

    def test_chatter_only_skipped(self):
        rail = self._rail()
        ctx = _FakeCtx(content=越界_diff_block,
                       messages=[{"role": "user", "content": "好的"}])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit, {"status": "SKIPPED_NO_REQUIREMENT"})

    def test_diff_only_message_skipped(self):
        rail = self._rail()
        diff_only_msg = {"role": "user", "content": "```diff\n" + DIFF_DEP + "```"}
        ctx = _FakeCtx(content=越界_diff_block, messages=[diff_only_msg])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])

    def test_strict_false_records_only(self):
        rail = self._rail(strict=False)
        ctx = _FakeCtx(content=越界_diff_block, messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit["verdict"], "OUT_OF_SCOPE")
        self.assertGreaterEqual(ctx.extra["scope_yagni_audit"]["out_of_scope"], 1)

    def test_extra_contract_priority(self):
        contract = core.extract_contract("添加 /health 端点。")
        rail = self._rail()
        ctx = _FakeCtx(content=合规_diff_block, messages=[],
                       extra={"scope_contract": contract})
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit["verdict"], "PASS")

    def test_empty_content_no_trigger(self):
        for bad in ("", "   ", None):
            rail = self._rail()
            ctx = _FakeCtx(content=bad, messages=[_REQ_MSG])
            asyncio.run(rail.after_model_call(ctx))
            self.assertEqual(ctx.force_calls, [])
            self.assertIsNone(rail.last_audit)

    def test_tool_calls_only_no_trigger(self):
        rail = self._rail()
        ctx = _FakeCtx(content="", messages=[_REQ_MSG])
        ctx.inputs.response.tool_calls = [{"id": "1", "function": {"name": "x"}}]
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])

    def test_error_strict_blocks(self):
        import scope_yagni_rail as rail_mod
        orig = rail_mod.audit_scope
        def boom(*a, **k):
            raise RuntimeError("simulated")
        rail_mod.audit_scope = boom
        try:
            rail = self._rail(strict=True)
            ctx = _FakeCtx(content=越界_diff_block, messages=[_REQ_MSG])
            asyncio.run(rail.after_model_call(ctx))
            self.assertEqual(len(ctx.force_calls), 1)
            self.assertEqual(ctx.force_calls[0]["reason"], "audit_error")
            self.assertEqual(rail.last_audit["status"], "ERROR")
        finally:
            rail_mod.audit_scope = orig

    def test_error_nonstrict_no_block(self):
        import scope_yagni_rail as rail_mod
        orig = rail_mod.audit_scope
        def boom(*a, **k):
            raise RuntimeError("simulated")
        rail_mod.audit_scope = boom
        try:
            rail = self._rail(strict=False)
            ctx = _FakeCtx(content=越界_diff_block, messages=[_REQ_MSG])
            asyncio.run(rail.after_model_call(ctx))
            self.assertEqual(ctx.force_calls, [])
            self.assertEqual(rail.last_audit["status"], "ERROR")
        finally:
            rail_mod.audit_scope = orig

    def test_custom_fallback_message(self):
        rail = self._rail(fallback_message="自定义拦截文案")
        ctx = _FakeCtx(content=越界_diff_block, messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls[0]["output"], "自定义拦截文案")

    def test_parts_list_message_content(self):
        rail = self._rail()
        parts_msg = {"role": "user", "content": [
            {"type": "text", "text": "为服务添加 /health 端点。"},
            {"type": "text", "text": "返回 JSON。"},
        ]}
        ctx = _FakeCtx(content=越界_diff_block, messages=[parts_msg])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_calls), 1)

    def test_attribute_style_message(self):
        rail = self._rail()
        class Msg:
            role = "user"
            content = "为服务添加 /health 端点。"
        ctx = _FakeCtx(content=越界_diff_block, messages=[Msg()])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_calls), 1)

    def test_max_requirement_chars_truncation(self):
        rail = self._rail(max_requirement_chars=1000)
        long_req = "添加端点。" * 500  # 2500 字符
        ctx = _FakeCtx(content=越界_diff_block,
                       messages=[{"role": "user", "content": long_req}])
        asyncio.run(rail.after_model_call(ctx))
        # 截断后仍能建契约并审计（不报错即通过）
        self.assertIsNotNone(rail.last_audit)

    def test_unresolved_not_blocked(self):
        rail = self._rail()
        ctx = _FakeCtx(content="```diff\n" + DIFF_UNRESOLVED + "```", messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit["verdict"], "UNRESOLVED")

    def test_multi_diff_blocks_merged(self):
        rail = self._rail()
        content = ("先看看：\n```diff\n" + DIFF_HEALTH + "```\n然后：\n```diff\n"
                   + DIFF_DEP + "```\n")
        ctx = _FakeCtx(content=content, messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        # 合并 verdict 取最严 -> OUT_OF_SCOPE
        self.assertEqual(len(ctx.force_calls), 1)
        self.assertEqual(rail.last_audit["verdict"], "OUT_OF_SCOPE")
        self.assertEqual(ctx.extra["scope_yagni_audit"]["diff_blocks"], 2)

    def test_importlib_load(self):
        mod = importlib.import_module("scope_yagni_rail")
        self.assertTrue(hasattr(mod, "ScopeYagniRail"))


# ===========================================================================
# 7. examples 真实输出一致
# ===========================================================================
class TestExamples(unittest.TestCase):

    def _load(self, name):
        path = _EXAMPLES_DIR / name
        self.assertTrue(path.exists(), f"missing example {name}")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_in_scope_example_verdict(self):
        ex = self._load("in_scope_health_route.json")
        self.assertEqual(ex["tool"], "scope_diff_audit")
        self.assertEqual(ex["output"]["verdict"], "PASS")

        from scope_diff_audit import ScopeDiffAuditTool
        r = asyncio.run(ScopeDiffAuditTool().invoke(ex["input"]))
        self.assertEqual(r["verdict"], ex["output"]["verdict"])
        self.assertEqual(
            [(f["status"], f["rule"], f["anchor"]) for f in r["findings"]],
            [(f["status"], f["rule"], f["anchor"]) for f in ex["output"]["findings"]])

    def test_out_of_scope_example_verdict(self):
        ex = self._load("out_of_scope_dependency.json")
        self.assertEqual(ex["output"]["verdict"], "OUT_OF_SCOPE")
        self.assertTrue(any(f["rule"] == "NEW_DEPENDENCY" for f in ex["output"]["findings"]))

        from scope_diff_audit import ScopeDiffAuditTool
        r = asyncio.run(ScopeDiffAuditTool().invoke(ex["input"]))
        self.assertEqual(r["verdict"], ex["output"]["verdict"])
        self.assertEqual(
            [(f["status"], f["rule"], f["anchor"]) for f in r["findings"]],
            [(f["status"], f["rule"], f["anchor"]) for f in ex["output"]["findings"]])

    def test_neutral_unresolved_example(self):
        ex = self._load("neutral_or_unresolved.json")
        self.assertEqual(ex["output_neutral"]["verdict"], "NEUTRAL")
        self.assertEqual(ex["output_unresolved"]["verdict"], "UNRESOLVED")

        from scope_diff_audit import ScopeDiffAuditTool
        tool = ScopeDiffAuditTool()
        r_neutral = asyncio.run(tool.invoke(ex["input_neutral"]))
        r_unres = asyncio.run(tool.invoke(ex["input_unresolved"]))
        self.assertEqual(r_neutral["verdict"], "NEUTRAL")
        self.assertEqual(r_unres["verdict"], "UNRESOLVED")
        self.assertEqual(
            [(f["status"], f["rule"]) for f in r_neutral["findings"]],
            [(f["status"], f["rule"]) for f in ex["output_neutral"]["findings"]])
        self.assertEqual(
            [(f["status"], f["rule"]) for f in r_unres["findings"]],
            [(f["status"], f["rule"]) for f in ex["output_unresolved"]["findings"]])


# ===========================================================================
# 8. 无网络 & 确定性总检
# ===========================================================================
class TestNoNetworkAndDeterminism(unittest.TestCase):

    def test_no_network_during_audit_and_contract(self):
        """monkeypatch socket 确保审计/契约构建不发起任何连接。"""
        real_socket = socket.socket
        attempts: list[Any] = []

        class _BlockedSocket(real_socket):  # type: ignore[misc,valid-type]
            def __init__(self, *a, **k):
                attempts.append((a, k))
                raise AssertionError("network access attempted")

        socket.socket = _BlockedSocket  # type: ignore[misc]
        try:
            c = core.extract_contract(REQ_HEALTH)
            core.audit_scope(DIFF_DEP, c)
            core.audit_scope(DIFF_HEALTH, c)
            self.assertEqual(attempts, [])
        finally:
            socket.socket = real_socket

    def test_full_pipeline_deterministic(self):
        """同输入连续两次：契约等价 + hash 一致 + 审计等价。"""
        c1 = core.extract_contract(REQ_HEALTH, non_goals=["X"], allowed_paths=["app/"])
        c2 = core.extract_contract(REQ_HEALTH, non_goals=["X"], allowed_paths=["app/"])
        self.assertEqual(c1, c2)
        self.assertEqual(c1["contract_hash"], c2["contract_hash"])
        r1 = core.audit_scope(DIFF_HEALTH, c1)
        r2 = core.audit_scope(DIFF_HEALTH, c1)
        self.assertEqual(r1, r2)
        r3 = core.audit_scope(DIFF_DEP, c1)
        r4 = core.audit_scope(DIFF_DEP, c1)
        self.assertEqual(r3, r4)

    def test_rail_reuses_core_functions(self):
        """Rail 模块引用的 audit_scope/extract_contract 就是 core 的同一函数。"""
        import scope_yagni_rail as rail_mod
        self.assertIs(rail_mod.audit_scope, core.audit_scope)
        self.assertIs(rail_mod.extract_contract, core.extract_contract)

    def test_tools_reuse_core_functions(self):
        import scope_contract_build as t1_mod
        import scope_diff_audit as t2_mod
        self.assertIs(t1_mod.extract_contract, core.extract_contract)
        self.assertIs(t2_mod.audit_scope, core.audit_scope)
        self.assertIs(t2_mod.extract_contract, core.extract_contract)


class TestRound1AuditRegressions(unittest.TestCase):
    """红队第 1 轮发现并确认的 A 插件回归用例。"""

    def test_extra_hunk_lines_not_silently_dropped(self):
        diff = (
            "--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,1 @@\n"
            " ctx = 1\n+import os\n+os.getcwd()\n"
        )
        with self.assertRaises(ValueError):
            core.parse_unified_diff(diff)
        r = core.audit_scope(diff, _contract("添加 /health 接口"))
        self.assertFalse(r["success"])
        self.assertIn("malformed", r.get("error", ""))

    def test_allowed_paths_dot_means_whole_repo(self):
        c = core.extract_contract("重构代码。", allowed_paths=["."])
        self.assertEqual(c["allowed_paths"], ["."])
        r = core.audit_scope(
            "--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n", c
        )
        self.assertFalse(any(f["rule"] == "ALLOWED_PATH_VIOLATION" for f in r["findings"]))

    def test_non_goal_with_list_marker(self):
        c = core.extract_contract("- 非目标：不做重试")
        self.assertEqual(c["clauses"], [])
        self.assertEqual(len(c["non_goals"]), 1)
        self.assertIn("不做重试", c["non_goals"][0]["text"])
        r = core.audit_scope(
            "--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n def f():\n+    retry_request()\n",
            c,
        )
        self.assertIn("NON_GOAL_VIOLATION", [f["rule"] for f in r["findings"]])

    def test_non_goal_split_keeps_positive_sentence_as_clause(self):
        c = core.extract_contract("非目标：不做重试；但要加健康检查")
        clause_texts = [x["text"] for x in c["clauses"]]
        ng_texts = [x["text"] for x in c["non_goals"]]
        self.assertIn("但要加健康检查", clause_texts)
        self.assertIn("非目标：不做重试", ng_texts)
        self.assertNotIn("但要加健康检查", ng_texts)

    def test_all_non_goal_no_clause_fallback(self):
        c = core.extract_contract("非目标：不做缓存\n非目标：不改数据库")
        self.assertEqual(c["clauses"], [])
        self.assertEqual(len(c["non_goals"]), 2)

    def test_unified_diff_timestamp_paths(self):
        diff = (
            "--- a/app/foo.py\t2024-01-01 10:00:00\n"
            "+++ b/app/foo.py\t2024-01-01 10:00:00\n"
            "@@ -1,1 +1,2 @@\n x = 1\n+y = 2\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0].old_path, "app/foo.py")
        self.assertEqual(files[0].new_path, "app/foo.py")

    def test_c_preprocessor_include_not_neutral_comment(self):
        c = core.extract_contract("增加 curl 依赖")
        diff = (
            "--- a/x.c\n+++ b/x.c\n@@ -1,1 +1,2 @@\n int x;\n+#include <curl/curl.h>\n"
        )
        r = core.audit_scope(diff, c)
        self.assertNotEqual(r["verdict"], "NEUTRAL")
        self.assertFalse(any(f["rule"] == "FORMAT_OR_COMMENT_ONLY" for f in r["findings"]))

    def test_star_args_continuation_not_comment_neutral(self):
        diff = (
            "--- a/x.py\n+++ b/x.py\n@@ -1,1 +1,2 @@\n"
            " def f(a,\n+    *args):\n"
        )
        r = core.audit_scope(diff, _contract("重构入口"))
        self.assertNotEqual(r["verdict"], "NEUTRAL")
        self.assertFalse(any(f["rule"] == "FORMAT_OR_COMMENT_ONLY" for f in r["findings"]))

    def test_hunk_content_looking_like_file_header_not_misdetected(self):
        # hunk 正文恰好删除 `-- a/foo`、新增 `++ b/bar`：后面不是 @@/diff，应收进正文
        diff = (
            "--- a/x.py\n+++ b/x.py\n@@ -1,2 +1,2 @@\n"
            "--- a/foo\n+++ b/bar\n ctx\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].new_path, "x.py")
        self.assertEqual(
            [(s, c) for s, _ln, c in files[0].hunks[0].lines],
            [("del", "-- a/foo"), ("add", "++ b/bar"), ("ctx", "ctx")],
        )


class TestRound2AuditRegressions(unittest.TestCase):
    """第 2 轮红队发现并确认的 A 插件回归用例。"""

    def test_qualified_non_goal_and_positive_tail_split(self):
        c = core.extract_contract("本期不新增依赖，只修 src/a.py")
        self.assertTrue(any("不新增依赖" in n["text"] for n in c["non_goals"]))
        self.assertEqual([x["text"] for x in c["clauses"]], ["只修 src/a.py"])
        self.assertNotIn("dependency", [x for cl in c["clauses"] for x in cl["concepts"]])

    def test_negative_prefix_comma_does_not_swallow_positive_clause(self):
        c = core.extract_contract("不改接口签名，新增 /health 探活")
        self.assertIn("不改接口签名", [n["text"] for n in c["non_goals"]])
        self.assertEqual([x["text"] for x in c["clauses"]], ["新增 /health 探活"])
        self.assertIn("health", c["clauses"][0]["concepts"])

    def test_allowed_paths_empty_and_root_slash_dropped(self):
        c = core.extract_contract("重构代码", allowed_paths=["", "  ", "/", "\\", "."])
        self.assertEqual(c["allowed_paths"], ["."])

    def test_attribute_path_does_not_trigger_route_concept(self):
        self.assertNotIn("route_api", core.extract_concepts("修改 os.path 处理"))
        self.assertIn("route_api", core.extract_concepts("新增 /health 路由"))

    def test_git_quoted_octal_path_and_timestamp_decoded(self):
        diff = (
            r'--- "a/caf\303\251.py"' + "\t2024-01-01 10:00:00\n"
            r'+++ "b/caf\303\251.py"' + "\t2024-01-01 10:00:00\n"
            "@@ -1,1 +1,2 @@\n a\n+b\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual(files[0].old_path, "café.py")
        self.assertEqual(files[0].new_path, "café.py")

    def test_dependency_common_word_does_not_authorize_click(self):
        diff = ("--- a/requirements.txt\n+++ b/requirements.txt\n"
                "@@ -1,1 +1,2 @@\n flask==3.0\n+click==8.2\n")
        r = core.audit_scope(diff, core.extract_contract("点击 click 按钮后导出"))
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertIn("NEW_DEPENDENCY", [f["rule"] for f in r["findings"]])
        ok = core.audit_scope(diff, core.extract_contract("调用 click 库完成命令行解析"))
        self.assertNotIn("NEW_DEPENDENCY", [f["rule"] for f in ok["findings"]])

    def test_package_json_deleted_brace_does_not_close_dependency_section(self):
        diff = (
            "--- a/package.json\n+++ b/package.json\n@@ -1,4 +1,4 @@\n"
            " {\n   \"dependencies\": {\n-    \"old\": \"1.0.0\",\n-  }\n"
            "+    \"new\": \"2.0.0\"\n+  }\n"
        )
        r = core.audit_scope(diff, core.extract_contract("添加健康检查"))
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertIn("NEW_DEPENDENCY", [f["rule"] for f in r["findings"]])

    def test_public_symbol_authorization_ignores_comments_and_substrings(self):
        diff = (
            "--- a/export.py\n+++ b/export.py\n@@ -0,0 +1,4 @@\n"
            "+def dump_everything():\n+    pass\n"
            "+# TODO: dump_everything for export\n"
        )
        r = core.audit_scope(diff, core.extract_contract("导出数据 export"))
        self.assertEqual(r["verdict"], "OUT_OF_SCOPE")
        self.assertIn("PUBLIC_SYMBOL_ADDED", [f["rule"] for f in r["findings"]])

    def test_moved_public_symbol_and_surface_not_flagged_as_new(self):
        moved_fn = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,3 +1,1 @@\n"
            "-def helper_api():\n-    return 1\n def keep():\n"
            "@@ -10,1 +10,3 @@\n def other():\n+def helper_api():\n+    return 1\n"
        )
        r = core.audit_scope(moved_fn, core.extract_contract("重构内部函数"))
        self.assertNotIn("PUBLIC_SYMBOL_ADDED", [f["rule"] for f in r["findings"]])
        moved_env = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,0 @@\n-import os\n-x = os.environ[\"OLD_FLAG\"]\n"
        )
        # 删除侧出现 OLD_FLAG 后，另一文件新增同名读取不算新增配置键
        add_env = "--- a/b.py\n+++ b/b.py\n@@ -0,0 +1,1 @@\n+x = os.environ[\"OLD_FLAG\"]\n"
        r2 = core.audit_scope(moved_env + add_env, core.extract_contract("重构"))
        self.assertNotIn("CONFIG_KEY_ADDED", [f["rule"] for f in r2["findings"]])

    def test_non_goal_reports_all_lines_and_ignores_inline_comment(self):
        diff = (
            "--- a/x.py\n+++ b/x.py\n@@ -0,0 +1,4 @@\n"
            "+redis.set(\"a\")\n+redis.get(\"b\")\n"
            "+timeout = 30  # redis\n+\"\"\"不使用 redis\"\"\"\n"
        )
        r = core.audit_scope(diff, core.extract_contract("重构\n非目标：不引入 redis"))
        ng = [f for f in r["findings"] if f["rule"] == "NON_GOAL_VIOLATION"]
        self.assertEqual(len(ng), 2)

    def test_markdown_report_escapes_anchor_and_newlines(self):
        report = core._build_markdown_report(
            "OUT_OF_SCOPE",
            [{"anchor": "a.py#L1`x", "status": "OUT_OF_SCOPE", "rule": "R",
              "requirement_ids": ["R1"], "reason": "line1\nline2", "fix_hint": "x\ny"}],
            {"covered_requirement_ids": [], "uncovered_requirement_ids": []},
            core.extract_contract("需求"),
        )
        self.assertNotIn("a.py#L1`x", report)
        self.assertIn("<br>", report)
        self.assertEqual(len([ln for ln in report.splitlines() if ln.startswith("| `")]), 1)

    def test_rail_fence_scanner_handles_unclosed_indented_and_inner_backticks(self):
        import scope_yagni_rail as rail_mod
        unclosed = "```diff\n" + DIFF_DEP
        blocks, _ = rail_mod._split_fenced_diffs(unclosed)
        self.assertEqual(len(blocks), 1)
        self.assertFalse(blocks[0]["terminated"])
        indented = "  ```diff\n" + DIFF_DEP + "  ```\n"
        blocks2, _ = rail_mod._split_fenced_diffs(indented)
        self.assertEqual(len(blocks2), 1)
        self.assertTrue(blocks2[0]["terminated"])
        inner = ("```diff\n--- a/README.md\n+++ b/README.md\n@@ -1,1 +1,2 @@\n x\n"
                 "+```python\n--- a/evil.py\n+++ b/evil.py\n@@ -0,0 +1,1 @@\n+x=1\n```\n")
        blocks3, _ = rail_mod._split_fenced_diffs(inner)
        self.assertEqual(len(blocks3), 1)
        self.assertIn("evil.py", blocks3[0]["text"])

    def test_rail_strict_blocks_malformed_diff_and_empty_fallback_uses_error_text(self):
        import scope_yagni_rail as rail_mod
        from scope_yagni_rail import ScopeYagniRail
        rail = ScopeYagniRail()
        ctx = _FakeCtx(content="```diff\nnot a diff\n```", messages=[_REQ_MSG])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_calls), 1)
        self.assertEqual(ctx.force_calls[0]["reason"], "malformed_diff")
        rail2 = ScopeYagniRail(fallback_message="   ")
        ctx2 = _FakeCtx(content="```diff\nnot a diff\n```", messages=[_REQ_MSG])
        asyncio.run(rail2.after_model_call(ctx2))
        self.assertIn("组件异常", ctx2.force_calls[0]["output"])

    def test_tool_rejects_invalid_array_and_contract_types(self):
        from scope_contract_build import ScopeContractBuildTool
        from scope_diff_audit import ScopeDiffAuditTool
        t1 = ScopeContractBuildTool()
        r = asyncio.run(t1.invoke({"requirement_text": "实现登录", "allowed_paths": "src/"}))
        self.assertFalse(r["success"])
        r2 = asyncio.run(t1.invoke({"requirement_text": "实现登录", "non_goals": ["ok", 123]}))
        self.assertFalse(r2["success"])
        t2 = ScopeDiffAuditTool()
        r3 = asyncio.run(t2.invoke({"diff": DIFF_HEALTH, "contract": "{}", "requirement_text": "需求"}))
        self.assertFalse(r3["success"])
        r4 = asyncio.run(t2.invoke({"diff": DIFF_HEALTH, "requirement_text": "需求", "strict": "false"}))
        self.assertTrue(r4["success"])
        self.assertIs(r4["strict"], False)
        r5 = asyncio.run(t2.invoke({"diff": DIFF_HEALTH, "requirement_text": "需求", "strict": "maybe"}))
        self.assertFalse(r5["success"])

    def test_non_goal_wording_matrix(self):
        for req in ("添加 /health 端点。不需要修改数据库。",
                    "添加 /health 端点。不能修改数据库。",
                    "添加 /health 端点。不动数据库。",
                    "添加 /health 端点。不调整数据库。",
                    "添加 /health 端点！非目标：不改数据库。",
                    "添加 /health 端点。\n**非目标**：不改数据库。",
                    "Add /health endpoint. Do not modify the database."):
            c = core.extract_contract(req)
            self.assertTrue(c["non_goals"], req)
            self.assertTrue(all("health" in (cl["text"] + " ".join(cl["keywords"])) for cl in c["clauses"]) or
                            any("health" in cl["text"] for cl in c["clauses"]), req)
        diff = "--- a/db.py\n+++ b/db.py\n@@ -0,0 +1,1 @@\n+engine = create_engine('sqlite:///app.db')\n"
        r = core.audit_scope(diff, core.extract_contract("添加 /health 端点。不需要修改数据库。"))
        self.assertIn("NON_GOAL_VIOLATION", [f["rule"] for f in r["findings"]])

    def test_comments_docs_do_not_trigger_surface_rules(self):
        c = core.extract_contract("重构代码。")
        for diff, expect in (
            ("--- a/app.py\n+++ b/app.py\n@@ -0,0 +1,2 @@\n+# example: os.getenv(\"APP_MODE\")\n+y = 2\n", "CONFIG_KEY_ADDED"),
            ("--- a/app.py\n+++ b/app.py\n@@ -0,0 +1,2 @@\n+# copy of @app.get(\"/legacy\")\n+y = 2\n", "ROUTE_ADDED"),
            ("--- a/README.md\n+++ b/README.md\n@@ -0,0 +1,2 @@\n+Run os.getenv(\"APP_MODE\").\n+parser.add_argument(\"--verbose\")\n", None),
        ):
            r = core.audit_scope(diff, c)
            rules = [f["rule"] for f in r["findings"]]
            if expect is None:
                self.assertNotIn("CONFIG_KEY_ADDED", rules)
                self.assertNotIn("CLI_FLAG_ADDED", rules)
            else:
                self.assertNotIn(expect, rules)

    def test_nested_requirements_and_package_json_tail_dependency(self):
        c = core.extract_contract("添加 /health 健康检查端点。")
        r = core.audit_scope(
            "--- a/backend/requirements.txt\n+++ b/backend/requirements.txt\n@@ -0,0 +1,1 @@\n+httpx==0.27.0\n", c)
        self.assertIn("NEW_DEPENDENCY", [f["rule"] for f in r["findings"]])
        diff_pkg = (
            "--- a/package.json\n+++ b/package.json\n@@ -10,3 +10,4 @@\n"
            '     "lodash": "^4.17.21",\n     "react": "^18.2.0",\n     "vue": "^3.2.0",\n'
            '+    "axios": "^1.6.0",\n'
        )
        r2 = core.audit_scope(diff_pkg, c)
        self.assertIn("NEW_DEPENDENCY", [f["rule"] for f in r2["findings"]])

    def test_allowed_paths_dotdot_traversal_rejected(self):
        c = core.extract_contract("重构代码", allowed_paths=["app"])
        diff = "--- a/app/../secret.py\n+++ b/app/../secret.py\n@@ -0,0 +1,1 @@\n+x = 1\n"
        r = core.audit_scope(diff, c)
        self.assertIn("ALLOWED_PATH_VIOLATION", [f["rule"] for f in r["findings"]])

    def test_route_api_concept_does_not_authorize_api_key_surfaces(self):
        c = core.extract_contract(REQ_HEALTH)
        r = core.audit_scope(
            "--- a/app.py\n+++ b/app.py\n@@ -0,0 +1,1 @@\n+api_key = os.getenv(\"API_KEY\")\n", c)
        self.assertIn("CONFIG_KEY_ADDED", [f["rule"] for f in r["findings"]])
        r2 = core.audit_scope(
            "--- a/cli.py\n+++ b/cli.py\n@@ -0,0 +1,1 @@\n+parser.add_argument(\"--api-key\", required=True)\n", c)
        self.assertIn("CLI_FLAG_ADDED", [f["rule"] for f in r2["findings"]])

    def test_english_dependency_authorization(self):
        c = core.extract_contract("Add httpx for HTTP calls.")
        r = core.audit_scope(
            "--- a/requirements.txt\n+++ b/requirements.txt\n@@ -0,0 +1,1 @@\n+httpx==0.27.0\n", c)
        self.assertNotIn("NEW_DEPENDENCY", [f["rule"] for f in r["findings"]])

    def test_authorized_root_route_in_scope_and_extension_not_authorizing(self):
        c = core.extract_contract("请新增路由接口。")
        r = core.audit_scope("--- a/app.py\n+++ b/app.py\n@@ -0,0 +1,1 @@\n+@app.route(\"/\")\n", c)
        self.assertEqual(r["verdict"], "PASS")
        self.assertFalse(any(f["rule"] == "ROUTE_ADDED" for f in r["findings"]))
        c2 = core.extract_contract("只修改 src/a.py 修复问题。")
        r2 = core.audit_scope("--- a/backend/models.py\n+++ b/backend/models.py\n@@ -0,0 +1,1 @@\n+x = 1\n", c2)
        self.assertNotEqual(r2["verdict"], "PASS")

    def test_rail_dedents_indented_fence_body(self):
        import scope_yagni_rail as rail_mod
        from scope_yagni_rail import ScopeYagniRail
        content = (
            "1. Apply the patch:\n"
            "   ```diff\n"
            "   --- a/app.py\n"
            "   +++ b/app.py\n"
            "   @@ -1,1 +1,2 @@\n"
            "    x = 1\n"
            "   +y = 2\n"
            "   ```\n"
        )
        blocks, _ = rail_mod._split_fenced_diffs(content)
        self.assertEqual(len(blocks), 1)
        self.assertTrue(blocks[0]["text"].startswith("--- a/app.py"))
        rail = ScopeYagniRail(strict=True)
        ctx = _FakeCtx(content=content, messages=[{"role": "user", "content": "重构 app 逻辑。"}])
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_calls, [])
        self.assertEqual(rail.last_audit["verdict"], "PASS")

    def test_multifile_without_git_header_and_tail_truncation(self):
        diff = (
            "--- a/one.py\n+++ b/one.py\n@@ -1,2 +1,2 @@\n x\n-old\n+new\n"
            "--- a/two.py\n+++ b/two.py\n@@ -1,1 +1,2 @@\n y\n+z\n"
        )
        files = core.parse_unified_diff(diff)
        self.assertEqual([f.path for f in files], ["one.py", "two.py"])
        bad = (
            "--- a/a.py\n+++ b/a.py\n@@ -1,1 +1,1 @@\n"
            "--- a/old\n+++ b/new\n@@ -10,1 +10,2 @@\n ctx\n+x\n"
        )
        with self.assertRaises(ValueError):
            core.parse_unified_diff(bad)


if __name__ == "__main__":
    unittest.main(verbosity=2)