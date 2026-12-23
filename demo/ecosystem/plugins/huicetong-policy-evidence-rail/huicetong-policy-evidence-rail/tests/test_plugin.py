# coding: utf-8
"""惠策通·政策证据护栏 —— 单元测试（unittest，≥35 断言）。

纯标准库 + 宿主 openjiuwen SDK。覆盖合同全部测试点：
- 三 Tool 的 isinstance/card.id/asyncio.invoke/importlib 动态加载
- Rail 的 AgentRail 子类/get_callbacks/伪造触发 force_finish/正常不触发/tool_calls-only 不触发
- policy_doc_index 解析 F2023-06 → clauses/anchors 0-based/norms 含 100万元/20%/300万元/5000万元
- policy_claim_audit 六检查（锚点/URL/文号/数字/过度承诺/引文）+ 误杀防护 + 自定义 documents
- policy_version_diff 数字/日期变化/added/removed/unchanged/空输入报错
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import unittest
from pathlib import Path
from typing import Any

# ---------------------------------------------------------------------------
# 路径准备：把包根加入 sys.path，并注入 SDK（宿主提供）
# ---------------------------------------------------------------------------
_HERE = Path(__file__).resolve().parent
_PKG_ROOT = _HERE.parent  # huicetong-policy-evidence-rail/
_REPO_ROOT = _PKG_ROOT.parent  # build/huicetong-policy-evidence-rail/
_CORPUS_PATH = _REPO_ROOT.parent.parent.parent / "inputs" / "corpus.json"

# 注入共享核心 lib（相对本文件，不依赖 cwd）
_CORE_DIR = _PKG_ROOT / "lib"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

import policy_evidence_core as core  # noqa: E402

from openjiuwen.core.foundation.tool import Tool  # noqa: E402
from openjiuwen.core.single_agent.rail import AgentRail, AgentCallbackEvent  # noqa: E402


def load_mod(path: Path, name: str):
    """importlib.util.spec_from_file_location 动态加载（验证宿主加载方式可用）。"""
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


_T1 = load_mod(_PKG_ROOT / "tools" / "policy_doc_index.py", "t_policy_doc_index")
_T2 = load_mod(_PKG_ROOT / "tools" / "policy_claim_audit.py", "t_policy_claim_audit")
_T3 = load_mod(_PKG_ROOT / "tools" / "policy_version_diff.py", "t_policy_version_diff")
_R = load_mod(_PKG_ROOT / "rails" / "policy_evidence_rail.py", "t_policy_evidence_rail")


def load_corpus() -> dict:
    if not _CORPUS_PATH.exists():
        # 回退：从包内快照重建（测试环境若无 inputs/）
        snap = json.loads((_PKG_ROOT / "data" / "policy_snapshot.json").read_text(encoding="utf-8"))
        return {k: {"lines": v["lines"], "url": v.get("url"), "num_lines": len(v["lines"])} for k, v in snap.items()}
    return json.loads(_CORPUS_PATH.read_text(encoding="utf-8"))


CORPUS = load_corpus()
F2023_06_TEXT = "\n".join(CORPUS["F2023-06"]["lines"])


# ---------------------------------------------------------------------------
# Fake ctx for Rail tests
# ---------------------------------------------------------------------------
class FakeResponse:
    def __init__(self, content: str, tool_calls: Any = None):
        self.content = content
        self.tool_calls = tool_calls


class FakeInputs:
    def __init__(self, response: Any):
        self.response = response


class FakeCtx:
    def __init__(self, response: Any):
        self.inputs = FakeInputs(response)
        self.extra: dict[str, Any] = {}
        self.force_finish_calls: list[dict[str, Any]] = []

    def request_force_finish(self, result: dict[str, Any]) -> None:
        self.force_finish_calls.append(result)


# ===========================================================================
# 1. 包结构与元数据
# ===========================================================================
class TestPackageStructure(unittest.TestCase):
    def test_manifest_and_plugin_yaml_exist(self):
        self.assertTrue((_PKG_ROOT / "manifest.json").exists())
        self.assertTrue((_REPO_ROOT / "plugin.yaml").exists())

    def test_manifest_id_and_version(self):
        m = json.loads((_PKG_ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(m["id"], "huicetong-policy-evidence-rail")
        self.assertEqual(m["version"], "1.0.1")
        self.assertEqual(m["package_type"], "plugin")

    def test_manifest_components_declared(self):
        m = json.loads((_PKG_ROOT / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(len(m["tools"]), 3)
        self.assertEqual(len(m["rails"]), 1)
        self.assertEqual(len(m["skills"]), 1)
        tool_files = {t["file"] for t in m["tools"]}
        self.assertIn("tools/policy_doc_index.py", tool_files)
        self.assertIn("tools/policy_claim_audit.py", tool_files)
        self.assertIn("tools/policy_version_diff.py", tool_files)

    def test_snapshot_has_9_docs(self):
        snap = json.loads((_PKG_ROOT / "data" / "policy_snapshot.json").read_text(encoding="utf-8"))
        self.assertEqual(len(snap), 9)
        for doc_id, doc in snap.items():
            self.assertIn("lines", doc)
            self.assertIsInstance(doc["lines"], list)

    def test_examples_exist_at_least_3(self):
        ex = list((_PKG_ROOT / "examples").glob("*.json"))
        self.assertGreaterEqual(len(ex), 3)


# ===========================================================================
# 2. 三 Tool：isinstance / card.id / asyncio.invoke / importlib 动态加载
# ===========================================================================
class TestToolBasics(unittest.TestCase):
    def test_tools_are_openjiuwen_tool_subclass(self):
        t1 = _T1.PolicyDocIndexTool()
        t2 = _T2.PolicyClaimAuditTool()
        t3 = _T3.PolicyVersionDiffTool()
        self.assertIsInstance(t1, Tool)
        self.assertIsInstance(t2, Tool)
        self.assertIsInstance(t3, Tool)

    def test_tool_card_ids(self):
        self.assertEqual(_T1.PolicyDocIndexTool().card.id, "policy_doc_index")
        self.assertEqual(_T2.PolicyClaimAuditTool().card.id, "policy_claim_audit")
        self.assertEqual(_T3.PolicyVersionDiffTool().card.id, "policy_version_diff")

    def test_tool_card_names_and_descriptions(self):
        for t, nid in [(_T1.PolicyDocIndexTool(), "policy_doc_index"),
                       (_T2.PolicyClaimAuditTool(), "policy_claim_audit"),
                       (_T3.PolicyVersionDiffTool(), "policy_version_diff")]:
            self.assertEqual(t.card.name, nid)
            self.assertTrue(t.card.description and len(t.card.description) > 10)
            self.assertIn("type", t.card.input_params)

    def test_invoke_is_async_and_returns_dict(self):
        t1 = _T1.PolicyDocIndexTool()
        out = asyncio.run(t1.invoke({"text": F2023_06_TEXT, "doc_id": "F2023-06"}))
        self.assertIsInstance(out, dict)
        self.assertTrue(out["success"])

    def test_importlib_loaded_tools_work(self):
        # 已通过 load_mod 动态加载，再调一次 invoke 确认可用
        t2 = _T2.PolicyClaimAuditTool()
        out = asyncio.run(t2.invoke({"text": "你好"}))
        self.assertIsInstance(out, dict)


# ===========================================================================
# 3. policy_doc_index：F2023-06 解析
# ===========================================================================
class TestDocIndex(unittest.TestCase):
    def setUp(self):
        self.tool = _T1.PolicyDocIndexTool()
        self.out = asyncio.run(self.tool.invoke({"text": F2023_06_TEXT, "doc_id": "F2023-06",
                                                  "source_url": CORPUS["F2023-06"]["url"]}))

    def test_basic_fields(self):
        self.assertEqual(self.out["doc_id"], "F2023-06")
        self.assertEqual(self.out["line_count"], 14)
        self.assertEqual(self.out["line_no_base"], 0)

    def test_doc_meta(self):
        meta = self.out["doc_meta"]
        self.assertEqual(meta["title"], "关于小微企业和个体工商户所得税优惠政策的公告")
        self.assertEqual(meta["doc_number"], "财政部 税务总局公告2023年第6号")
        self.assertEqual(meta["source_url"], CORPUS["F2023-06"]["url"])
        self.assertTrue(len(meta["dates"]) >= 2)

    def test_clauses_0based_anchors(self):
        clauses = self.out["clauses"]
        self.assertGreaterEqual(len(clauses), 4)
        for c in clauses:
            self.assertGreaterEqual(c["line_start"], 0)
            self.assertGreaterEqual(c["line_end"], c["line_start"])
            self.assertLess(c["line_end"], 14)
            self.assertEqual(c["anchor"], f"F2023-06#L{c['line_start']}")
            self.assertTrue(c["text"])  # 原文精确片段非空

    def test_clause_text_is_verbatim(self):
        # 条款 text 必须是原文行的精确拼接（禁止改写）
        lines = F2023_06_TEXT.split("\n")
        for c in self.out["clauses"]:
            expected = "\n".join(lines[c["line_start"]:c["line_end"] + 1])
            self.assertEqual(c["text"], expected)

    def test_norms_contains_required_tokens(self):
        vals = {n["value"] for n in self.out["norms"]}
        for token in ["100万元", "20%", "300万元", "5000万元", "25%"]:
            self.assertIn(token, vals, f"norms 缺 {token}")

    def test_norms_have_0based_line_and_anchor(self):
        for n in self.out["norms"]:
            self.assertGreaterEqual(n["line_no"], 0)
            self.assertLess(n["line_no"], 14)
            self.assertEqual(n["anchor"], f"F2023-06#L{n['line_no']}")
            self.assertIn(n["type"], {"percentage", "amount", "threshold", "date", "period"})

    def test_norms_threshold_classification(self):
        # “不超过100万元”应为 threshold；纯金额语境为 amount/threshold 均可，但须存在
        types = {n["type"] for n in self.out["norms"]}
        self.assertIn("threshold", types)
        self.assertTrue(any(n["value"] == "100万元" for n in self.out["norms"]))

    def test_empty_text_error(self):
        out = asyncio.run(self.tool.invoke({"text": ""}))
        self.assertFalse(out["success"])
        self.assertIn("error", out)

    def test_non_string_text_error(self):
        out = asyncio.run(self.tool.invoke({"text": 123}))
        self.assertFalse(out["success"])

    def test_too_long_error(self):
        out = asyncio.run(self.tool.invoke({"text": "x" * 200001}))
        self.assertFalse(out["success"])
        self.assertIn("200000", out["error"])

    def test_bom_crlf_handled(self):
        text = "\ufeff标题\r\n文号测试公告2023年第1号\r\n一、内容。"
        out = asyncio.run(self.tool.invoke({"text": text}))
        self.assertTrue(out["success"])
        self.assertEqual(out["line_count"], 3)

    def test_no_clause_marker_warning(self):
        out = asyncio.run(self.tool.invoke({"text": "连续文本无标记第一句。第二句。"}))
        self.assertTrue(out["success"])
        self.assertTrue(any("未检测到条款标记" in w for w in out["warnings"]))


# ===========================================================================
# 4. policy_claim_audit：六检查 + 误杀防护 + 自定义 documents
# ===========================================================================
class TestClaimAudit(unittest.TestCase):
    def setUp(self):
        self.tool = _T2.PolicyClaimAuditTool()

    def _audit(self, text: str, **kw) -> dict:
        return asyncio.run(self.tool.invoke({"text": text, **kw}))

    # -- 4.1 正常引用 PASS --
    def test_normal_citation_pass(self):
        out = self._audit("根据财政部 税务总局公告2023年第6号（F2023-06#L3），小型微利企业年应纳税所得额不超过100万元的部分，减按25%计入应纳税所得额，按20%的税率缴纳企业所得税。")
        self.assertTrue(out["success"])
        self.assertEqual(out["summary"]["overall"], "PASS")
        self.assertEqual(out["summary"]["failed"], 0)

    # -- 4.2 编造阈值 500万元 FAIL --
    def test_fabricated_threshold_fail(self):
        out = self._audit("小型微利企业所得税最高扣除限额为500万元。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertGreater(out["summary"]["failed"], 0)
        # 500万元 不在语料
        found_500 = any("500万元" in c.get("reason", "") for c in out["claims"])
        self.assertTrue(found_500)

    # -- 4.3 编造文号 FAIL --
    def test_fabricated_docno_fail(self):
        out = self._audit("依据国家税务总局公告2024年第99号执行。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "doc_number" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    # -- 4.4 伪造引文 FAIL --
    def test_fabricated_quote_fail(self):
        out = self._audit("公告规定“对小型微利企业减按50%计入应纳税所得额”享受优惠。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "quoted_text" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    # -- 4.5 wrong anchor line / out-of-range FAIL --
    def test_wrong_anchor_line_fail(self):
        # F2023-06#L3 存在，但引文不是该行内容 -> FAIL（引文核验）
        out = self._audit("F2023-06#L3 规定“对个体工商户年应纳税所得额不超过500万元减半”。")
        self.assertEqual(out["summary"]["overall"], "FAIL")

    def test_out_of_range_anchor_fail(self):
        out = self._audit("参见 F2023-06#L99 的规定。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "explicit_anchor" and "越界" in f["reason"]
                            for c in out["claims"] for f in c["findings"]))

    def test_nonexistent_doc_anchor_fail(self):
        out = self._audit("参见 F9999-01#L0 的规定。")
        self.assertEqual(out["summary"]["overall"], "FAIL")

    # -- 4.6 URL 白名单 --
    def test_evilgov_cn_fail(self):
        out = self._audit("详情见 https://www.evilgov.cn/policy 页面。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "url_whitelist" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_govcn_evil_com_fail(self):
        out = self._audit("详情见 https://gov.cn.evil.com/policy 页面。")
        self.assertEqual(out["summary"]["overall"], "FAIL")

    def test_non_gov_url_fail(self):
        out = self._audit("详情见 https://example.com/policy 这个非政府链接。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "url_whitelist" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_govcn_unknown_unresolved(self):
        # gov.cn 域名但不在 9 份快照 -> UNRESOLVED（不阻断）
        out = self._audit("详情见 https://www.gov.cn/zhengce/2024-01/content_9999999.htm 页面。")
        self.assertEqual(out["summary"]["overall"], "NEEDS_REVIEW")
        self.assertEqual(out["summary"]["failed"], 0)
        self.assertGreater(out["summary"]["unresolved"], 0)

    def test_known_govcn_url_pass(self):
        url = CORPUS["F2023-06"]["url"]
        out = self._audit(f"原文见 {url} 。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    # -- 4.7 显式合法 anchor+quote+URL PASS --
    def test_explicit_anchor_quote_url_pass(self):
        url = CORPUS["F2023-06"]["url"]
        line3 = CORPUS["F2023-06"]["lines"][3]
        out = self._audit(f"依据 {url} 与锚点 F2023-06#L3：“{line3}”")
        self.assertEqual(out["summary"]["overall"], "PASS")

    # -- 4.8 普通聊天不拦截 --
    def test_smalltalk_not_blocked(self):
        out = self._audit("你好，谢谢！我们今年 3 个人开会讨论项目进度。")
        self.assertEqual(out["summary"]["overall"], "PASS")
        self.assertEqual(out["summary"]["claims"], 0)
        self.assertGreater(out["non_policy_sentences"], 0)

    def test_non_policy_numbers_not_checked(self):
        # 非政策语境的数字不检查（无政策关键词 -> 整句跳过）
        out = self._audit("会议室有 300万元预算的设备采购计划吗？没有就算了。")
        # 含“万元”触发政策语境，但 300万元 在语料中存在 -> 不应 FAIL
        self.assertNotEqual(out["summary"]["overall"], "FAIL")

    # -- 4.9 过度承诺 FAIL / 免责声明不误杀 --
    def test_overpromise_fail(self):
        out = self._audit("我们保证通过认定，官方认定所有政策都能享受。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "overpromise" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_disclaimer_not_killed(self):
        out = self._audit("我们不是官方认定，也不保证通过，请以主管机关为准。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_needs_confirm_not_killed(self):
        out = self._audit("具体条件需确认，可能不适用于贵司，建议咨询主管税务机关。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    # -- 4.10 自定义 documents --
    def test_custom_documents_work(self):
        custom = [{"doc_id": "CUST-1", "lines": ["测试公告", "一、对小微企业减免10万元增值税。", "二、执行至2025年1月1日。"],
                   "url": "https://www.gov.cn/test/1.htm", "page_title": "测试"}]
        out = self._audit("根据测试公告（CUST-1#L1），对小微企业减免10万元增值税。", documents=custom)
        self.assertEqual(out["corpus_source"], "custom_documents")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_empty_documents_error(self):
        out = self._audit("测试。", documents=[])
        self.assertFalse(out["success"])
        self.assertIn("documents", out["error"])

    def test_bad_documents_error(self):
        out = self._audit("测试。", documents=[{"lines": ["x"]}])  # 缺 doc_id
        self.assertFalse(out["success"])

    # -- 4.11 日期 UNRESOLVED（strict 下也不阻断）--
    def test_future_date_unresolved_not_fail(self):
        out = self._audit("该政策执行至2026年6月30日。")
        # 2026年6月30日 不在快照 -> UNRESOLVED（非 FAIL）
        self.assertEqual(out["summary"]["failed"], 0)
        self.assertGreater(out["summary"]["unresolved"], 0)

    def test_obvious_fake_future_date_fail(self):
        out = self._audit("该政策执行至2099年12月31日。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any("2099" in f.get("reason", "") for c in out["claims"] for f in c["findings"]))

    # -- 4.12 summary 字段完整性 --
    def test_summary_fields(self):
        out = self._audit("根据财政部 税务总局公告2023年第6号执行。")
        s = out["summary"]
        for k in ["claims", "passed", "failed", "unresolved", "blocked", "overall"]:
            self.assertIn(k, s)
        self.assertEqual(s["blocked"], s["failed"])

    def test_empty_text_error(self):
        out = self._audit("")
        self.assertFalse(out["success"])


# ===========================================================================
# 5. policy_version_diff
# ===========================================================================
class TestVersionDiff(unittest.TestCase):
    def setUp(self):
        self.tool = _T3.PolicyVersionDiffTool()

    def test_numeric_and_date_change_material(self):
        old = "一、对小型微利企业年应纳税所得额不超过100万元的部分减半征收。执行至2024年12月31日。\n二、本公告自2023年1月1日起施行。"
        new = "一、对小型微利企业年应纳税所得额不超过200万元的部分减半征收。执行至2027年12月31日。\n二、本公告自2023年1月1日起施行。\n三、新增条款。"
        out = asyncio.run(self.tool.invoke({"old_text": old, "new_text": new}))
        self.assertTrue(out["success"])
        s = out["summary"]
        self.assertEqual(s["changed"], 1)
        self.assertEqual(s["added"], 1)
        self.assertEqual(s["unchanged"], 1)
        self.assertGreaterEqual(s["material_changes"], 2)
        changed = [c for c in out["changes"] if c["change_type"] == "changed"][0]
        self.assertTrue(changed["material"])
        self.assertIn("100万元 -> 200万元", changed["numeric_changes"])
        self.assertIn("2024年12月31日 -> 2027年12月31日", changed["numeric_changes"])

    def test_added_removed_unchanged(self):
        old = "一、条款甲。\n二、条款乙。"
        new = "一、条款甲。"
        out = asyncio.run(self.tool.invoke({"old_text": old, "new_text": new}))
        types = {c["change_type"] for c in out["changes"]}
        self.assertIn("unchanged", types)
        self.assertIn("removed", types)

    def test_anchors_0based(self):
        old = "一、条款甲。"
        new = "一、条款甲。"
        out = asyncio.run(self.tool.invoke({"old_text": old, "new_text": new, "old_doc_id": "O", "new_doc_id": "N"}))
        for c in out["changes"]:
            if c["old_anchor"]:
                self.assertTrue(c["old_anchor"].startswith("O#L"))
            if c["new_anchor"]:
                self.assertTrue(c["new_anchor"].startswith("N#L"))

    def test_empty_old_text_error(self):
        out = asyncio.run(self.tool.invoke({"old_text": "", "new_text": "x"}))
        self.assertFalse(out["success"])
        self.assertIn("old_text", out["error"])

    def test_empty_new_text_error(self):
        out = asyncio.run(self.tool.invoke({"old_text": "x", "new_text": ""}))
        self.assertFalse(out["success"])

    def test_identical_text_all_unchanged(self):
        t = "一、条款甲。\n二、条款乙。"
        out = asyncio.run(self.tool.invoke({"old_text": t, "new_text": t}))
        self.assertEqual(out["summary"]["unchanged"], 2)
        self.assertEqual(out["summary"]["material_changes"], 0)


# ===========================================================================
# 6. Rail：AgentRail 子类 / get_callbacks / force_finish 触发与不触发
# ===========================================================================
class TestRail(unittest.TestCase):
    def setUp(self):
        self.rail = _R.PolicyEvidenceRail()

    def test_rail_is_agentrail_subclass(self):
        self.assertIsInstance(self.rail, AgentRail)

    def test_rail_priority_85(self):
        self.assertEqual(self.rail.priority, 85)

    def test_get_callbacks_contains_after_model_call(self):
        cbs = self.rail.get_callbacks()
        self.assertIn(AgentCallbackEvent.AFTER_MODEL_CALL, cbs)

    def test_fabricated_claim_triggers_force_finish(self):
        ctx = FakeCtx(FakeResponse("我们保证通过认定，官方认定所有政策都能享受，依据国家税务总局公告2024年第99号。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 1)
        ff = ctx.force_finish_calls[0]
        self.assertTrue(ff["policy_evidence_blocked"])
        self.assertEqual(ff["result_type"], "answer")
        self.assertIn("拦截", ff["output"])
        self.assertGreater(len(ff["violations"]), 0)

    def test_fabricated_number_triggers_force_finish(self):
        ctx = FakeCtx(FakeResponse("小型微利企业所得税最高扣除限额为500万元。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 1)

    def test_normal_text_not_triggered(self):
        ctx = FakeCtx(FakeResponse("根据财政部 税务总局公告2023年第6号（F2023-06#L3），减按25%计入应纳税所得额，按20%的税率缴纳企业所得税。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)
        self.assertIsNotNone(self.rail.last_audit)
        self.assertEqual(self.rail.last_audit["summary"]["overall"], "PASS")

    def test_smalltalk_not_triggered(self):
        ctx = FakeCtx(FakeResponse("你好，谢谢！我们今年 3 个人开会。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)

    def test_tool_calls_only_not_triggered(self):
        ctx = FakeCtx(FakeResponse("", tool_calls=[{"id": "1", "function": {"name": "x"}}]))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)

    def test_empty_content_not_triggered(self):
        ctx = FakeCtx(FakeResponse(""))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)

    def test_no_response_not_triggered(self):
        ctx = FakeCtx(None)
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)

    def test_unresolved_not_blocked(self):
        # gov.cn 未知 URL -> UNRESOLVED，strict 下也不阻断
        ctx = FakeCtx(FakeResponse("详情见 https://www.gov.cn/zhengce/2024-01/content_9999999.htm 。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)
        self.assertEqual(self.rail.last_audit["summary"]["overall"], "NEEDS_REVIEW")

    def test_extra_written_on_fail(self):
        ctx = FakeCtx(FakeResponse("我们保证通过小微企业认定，官方认定所有政策都能享受。"))
        asyncio.run(self.rail.after_model_call(ctx))
        self.assertIn("policy_evidence_audit", ctx.extra)
        self.assertEqual(ctx.extra["policy_evidence_audit"]["overall"], "FAIL")

    def test_strict_false_never_blocks(self):
        rail = _R.PolicyEvidenceRail(strict=False)
        ctx = FakeCtx(FakeResponse("我们保证通过认定。"))
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)
        self.assertIsNotNone(rail.last_audit)

    def test_custom_fallback_message(self):
        rail = _R.PolicyEvidenceRail(fallback_message="自定义兜底文案。")
        ctx = FakeCtx(FakeResponse("我们保证通过小微企业认定，官方认定所有政策都能享受。"))
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(ctx.force_finish_calls[0]["output"], "自定义兜底文案。")


# ===========================================================================
# 7. 核心纯逻辑（不依赖 SDK 的边界 case）
# ===========================================================================
class TestCorePureLogic(unittest.TestCase):
    def test_is_gov_host_strict(self):
        self.assertTrue(core.is_gov_host("www.gov.cn"))
        self.assertTrue(core.is_gov_host("gov.cn"))
        self.assertTrue(core.is_gov_host("beijing.gov.cn"))
        self.assertFalse(core.is_gov_host("evilgov.cn"))
        self.assertFalse(core.is_gov_host("gov.cn.evil.com"))
        self.assertFalse(core.is_gov_host(""))
        self.assertFalse(core.is_gov_host("gov.cn:8080"))

    def test_split_lines_bom_crlf(self):
        lines = core.split_lines("\ufeffA\r\nB\rC\nD")
        self.assertEqual(lines, ["A", "B", "C", "D"])

    def test_normalize_ws(self):
        self.assertEqual(core.normalize_ws("财政部  税务总局\n公告2023年第 6 号"), "财政部税务总局公告2023年第6号")

    def test_build_doc_index_raises_on_empty(self):
        with self.assertRaises(ValueError):
            core.build_doc_index("")

    def test_audit_raises_on_empty(self):
        with self.assertRaises(ValueError):
            core.audit_claim_text("")

    def test_diff_raises_on_empty(self):
        with self.assertRaises(ValueError):
            core.diff_policy_versions("", "x")
        with self.assertRaises(ValueError):
            core.diff_policy_versions("x", "")

    def test_load_snapshot_default_9(self):
        docs = core.load_snapshot()
        self.assertEqual(len(docs), 9)
        self.assertIn("F2023-06", docs)

    def test_quote_regex_min_length(self):
        # <8 字符引号词不检查（普通对话引号词）
        out = core.audit_claim_text("他说“好的”没问题。")
        # 无政策关键词 -> 整句跳过
        self.assertEqual(out["summary"]["claims"], 0)

    def test_max_claims_truncation(self):
        text = "政策公告2023年第1号。" * 120
        out = core.audit_claim_text(text, max_claims=10)
        truncated = [c for c in out["claims"] if c.get("claim_type") == "truncated"]
        self.assertEqual(len(truncated), 1)


# ===========================================================================
# 8. 反例测试：缺陷1-5 的正反例（主控独立复核发现的问题）
# ===========================================================================
class TestDefectRegression(unittest.TestCase):
    """反例测试：覆盖主控复核发现的 5 个真实缺陷"""

    def setUp(self):
        self.tool = _T2.PolicyClaimAuditTool()

    def _audit(self, text: str, **kw) -> dict:
        return asyncio.run(self.tool.invoke({"text": text, **kw}))

    # -- 缺陷1：无政策关键词的过度承诺被漏掉 --
    def test_overpromise_without_policy_keyword_fail(self):
        # "不需要提供材料，保证通过" 无政策关键词，但含过度承诺正则 -> 必须 FAIL
        out = self._audit("不需要提供材料，保证通过。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertGreater(out["summary"]["failed"], 0)
        self.assertTrue(any(f["check"] == "overpromise" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_smalltalk_still_not_entered(self):
        # 确保修复后"你好/谢谢/今天天气"仍不进入审计
        out = self._audit("你好，谢谢！今天天气不错。")
        self.assertEqual(out["summary"]["claims"], 0)
        self.assertGreater(out["non_policy_sentences"], 0)

    # -- 缺陷2：显式锚点行与引文错配仍 PASS --
    def test_anchor_quote_mismatch_fail(self):
        # F2023-06#L5 的引文必须是该行精确子串，不能任意行匹配
        # 构造：锚点有效 + 引文不匹配 + 引文中数字也不在语料 -> FAIL（numeric_claim 或 explicit_anchor）
        out = self._audit('依据F2023-06#L5："小型微利企业年应纳税所得额不超过999万元。"')
        # 整体应 FAIL（numeric_claim 拦截 999万元）
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertGreater(out["summary"]["failed"], 0)

    def test_anchor_quote_match_pass(self):
        # 引文是对应锚点行的精确子串 -> PASS
        line5 = CORPUS["F2023-06"]["lines"][5]
        out = self._audit(f'依据F2023-06#L5："{line5}"')
        self.assertEqual(out["summary"]["overall"], "PASS")

    # -- 缺陷3：引号误杀非政策内容 --
    def test_non_policy_quote_not_killed(self):
        # "他说'今天下午三点开会讨论'" 无政策样式词，不检查 -> PASS
        out = self._audit('他说"今天下午三点开会讨论"，然后问补贴政策。')
        self.assertNotEqual(out["summary"]["overall"], "FAIL")

    def test_policy_fabricated_quote_still_fail(self):
        # 政策编造引文（含政策关键词但整体不是语料子串）必须 FAIL
        # 使用中文弯引号以匹配 _QUOTE_RE
        out = self._audit('“研发费用可以按100%加计扣除并且无需备案”')
        # 100% 在语料中，但引文整体不是任何行的子串 -> FAIL
        self.assertEqual(out["summary"]["overall"], "FAIL")
        has_fail = any(f["status"] == "FAIL" for c in out["claims"] for f in c["findings"])
        self.assertTrue(has_fail)

    # -- 缺陷4：跨政策借用真实数字漏检 --
    def test_cross_policy_number_mismatch_fail(self):
        # "小规模纳税人月销售额100万元以下" -> 100万元在语料中，但证据行主体词是小微/个体户，
        # 不是小规模纳税人 -> FAIL（张冠李戴）
        out = self._audit("小规模纳税人月销售额100万元以下免征增值税。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "numeric_claim" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_correct_subject_number_pass(self):
        # "小规模纳税人月销售额10万元以下" -> 10万元证据行含小规模纳税人 -> PASS
        out = self._audit("小规模纳税人月销售额10万元以下免征增值税。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_small_micro_enterprise_correct_pass(self):
        # "小型微利企业年应纳税所得额不超过100万元" -> 证据行含小型微利企业 -> PASS
        out = self._audit("小型微利企业年应纳税所得额不超过100万元。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    # -- 缺陷5：URL 怪异写法收紧 --
    def test_url_with_userinfo_fail(self):
        # https://evil.com@www.gov.cn/... 带 userinfo -> FAIL
        out = self._audit("详情见 https://evil.com@www.gov.cn/policy 。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "url_whitelist" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_url_with_port_fail(self):
        # https://www.gov.cn:8443/... 带端口 -> FAIL
        out = self._audit("详情见 https://www.gov.cn:8443/policy 。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(f["check"] == "url_whitelist" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_normal_govcn_url_still_works(self):
        # 正常无端口无 userinfo 的 gov.cn URL -> known/unresolved 处理
        url = CORPUS["F2023-06"]["url"]
        out = self._audit(f"原文见 {url} 。")
        self.assertEqual(out["summary"]["overall"], "PASS")


# ===========================================================================
# 13. 引号内句号导致锚点+引文校验失效（修复回归）
# ===========================================================================
class TestQuoteSplitRegression(unittest.TestCase):
    """缺陷回归：_split_sentences 在引号内切分导致“...。”被拆成两段，
    _QUOTE_RE 无法匹配，显式锚点引文校验失效。修复后引号内句号不切分，
    “...。”保持在同一句，校验正常工作。"""

    def setUp(self):
        self.tool = _T2.PolicyClaimAuditTool()

    def _audit(self, text: str, **kw) -> dict:
        return asyncio.run(self.tool.invoke({"text": text, **kw}))

    def test_anchor_quote_inside_period_wrong_line_fail(self):
        # F2023-06#L4 的引文必须是 L4 精确子串，L5 引文不匹配 -> FAIL
        line5 = CORPUS["F2023-06"]["lines"][5]  # "三、本公告所称..."
        text = f'依据F2023-06#L4：“{line5}”。'
        out = self._audit(text)
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertGreater(out["summary"]["failed"], 0)
        # 确认 explicit_anchor 检查触发
        self.assertTrue(any(f["check"] == "explicit_anchor" and f["status"] == "FAIL"
                            for c in out["claims"] for f in c["findings"]))

    def test_anchor_quote_inside_period_correct_line_pass(self):
        # F2023-06#L5 的引文是 L5 精确子串 -> PASS
        line5 = CORPUS["F2023-06"]["lines"][5]
        text = f'依据F2023-06#L5：“{line5}”。'
        out = self._audit(text)
        self.assertEqual(out["summary"]["overall"], "PASS")
        self.assertEqual(out["summary"]["passed"], 1)

    def test_fabricated_quote_inside_period_fail(self):
        # 编造/改写的引文（含。在内）仍须 FAIL
        fake = "小型微利企业条件包括年所得999万元"  # 编造数字，非语料子串
        text = f'依据F2023-06#L5：“{fake}”。'
        out = self._audit(text)
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertGreater(out["summary"]["failed"], 0)

    def test_no_quote_period_still_pass(self):
        # 正常不含引号的 F2023-06#L5 -> PASS（确保修复未破坏正常路径）
        text = "依据F2023-06#L5，小型微利企业条件包括年应纳税所得额不超过300万元。"
        out = self._audit(text)
        self.assertEqual(out["summary"]["overall"], "PASS")



# ===========================================================================
# 14. GLM M1-M4 回归：快照外降级 / 等价数字 / Rail 异常 / 白名单范围
# ===========================================================================
class TestGLMRegression(unittest.TestCase):
    """覆盖 GLM 独立审核提出的 M1-M4 修复。"""

    def setUp(self):
        self.tool = _T2.PolicyClaimAuditTool()

    def _audit(self, text: str, **kw) -> dict:
        return asyncio.run(self.tool.invoke({"text": text, **kw}))

    # -- M1：快照外政策数字 -> UNRESOLVED；内置主体 + 虚构数字 -> FAIL --
    def test_out_of_snapshot_policy_amount_unresolved(self):
        out = self._audit("根据《某省2026年制造业高质量发展若干措施》，企业设备投资可获补贴350万元。")
        self.assertEqual(out["summary"]["overall"], "NEEDS_REVIEW")
        self.assertEqual(out["summary"]["failed"], 0)
        self.assertEqual(out["summary"]["unresolved"], 1)
        self.assertTrue(any(
            f["check"] == "numeric_claim" and f["status"] == "UNRESOLVED"
            for c in out["claims"] for f in c["findings"]
        ))

    def test_in_snapshot_subject_fake_amount_fail(self):
        out = self._audit("小型微利企业年应纳税所得额不超过500万元。")
        self.assertEqual(out["summary"]["overall"], "FAIL")
        self.assertTrue(any(
            f["check"] == "numeric_claim" and f["status"] == "FAIL"
            for c in out["claims"] for f in c["findings"]
        ))

    # -- M2：等价写法 PASS；不等价 FAIL/UNRESOLVED --
    def test_amount_equiv_wan_pass(self):
        out = self._audit("小型微利企业年应纳税所得额不超过100万的部分，减按25%计入应纳税所得额，按20%的税率缴纳企业所得税。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_amount_equiv_yuan_with_comma_pass(self):
        out = self._audit("小型微利企业年应纳税所得额不超过1,000,000元的部分，减按25%计入应纳税所得额，按20%的税率缴纳企业所得税。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_amount_non_equiv_1000wan_fail(self):
        out = self._audit("小规模纳税人月销售额1000万元以下免征增值税。")
        self.assertEqual(out["summary"]["overall"], "FAIL")

    def test_percent_fullwidth_equiv_pass(self):
        out = self._audit("小型微利企业年应纳税所得额不超过100万元的部分，减按25％计入应纳税所得额，按20%的税率缴纳企业所得税。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_percent_non_equiv_fail(self):
        out = self._audit("小型微利企业年应纳税所得额不超过100万元的部分，减按30%计入应纳税所得额。")
        self.assertEqual(out["summary"]["overall"], "FAIL")

    def test_date_iso_equiv_pass(self):
        out = self._audit("政策执行期至2027-12-31。")
        self.assertEqual(out["summary"]["overall"], "PASS")

    def test_date_mismatch_unresolved(self):
        out = self._audit("政策执行期至2027-12-30。")
        self.assertEqual(out["summary"]["overall"], "NEEDS_REVIEW")
        self.assertEqual(out["summary"]["failed"], 0)

    # -- M3：Rail 审计异常 strict=True fail-closed；strict=False 只记录；normal FAIL 文案 --
    def test_rail_audit_exception_strict_fail_closed(self):
        missing = str(_PKG_ROOT / "data" / "no_such_snapshot_xyz.json")
        rail = _R.PolicyEvidenceRail(strict=True, corpus_path=missing)
        ctx = FakeCtx(FakeResponse("小型微利企业年应纳税所得额不超过100万元。"))
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 1)
        ff = ctx.force_finish_calls[0]
        self.assertTrue(ff["policy_evidence_blocked"])
        self.assertEqual(ff.get("reason"), "audit_error")
        self.assertIn("核验组件异常", ff["output"])
        self.assertIn("已拦截整段回复", ff["output"])
        self.assertIn("error", ctx.extra["policy_evidence_audit"])
        self.assertEqual(ctx.extra["policy_evidence_audit"]["overall"], "ERROR")
        self.assertIn("error", rail.last_audit)

    def test_rail_audit_exception_non_strict_records_only(self):
        missing = str(_PKG_ROOT / "data" / "no_such_snapshot_xyz.json")
        rail = _R.PolicyEvidenceRail(strict=False, corpus_path=missing)
        ctx = FakeCtx(FakeResponse("小型微利企业年应纳税所得额不超过100万元。"))
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 0)
        self.assertIn("error", ctx.extra["policy_evidence_audit"])
        self.assertEqual(ctx.extra["policy_evidence_audit"]["overall"], "ERROR")

    def test_rail_normal_fail_message_says_whole_reply_blocked(self):
        rail = _R.PolicyEvidenceRail()
        ctx = FakeCtx(FakeResponse("小型微利企业所得税最高扣除限额为500万元。"))
        asyncio.run(rail.after_model_call(ctx))
        self.assertEqual(len(ctx.force_finish_calls), 1)
        out = ctx.force_finish_calls[0]["output"]
        self.assertIn("已拦截整段回复", out)
        self.assertIn("未通过核验", out)
        self.assertEqual(ctx.extra["policy_evidence_audit"]["overall"], "FAIL")
        self.assertIn("首要问题", out)

    # -- M4：gov.cn 子域白名单 --
    def test_gov_subdomain_unknown_unresolved(self):
        out = self._audit("政策原文见 https://www.mof.gov.cn/zhengwuxinxi/2025.htm 。")
        self.assertEqual(out["summary"]["overall"], "NEEDS_REVIEW")
        self.assertEqual(out["summary"]["failed"], 0)
        self.assertTrue(any(
            f["check"] == "url_whitelist" and f["status"] == "UNRESOLVED"
            for c in out["claims"] for f in c["findings"]
        ))

    def test_gov_subdomain_evil_still_fail(self):
        for url in [
            "https://evilgov.cn/policy",
            "https://gov.cn.evil.com/policy",
            "https://evil.com@www.gov.cn/policy",
            "https://www.gov.cn:8443/policy",
        ]:
            out = self._audit(f"政策原文见 {url} 。")
            self.assertEqual(out["summary"]["overall"], "FAIL", url)
            self.assertTrue(any(
                f["check"] == "url_whitelist" and f["status"] == "FAIL"
                for c in out["claims"] for f in c["findings"]
            ), url)

    def test_known_gov_url_pass(self):
        url = CORPUS["F2023-06"]["url"]
        out = self._audit(f"政策原文见 {url} 。")
        self.assertEqual(out["summary"]["overall"], "PASS")

if __name__ == "__main__":
    unittest.main(verbosity=2)