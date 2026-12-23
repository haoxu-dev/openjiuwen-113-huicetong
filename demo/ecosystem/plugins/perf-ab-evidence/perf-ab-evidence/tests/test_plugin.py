# coding: utf-8
"""perf-ab-evidence 插件测试套件（unittest，SDK 环境运行）。

覆盖：Tool 基类/card.id/importlib/dict+属性输入/asyncio/stream/坏输入；
protocol 构建与确定性；audit 全判定分支；claim 审核全分支；Rail 正反例与异常；
确定性（同输入 3 次一致）；无网络（patch socket）。

运行（仓库根 = 内层包的父级 build/perf-ab-evidence）：
    PYTHONPATH=<openjiuwen SDK> python -m unittest discover -s perf-ab-evidence/tests -v
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import math
import os
import re
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

_HERE = Path(__file__).resolve().parent
_INNER = _HERE.parent  # build/perf-ab-evidence/perf-ab-evidence
for _p in (str(_INNER / "lib"), str(_INNER / "tools"), str(_INNER / "rails")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import perf_ab_core as core  # noqa: E402
from openjiuwen.core.foundation.tool import Tool  # noqa: E402
from openjiuwen.core.single_agent.rail import AgentRail, AgentCallbackEvent  # noqa: E402


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_async(coro):
    return asyncio.run(coro)


def _protocol(**over):
    inp = {
        "workload_id": "w-test", "metric": "p95_latency", "unit": "ms",
        "direction": "lower_better", "samples": 10, "input_hash": "sha256:test",
    }
    inp.update(over)
    r = core.build_protocol(inp)
    assert r["success"], r
    return r


def _proven_bundle():
    proto = _protocol()["protocol"]
    before = [100.0, 101.0, 99.0, 100.5, 99.5, 100.0, 101.5, 99.0, 100.0, 100.5]
    after = [60.0, 61.0, 59.0, 60.5, 59.5, 60.0, 61.5, 59.0, 60.0, 60.5]
    return {
        "schema": core.EVIDENCE_SCHEMA, "protocol": proto,
        "before": before, "after": after,
        "output_hash_before": "hashX", "output_hash_after": "hashX",
        "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
        "warmup_completed": True,
    }


# ---------------------------------------------------------------------------
# Tool 基类 / card / importlib / 输入形态 / stream / 坏输入
# ---------------------------------------------------------------------------


class TestToolBase(unittest.TestCase):
    def _tools(self):
        t1 = _load_module(_INNER / "tools" / "perf_protocol_build.py", "t_pb")
        t2 = _load_module(_INNER / "tools" / "perf_ab_audit.py", "t_ab")
        t3 = _load_module(_INNER / "tools" / "perf_claim_audit.py", "t_ca")
        return t1.PerfProtocolBuildTool(), t2.PerfAbAuditTool(), t3.PerfClaimAuditTool()

    def test_tools_are_openjiuwen_tool_subclasses(self):
        t1, t2, t3 = self._tools()
        for t in (t1, t2, t3):
            self.assertIsInstance(t, Tool)

    def test_card_ids(self):
        t1, t2, t3 = self._tools()
        self.assertEqual(t1.card.id, "perf_protocol_build")
        self.assertEqual(t2.card.id, "perf_ab_audit")
        self.assertEqual(t3.card.id, "perf_claim_audit")

    def test_importlib_dynamic_load(self):
        for fname, cls in (
            ("perf_protocol_build.py", "PerfProtocolBuildTool"),
            ("perf_ab_audit.py", "PerfAbAuditTool"),
            ("perf_claim_audit.py", "PerfClaimAuditTool"),
        ):
            mod = _load_module(_INNER / "tools" / fname, f"dyn_{cls}")
            self.assertTrue(hasattr(mod, cls))
            self.assertIsInstance(getattr(mod, cls)(), Tool)

    def test_dict_and_attr_object_inputs(self):
        t1, _, _ = self._tools()

        class P:
            workload_id = "w2"; metric = "qps"; unit = "qps"
            direction = "higher_better"; samples = 8; input_hash = "h2"

        d = run_async(t1.invoke({"workload_id": "w1", "metric": "m", "unit": "u",
                                    "direction": "lower_better", "samples": 5,
                                    "input_hash": "h"}))
        a = run_async(t1.invoke(P()))
        self.assertTrue(d["success"] and a["success"])
        self.assertEqual(a["protocol"]["direction"], "higher_better")

    def test_asyncio_invoke_and_stream(self):
        t1, _, _ = self._tools()
        inp = {"workload_id": "w", "metric": "m", "unit": "u",
               "direction": "lower_better", "samples": 5, "input_hash": "h"}
        res = run_async(t1.invoke(inp))
        self.assertTrue(res["success"])
        chunks = run_async(self._collect(t1.stream(inp)))
        self.assertEqual(len(chunks), 1)
        self.assertTrue(chunks[0]["success"])

    async def _collect(self, gen):
        return [c async for c in gen]

    def test_bad_inputs_success_false(self):
        t1, t2, t3 = self._tools()
        self.assertFalse(run_async(t1.invoke(None))["success"])
        self.assertFalse(run_async(t1.invoke({}))["success"])
        self.assertFalse(run_async(t2.invoke({"protocol": "x", "before": [], "after": []}))["success"])
        self.assertFalse(run_async(t2.invoke({"protocol": {}, "before": "no", "after": []}))["success"])
        self.assertFalse(run_async(t3.invoke({"claim_text": "x", "evidence": None}))["success"])
        self.assertFalse(run_async(t3.invoke({"claim_text": 123, "evidence": {}}))["success"])


# ---------------------------------------------------------------------------
# Tool 1：protocol 构建
# ---------------------------------------------------------------------------


class TestProtocolBuild(unittest.TestCase):
    def test_normal_build_fields(self):
        r = _protocol()
        p = r["protocol"]
        self.assertEqual(p["schema"], "perf-ab-protocol/v1")
        self.assertEqual(p["confidence"], 0.95)
        self.assertEqual(p["bootstrap_iterations"], 1000)
        self.assertTrue(isinstance(p["bootstrap_seed"], int))
        self.assertEqual(p["run_plan"]["pairs"], 10)
        self.assertEqual(len(p["run_plan"]["sequence"]), 20)
        self.assertEqual(p["pass_criteria"]["ci_lower_must_exceed"], 0.0)

    def test_determinism_same_hash_same_sequence(self):
        r1, r2, r3 = _protocol(seed=7), _protocol(seed=7), _protocol(seed=7)
        self.assertEqual(r1["protocol_hash"], r2["protocol_hash"])
        self.assertEqual(r2["protocol_hash"], r3["protocol_hash"])
        self.assertEqual(r1["protocol"]["run_plan"]["sequence"],
                         r3["protocol"]["run_plan"]["sequence"])

    def test_different_seed_changes_sequence_or_hash(self):
        r1, r2 = _protocol(seed=1), _protocol(seed=2)
        self.assertNotEqual(r1["protocol_hash"], r2["protocol_hash"])

    def test_sample_boundaries_5_and_500(self):
        self.assertTrue(_protocol(samples=5)["success"])
        self.assertTrue(_protocol(samples=500)["success"])

    def test_sample_out_of_range_errors(self):
        for bad in (4, 501):
            r = core.build_protocol({"workload_id": "w", "metric": "m", "unit": "u",
                                     "direction": "lower_better", "samples": bad,
                                     "input_hash": "h"})
            self.assertFalse(r["success"])
            self.assertIn("samples", r["error"])

    def test_samples_reject_bool_float_str(self):
        for bad in (True, 10.0, "10"):
            r = core.build_protocol({"workload_id": "w", "metric": "m", "unit": "u",
                                     "direction": "lower_better", "samples": bad,
                                     "input_hash": "h"})
            self.assertFalse(r["success"], f"samples={bad!r} 应被拒绝")

    def test_direction_invalid(self):
        r = core.build_protocol({"workload_id": "w", "metric": "m", "unit": "u",
                                 "direction": "sideways", "samples": 10, "input_hash": "h"})
        self.assertFalse(r["success"])
        self.assertIn("direction", r["error"])

    def test_min_relative_gain_invalid(self):
        for bad in (True, -0.1, 10.5, "0.05"):
            r = core.build_protocol({"workload_id": "w", "metric": "m", "unit": "u",
                                     "direction": "lower_better", "samples": 10,
                                     "input_hash": "h", "min_relative_gain": bad})
            self.assertFalse(r["success"], f"min_relative_gain={bad!r} 应被拒绝")

    def test_warmup_warning_and_zero_warning(self):
        r = _protocol(warmup=0)
        self.assertTrue(any("预热" in w for w in r["warnings"]))
        r2 = _protocol(samples=8, warmup=1)
        self.assertTrue(any("样本数少于 10" in w for w in r2["warnings"]))

    def test_empty_string_errors(self):
        for field in ("workload_id", "metric", "unit", "input_hash"):
            inp = {"workload_id": "w", "metric": "m", "unit": "u",
                   "direction": "lower_better", "samples": 10, "input_hash": "h"}
            inp[field] = ""
            r = core.build_protocol(inp)
            self.assertFalse(r["success"], f"{field} 空串应报错")

    def test_protocol_hash_changes_with_key_field(self):
        base = _protocol()["protocol"]
        mutated = dict(base)
        mutated["samples"] = 11
        self.assertNotEqual(core.compute_protocol_hash(base), core.compute_protocol_hash(mutated))

    def test_markdown_brief_no_fabrication(self):
        r = _protocol()
        self.assertIn("A/B 测试协议摘要", r["markdown_brief"])
        self.assertIn("w-test", r["markdown_brief"])
        self.assertNotIn("实测", r["markdown_brief"].split("执行提示")[0].split("##")[1] or "")

    def test_collection_template_shape(self):
        r = _protocol(samples=6)
        tpl = r["collection_template"]
        self.assertEqual(len(tpl["before"]), 6)
        self.assertTrue(all(x["metric"] is None for x in tpl["before"]))


# ---------------------------------------------------------------------------
# Tool 2：audit 全判定分支
# ---------------------------------------------------------------------------


class TestAbAudit(unittest.TestCase):
    def test_proven_full(self):
        b = _proven_bundle()
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "PROVEN")
        self.assertEqual(r["reason_code"], "CI_ABOVE_ZERO_AND_MIN_GAIN_MET")
        self.assertGreater(r["ci95"][0], 0)
        self.assertAlmostEqual(r["max_claimable_gain_pct"], r["ci95"][0] * 100, places=9)
        self.assertTrue(r["correctness"]["ok"])
        self.assertEqual(r["correctness"]["basis"], "output_hash")

    def test_proven_determinism_repeat_calls(self):
        b = _proven_bundle()
        r1, r2, r3 = core.audit_bundle(b), core.audit_bundle(b), core.audit_bundle(b)
        self.assertEqual(r1["evidence_id"], r2["evidence_id"])
        self.assertEqual(r2["evidence_id"], r3["evidence_id"])
        self.assertEqual(r1["ci95"], r3["ci95"])
        self.assertEqual(core.canonical_json(r1["stats"]), core.canonical_json(r3["stats"]))

    def test_regression(self):
        b = _proven_bundle()
        b["before"] = [60.0] * 10
        b["after"] = [100.0] * 10
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "REGRESSION")
        self.assertEqual(r["reason_code"], "CI_BELOW_ZERO")
        self.assertLess(r["ci95"][1], 0)
        self.assertEqual(r["max_claimable_gain_pct"], 0.0)

    def test_inconclusive_ci_crosses_zero(self):
        proto = _protocol()["protocol"]
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": [100.0, 80.0, 120.0, 90.0, 110.0, 85.0, 115.0, 95.0, 105.0, 100.0],
             "after": [101.0, 79.0, 121.0, 89.0, 111.0, 84.0, 116.0, 94.0, 106.0, 102.0],
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "INCONCLUSIVE")
        self.assertEqual(r["reason_code"], "CI_CROSSES_ZERO")

    def test_inconclusive_below_min_gain(self):
        proto = _protocol(min_relative_gain=0.5)["protocol"]
        before = [100.0, 101.0, 99.0, 100.5, 99.5, 100.0, 101.5, 99.0, 100.0, 100.5]
        after = [95.0, 96.0, 94.0, 95.5, 94.5, 95.0, 96.5, 94.0, 95.0, 95.5]
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": before, "after": after,
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "INCONCLUSIVE")
        self.assertEqual(r["reason_code"], "BELOW_MIN_GAIN")
        self.assertGreater(r["ci95"][0], 0)
        self.assertLess(r["relative_gain"], 0.5)

    def test_invalid_sample_count_mismatch(self):
        b = _proven_bundle()
        b["before"] = b["before"][:9]
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "INVALID")
        self.assertEqual(r["reason_code"], "SAMPLE_COUNT_MISMATCH")

    def test_invalid_sample_values(self):
        for bad, desc in ((float("nan"), "NaN"), (float("inf"), "inf"),
                          (-1.0, "negative"), ("60", "string"), (True, "bool")):
            b = _proven_bundle()
            b["after"] = [bad] + b["after"][1:]
            r = core.audit_bundle(b)
            self.assertEqual(r["verdict"], "INVALID", desc)
            self.assertEqual(r["reason_code"], "INVALID_SAMPLE_VALUE", desc)

    def test_invalid_metadata_mismatch(self):
        b = _proven_bundle(); b["input_hash"] = "sha256:other"
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "INPUT_HASH_MISMATCH"))
        b = _proven_bundle(); b["environment_id"] = "prod-node-9"
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "ENVIRONMENT_MISMATCH"))
        b = _proven_bundle(); b["warmup_completed"] = False
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "WARMUP_NOT_COMPLETED"))

    def test_invalid_protocol_hash_tampered(self):
        b = _proven_bundle()
        b["protocol"]["protocol_hash"] = "0" * 64
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "PROTOCOL_HASH_MISMATCH"))

    def test_missing_protocol_hash_auto_recompute(self):
        b = _proven_bundle()
        del b["protocol"]["protocol_hash"]
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "PROVEN")  # 缺省允许自动重算

    def test_invalid_missing_correctness_evidence(self):
        b = _proven_bundle()
        del b["output_hash_before"]; del b["output_hash_after"]
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "MISSING_CORRECTNESS_EVIDENCE"))
        b = _proven_bundle(); del b["output_hash_after"]
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "INCOMPLETE_OUTPUT_HASH"))

    def test_invalid_non_positive_baseline(self):
        b = _proven_bundle()
        b["before"] = [0.0] * 10
        b["after"] = [60.0] * 10
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "NON_POSITIVE_BASELINE"))

    def test_correctness_changed_hash_diff_no_declaration(self):
        b = _proven_bundle()
        b["output_hash_after"] = "hashY"
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "CORRECTNESS_CHANGED")
        self.assertEqual(r["reason_code"], "OUTPUT_CHANGED_WITHOUT_CORRECTNESS_PROOF")
        self.assertFalse(r["correctness"]["ok"])
        self.assertEqual(r["max_claimable_gain_pct"], 0.0)

    def test_correctness_declared_false_always_changed(self):
        b = _proven_bundle()  # 哈希相等也拦
        b["correctness_preserved"] = False
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "CORRECTNESS_CHANGED")
        self.assertEqual(r["reason_code"], "CORRECTNESS_DECLARED_FALSE")

    def test_correctness_preserved_true_allows_diff_hash(self):
        b = _proven_bundle()
        b["output_hash_after"] = "hashY"
        b["correctness_preserved"] = True
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "PROVEN")
        self.assertEqual(r["correctness"]["basis"], "declared_preserved")

    def test_stats_values_known_array(self):
        # 直接用 core 的 _summarize 验证已知数组的统计量（samples 校验要求 n=samples，
        # 这里用 10 样本协议 + 前 4 个已知值构造，其余重复以保持 n=10）
        proto = _protocol()["protocol"]
        arr4 = [10.0, 20.0, 30.0, 40.0]
        before = arr4 + [10.0] * 6  # n=10, 已知前 4 值
        after = [5.0, 10.0, 15.0, 20.0] + [5.0] * 6
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": before, "after": after,
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertTrue(r["stats"], r.get("reason_code"))
        s = r["stats"]["before"]
        self.assertEqual(s["n"], 10)
        # 排序后 [10,10,10,10,10,10,20,30,40] -> 第 5、6 小均为 10，中位数=10.0
        self.assertEqual(s["median"], 10.0)
        self.assertEqual(s["p95"], 40.0)     # nearest-rank: ceil(0.95*10)-1=8 -> 第 9 小 = 40
        self.assertEqual(s["min"], 10.0)
        self.assertEqual(s["max"], 40.0)
        # _summarize 对纯 4 元素数组的精确验证
        s4 = core._summarize(arr4)
        self.assertEqual(s4["mean"], 25.0)
        self.assertEqual(s4["median"], 25.0)  # 偶数取中间两数均值
        self.assertEqual(s4["p95"], 40.0)     # nearest-rank: ceil(0.95*4)-1=3
        self.assertAlmostEqual(s4["stdev"], math.sqrt(((10-25)**2 + (20-25)**2 + (30-25)**2 + (40-25)**2) / 3))
        self.assertEqual(s4["min"], 10.0)
        self.assertEqual(s4["max"], 40.0)

    def test_stdev_single_sample_zero(self):
        proto = _protocol(samples=5)["protocol"]
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": [100.0] * 5, "after": [50.0] * 5,
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertEqual(r["stats"]["before"]["stdev"], 0.0)
        self.assertEqual(r["effect_size"], None)  # pooled sd=0 且均值差非 0 -> null

    def test_effect_size_zero_when_identical(self):
        proto = _protocol()["protocol"]
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": [100.0] * 10, "after": [100.0] * 10,
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertEqual(r["effect_size"], 0.0)

    def test_audit_bundle_recompute_matches_tool(self):
        t2 = _load_module(_INNER / "tools" / "perf_ab_audit.py", "t_ab2")
        tool = t2.PerfAbAuditTool()
        b = _proven_bundle()
        direct = core.audit_bundle(b)
        via_tool = run_async(tool.invoke({
            "protocol": b["protocol"], "before": b["before"], "after": b["after"],
            "output_hash_before": b["output_hash_before"], "output_hash_after": b["output_hash_after"],
            "environment_id": b["environment_id"], "input_hash": b["input_hash"],
            "warmup_completed": True}))
        self.assertEqual(direct["verdict"], via_tool["verdict"])
        self.assertEqual(direct["ci95"], via_tool["ci95"])
        self.assertEqual(direct["evidence_id"], via_tool["evidence_id"])

    def test_evidence_comment_valid_single_line(self):
        b = _proven_bundle()
        r = core.audit_bundle(b)
        c = r["evidence_comment"]
        self.assertTrue(c.startswith("<!-- perf-evidence ") and c.endswith(" -->"))
        self.assertNotIn("\n", c)
        self.assertEqual(c.count("-->"), 1)  # 无提前闭合
        m = re.search(r"<!--\s*perf-evidence\s+(\{.*?\})\s*-->", c, re.DOTALL)
        self.assertIsNotNone(m)
        restored = json.loads(m.group(1))
        self.assertEqual(restored, r["evidence_bundle"])
        again = core.audit_bundle(restored)
        self.assertEqual(again["evidence_id"], r["evidence_id"])
        self.assertEqual(again["verdict"], r["verdict"])
        self.assertEqual(again["ci95"], r["ci95"])

    def test_evidence_comment_escapes_double_dash(self):
        b = _proven_bundle()
        b["output_hash_before"] = "hash--with-dashes"
        c = core.make_evidence_comment(b)
        self.assertEqual(c.count("-->"), 1)
        self.assertIn("\\u002d\\u002d", c)

    def test_markdown_report_key_fields(self):
        b = _proven_bundle()
        r = core.audit_bundle(b)
        md = r["markdown_report"]
        for key in ("PROVEN", "中位数", "95% CI", "max_claimable", "evidence_id" if "evidence_id" in md else "证据 ID", "ms"):
            self.assertIn(key, md, key)
        self.assertIn("仅核验本实测证据", md)

    def test_invalid_never_proven_and_fields_present(self):
        b = _proven_bundle(); del b["output_hash_before"]
        r = core.audit_bundle(b)
        self.assertNotEqual(r["verdict"], "PROVEN")
        for field in ("success", "verdict", "reason", "reason_code", "stats", "relative_gain",
                     "ci95", "ci95_pct", "effect_size", "max_claimable_gain_pct", "correctness",
                     "evidence_id", "evidence_bundle", "evidence_comment", "summary", "markdown_report"):
            self.assertIn(field, r)
        self.assertEqual(r["max_claimable_gain_pct"], 0.0)

    def test_summary_fields(self):
        r = core.audit_bundle(_proven_bundle())
        s = r["summary"]
        for key in ("verdict", "reason_code", "samples", "median_before", "median_after",
                    "relative_gain_pct", "ci95_pct", "max_claimable_gain_pct", "correctness_ok"):
            self.assertIn(key, s)

    def test_bad_bundle_structure_success_false(self):
        self.assertFalse(core.audit_bundle(None)["success"])
        self.assertFalse(core.audit_bundle({"schema": core.EVIDENCE_SCHEMA})["success"])
        self.assertFalse(core.audit_bundle({"protocol": "x", "before": [], "after": []})["success"])

    def test_higher_better_direction(self):
        proto = _protocol(metric="qps", unit="qps", direction="higher_better")["protocol"]
        b = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
             "before": [1000.0] * 10, "after": [1500.0] * 10,
             "output_hash_before": "h", "output_hash_after": "h",
             "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
             "warmup_completed": True}
        r = core.audit_bundle(b)
        self.assertEqual(r["verdict"], "PROVEN")
        self.assertAlmostEqual(r["relative_gain_pct"], 50.0, places=6)


# ---------------------------------------------------------------------------
# Tool 3：claim 审核
# ---------------------------------------------------------------------------


class TestClaimAudit(unittest.TestCase):
    def setUp(self):
        self.t3 = _load_module(_INNER / "tools" / "perf_claim_audit.py", "t_ca3").PerfClaimAuditTool()
        self.bundle = _proven_bundle()
        self.audit = core.audit_bundle(self.bundle)
        self.max_claim = self.audit["max_claimable_gain_pct"]  # ≈39.25

    def _claim(self, text):
        return run_async(self.t3.invoke({"claim_text": text, "evidence": self.bundle}))

    def test_supported_within_tolerance(self):
        r = self._claim(f"性能提升 {self.max_claim:.1f}%")
        self.assertEqual(r["overall"], "SUPPORTED")
        self.assertTrue(r["claim_supported"])
        self.assertIn("可宣称上限", r["corrected_claim"])

    def test_supported_at_plus_one_pp(self):
        r = self._claim(f"延迟降低 {self.max_claim + 1.0:.2f}%")
        self.assertEqual(r["overall"], "SUPPORTED")

    def test_overclaim_beyond_tolerance(self):
        r = self._claim(f"性能提升 {self.max_claim + 5.0:.1f}%")
        self.assertEqual(r["overall"], "OVERCLAIM")
        self.assertIn("超过证据 95% CI 下界可支持上限", r["claims"][0]["reason"])

    def test_overclaim_fixed_2x_example(self):
        r = self._claim("本次优化提速 2 倍")
        self.assertEqual(r["overall"], "OVERCLAIM")  # 100% > 39.25+1
        self.assertEqual(r["claims"][0]["claimed_gain_pct"], 100.0)

    def test_unsupported_inconclusive_evidence(self):
        proto = _protocol()["protocol"]
        inc = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
               "before": [100.0, 80.0, 120.0, 90.0, 110.0, 85.0, 115.0, 95.0, 105.0, 100.0],
               "after": [101.0, 79.0, 121.0, 89.0, 111.0, 84.0, 116.0, 94.0, 106.0, 102.0],
               "output_hash_before": "h", "output_hash_after": "h",
               "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
               "warmup_completed": True}
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": inc}))
        self.assertEqual(r["overall"], "UNSUPPORTED")

    def test_invalid_evidence_status(self):
        b = dict(self.bundle); del b["output_hash_before"]
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": b}))
        self.assertEqual(r["overall"], "INVALID_EVIDENCE")
        self.assertIn("不能支持", r["claims"][0]["reason"])

    def test_correctness_changed_evidence_status(self):
        b = dict(self.bundle); b["output_hash_after"] = "other"; b.pop("correctness_preserved", None)
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": b}))
        self.assertEqual(r["overall"], "INVALID_EVIDENCE")

    def test_unverifiable_unparsable_gain(self):
        # 方向矛盾（延迟提升 -> lower_better 指标配提升动词）-> claimed_gain_pct None -> UNVERIFIABLE
        r = self._claim("延迟提升 30%")
        self.assertEqual(r["overall"], "UNVERIFIABLE")
        self.assertIsNone(r["claims"][0]["claimed_gain_pct"])

    def test_no_quantitative_claim(self):
        for text in ("今天天气不错", "目标提升 30%", "我不认为速度提升 30%",
                     "库存提升 30%", "没有显著提升", "性能不错"):
            r = self._claim(text)
            self.assertEqual(r["overall"], "NO_QUANTITATIVE_CLAIM", text)
            self.assertEqual(r["claims"], [])
            self.assertFalse(r["claim_supported"])
            self.assertEqual(r["corrected_claim"], "")

    def test_from_to_p95_200_to_120_is_40(self):
        claims = core.extract_perf_claims("p95 从 200ms 降到 120ms")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["kind"], "from_to")
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 40.0, places=6)

    def test_from_to_mixed_units_converted(self):
        # 回归：不同但同量纲单位要换算，不能把 1.2 -> 800 当成原始值算
        c1 = core.extract_perf_claims("p95 从 1.2s 降到 800ms")[0]
        self.assertAlmostEqual(c1["claimed_gain_pct"], 100.0 * (1.2 - 0.8) / 1.2, places=6)
        c2 = core.extract_perf_claims("p95 从 200ms 降到 0.12s")[0]
        self.assertAlmostEqual(c2["claimed_gain_pct"], 40.0, places=6)
        # 量纲不同（时间 vs 百分比）不得猜测换算，返回 None 由 claim_audit 判不可核验
        c3 = core.extract_perf_claims("p95 从 200ms 降到 50%")[0]
        self.assertIsNone(c3["claimed_gain_pct"])

    def test_from_to_qps_1000_to_1500(self):
        claims = core.extract_perf_claims("吞吐从 1000 提升到 1500 qps")
        self.assertEqual(len(claims), 1)
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 50.0, places=6)

    def test_uppercase_metric_names(self):
        # 回归：QPS/P95/CPU 等大写常见写法必须识别（之前正则大小写敏感漏掉）
        for text, expect in (
            ("QPS 提升 30%", 30.0),
            ("P95 降低了 20%", 20.0),
            ("CPU 下降 25%", 25.0),
            ("QPS 提升了 2 倍", 100.0),
            ("P95 从 200ms 降到 120ms", 40.0),
        ):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertAlmostEqual(claims[0]["claimed_gain_pct"], expect, places=6, msg=text)
        # 方向矛盾：P95 变大是变差，不能解释为改善
        bad = core.extract_perf_claims("P95 提升 30%")
        self.assertEqual(len(bad), 1)
        self.assertIsNone(bad[0]["claimed_gain_pct"])

    # --- 回归：动词与数值间词尾（了/约/达到/将近/超过/降到了） ---

    def test_foler_percent_le_30(self):
        # 反例回归①："性能提升了 30%" 必须识别为 percent 30%
        claims = core.extract_perf_claims("性能提升了 30%")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["kind"], "percent")
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 30.0, places=6)

    def test_foler_percent_le_no_space_and_period(self):
        # 无空格 + 句末句号（主控反例原始输入形态）
        claims = core.extract_perf_claims("性能提升了30%。")
        self.assertEqual(len(claims), 1)
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 30.0, places=6)

    def test_foler_lower_better_le(self):
        # 回归④："延迟降低了20%" 识别（lower_better 动词 + 了 + 无空格）
        claims = core.extract_perf_claims("延迟降低了20%")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["kind"], "percent")
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 20.0, places=6)

    def test_foler_fold_le(self):
        # "提速了2倍" 识别为 fold 100%
        claims = core.extract_perf_claims("提速了2倍")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["kind"], "fold")
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 100.0, places=6)

    def test_foler_from_to_dao_le(self):
        # 回归⑥："p95 从 200ms 降到了 120ms" 识别 40%
        claims = core.extract_perf_claims("p95 从 200ms 降到了 120ms")
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["kind"], "from_to")
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 40.0, places=6)

    def test_foler_approx_words(self):
        # 约/达到/超过/将近 词尾（可叠用"提升了约"）
        for text, expect in (
            ("性能提升了约 30%", 30.0),
            ("性能提升了达到 30%", 30.0),
            ("性能提升了超过 30%", 30.0),
            ("响应时间缩短了将近 15%", 15.0),
        ):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertAlmostEqual(claims[0]["claimed_gain_pct"], expect, places=6, msg=text)

    def test_negation_inside_match_excluded(self):
        # 匹配内部否定（"没有/并未"在动词前、匹配起点之后）同样排除
        for text in ("性能没有提升30%", "性能并未提升 30%", "延迟没有降低 20%"):
            self.assertEqual(core.extract_perf_claims(text), [], text)

    def test_claim_audit_foler_le_supported(self):
        # 回归①端到端：max>=31 时 "性能提升了 30%" -> SUPPORTED
        if self.max_claim < 31.0:
            self.skipTest("当前证据 max_claimable < 31，SUPPORTED 前提不成立")
        r = self._claim("性能提升了 30%")
        self.assertEqual(r["overall"], "SUPPORTED")
        self.assertAlmostEqual(r["claims"][0]["claimed_gain_pct"], 30.0, places=6)

    def test_claim_audit_foler_le_90_overclaim(self):
        # 回归②端到端："性能提升了 90%" -> OVERCLAIM（90 > max+1pp）
        r = self._claim("性能提升了 90%")
        self.assertEqual(r["overall"], "OVERCLAIM")
        self.assertAlmostEqual(r["claims"][0]["claimed_gain_pct"], 90.0, places=6)
        self.assertIn("超过证据 95% CI 下界可支持上限", r["claims"][0]["reason"])

    def test_evidence_block_numbers_not_misread(self):
        comment = core.make_evidence_comment(self.bundle)
        text = comment + "\n本次优化效果很好"
        self.assertEqual(core.extract_perf_claims(text), [])

    def test_corrected_claim_contains_cap(self):
        r = self._claim("性能提升 90%")
        self.assertIn(f"{self.max_claim:.2f}%", r["corrected_claim"])
        self.assertIn("evidence_id", r["corrected_claim"])

    def test_bad_evidence_schema_success_false(self):
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": {"foo": 1}}))
        self.assertFalse(r["success"])
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": "not-a-dict"}))
        self.assertFalse(r["success"])

    def test_audit_output_with_evidence_bundle_field_accepted(self):
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%",
                                      "evidence": {"evidence_bundle": self.bundle}}))
        self.assertTrue(r["success"])
        self.assertEqual(r["overall"], "SUPPORTED")

    def test_does_not_trust_bundle_verdict(self):
        # bundle 内伪造 verdict=PROVEN 但数据实为回归 -> 重算后应判 UNSUPPORTED
        b = dict(self.bundle)
        b["before"] = [60.0] * 10
        b["after"] = [100.0] * 10
        b["verdict"] = "PROVEN"  # 伪造字段
        r = run_async(self.t3.invoke({"claim_text": "性能提升 30%", "evidence": b}))
        self.assertEqual(r["evidence"]["verdict"], "REGRESSION")
        self.assertEqual(r["overall"], "UNSUPPORTED")


# ---------------------------------------------------------------------------
# Rail
# ---------------------------------------------------------------------------


class _FakeResp:
    def __init__(self, content, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls


class _FakeInputs:
    def __init__(self, response):
        self.response = response


class _FakeCtx:
    def __init__(self, content, extra=None, tool_calls=None):
        self.inputs = _FakeInputs(_FakeResp(content, tool_calls))
        self.extra = extra if extra is not None else {}
        self.force_finish_payload = None

    def request_force_finish(self, result):
        self.force_finish_payload = result


class TestPerfEvidenceRail(unittest.TestCase):
    def setUp(self):
        rail_mod = _load_module(_INNER / "rails" / "perf_evidence_rail.py", "rail_mod")
        self.PerfEvidenceRail = rail_mod.PerfEvidenceRail
        self.bundle = _proven_bundle()
        self.audit = core.audit_bundle(self.bundle)
        self.comment = core.make_evidence_comment(self.bundle)

    def test_is_agentrail_and_callbacks(self):
        rail = self.PerfEvidenceRail()
        self.assertIsInstance(rail, AgentRail)
        self.assertEqual(rail.priority, 85)
        cbs = rail.get_callbacks()
        self.assertIn(AgentCallbackEvent.AFTER_MODEL_CALL, cbs)
        self.assertIsNone(rail.last_audit)

    def test_pass_with_valid_comment(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("本次优化后性能提升 30%。" + self.comment)
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertEqual(rail.last_audit["status"], "PASS")
        self.assertEqual(rail.last_audit["claims"], 1)
        self.assertTrue(rail.last_audit["evidence_ids"])
        self.assertFalse(ctx.extra["perf_evidence_rail"]["blocked"])

    def test_block_without_evidence_payload_fields(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30%")
        run_async(rail.after_model_call(ctx))
        p = ctx.force_finish_payload
        self.assertIsNotNone(p)
        self.assertIn("已拦截整段回复", p["output"])
        self.assertIn("perf-evidence", p["output"])
        self.assertEqual(p["result_type"], "answer")
        self.assertTrue(p["perf_evidence_blocked"])
        self.assertEqual(p["reason"], "unsupported_performance_claim")
        self.assertIn("perf_protocol_build", p["required_action"])
        self.assertEqual(p["violations"][0]["status"], "missing_evidence")
        self.assertEqual(rail.last_audit["status"], "BLOCKED")

    def test_does_not_trust_forged_verdict_fields(self):
        # 回归：bundle/audit 输出自带 verdict=PROVEN 不可信，Rail 必须重算后拦截
        import copy
        bad_bundle = copy.deepcopy(self.bundle)
        bad_bundle["after"] = list(bad_bundle["before"])  # 无改善 -> 重算应 INCONCLUSIVE
        bad_bundle["verdict"] = "PROVEN"
        bad_bundle["max_claimable_gain_pct"] = 99.0
        comment = core.make_evidence_comment(bad_bundle)
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30%。" + comment)
        run_async(rail.after_model_call(ctx))
        self.assertIsNotNone(ctx.force_finish_payload)
        forged_audit = {
            "success": True, "verdict": "PROVEN", "max_claimable_gain_pct": 99.0,
            "evidence_bundle": bad_bundle,
        }
        ctx2 = _FakeCtx("性能提升 30%。", extra={"perf_ab_evidence": forged_audit})
        run_async(rail.after_model_call(ctx2))
        self.assertIsNotNone(ctx2.force_finish_payload)

    def test_block_overclaim(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("提速 2 倍 " + self.comment)
        run_async(rail.after_model_call(ctx))
        self.assertIsNotNone(ctx.force_finish_payload)
        self.assertEqual(ctx.force_finish_payload["violations"][0]["status"], "overclaim")

    # --- 回归③：词尾形态（了）在 Rail 中的放行/拦截 ---

    def test_foler_le_with_valid_comment_pass(self):
        # "性能提升了30%" + 合法证据注释 -> 放行（此前因词尾漏识别而 SKIPPED/不触发）
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升了30%。" + self.comment)
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertEqual(rail.last_audit["status"], "PASS")
        self.assertEqual(rail.last_audit["claims"], 1)
        self.assertTrue(rail.last_audit["evidence_ids"])

    def test_foler_le_without_evidence_block(self):
        # "性能提升了 30%" 无证据 -> 拦截（missing_evidence）
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升了 30%")
        run_async(rail.after_model_call(ctx))
        p = ctx.force_finish_payload
        self.assertIsNotNone(p)
        self.assertEqual(p["reason"], "unsupported_performance_claim")
        self.assertEqual(p["violations"][0]["status"], "missing_evidence")
        self.assertAlmostEqual(p["violations"][0]["claimed_gain_pct"], 30.0, places=6)

    def test_foler_le_90_with_evidence_overclaim_block(self):
        # "提升了90%" + 合法证据（max≈39.25）-> 拦截（overclaim）
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升了90% " + self.comment)
        run_async(rail.after_model_call(ctx))
        p = ctx.force_finish_payload
        self.assertIsNotNone(p)
        self.assertEqual(p["violations"][0]["status"], "overclaim")
        self.assertAlmostEqual(p["violations"][0]["claimed_gain_pct"], 90.0, places=6)

    def test_block_inconclusive_evidence(self):
        proto = _protocol()["protocol"]
        inc = {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
               "before": [100.0, 80.0, 120.0, 90.0, 110.0, 85.0, 115.0, 95.0, 105.0, 100.0],
               "after": [101.0, 79.0, 121.0, 89.0, 111.0, 84.0, 116.0, 94.0, 106.0, 102.0],
               "output_hash_before": "h", "output_hash_after": "h",
               "environment_id": proto["environment_id"], "input_hash": proto["input_hash"],
               "warmup_completed": True}
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30% " + core.make_evidence_comment(inc))
        run_async(rail.after_model_call(ctx))
        self.assertIsNotNone(ctx.force_finish_payload)
        self.assertEqual(ctx.force_finish_payload["violations"][0]["status"], "unsupported_evidence")

    def test_extra_injection_valid_evidence_pass(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30%", extra={"perf_ab_evidence": {"evidence_bundle": self.bundle}})
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertEqual(rail.last_audit["status"], "PASS")

    def test_corrupt_comment_blocks(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30% <!-- perf-evidence {broken json -->")
        run_async(rail.after_model_call(ctx))
        self.assertIsNotNone(ctx.force_finish_payload)
        self.assertEqual(ctx.force_finish_payload["violations"][0]["status"], "invalid_evidence")

    def test_no_quant_claim_variants_skip(self):
        rail = self.PerfEvidenceRail()
        for text in ("今天天气不错", "目标是性能提升 30%", "我不认为速度提升 30%",
                     "库存提升 30%", "没有显著提升", "我不认为性能提升了 30%",
                     "性能没有提升30%", "性能并未提升 30%"):
            rail.last_audit = None
            ctx = _FakeCtx(text)
            run_async(rail.after_model_call(ctx))
            self.assertIsNone(ctx.force_finish_payload, text)
            self.assertEqual(rail.last_audit, {"status": "SKIPPED_NO_CLAIM"}, text)

    def test_strict_false_would_block_only(self):
        rail = self.PerfEvidenceRail(strict=False)
        ctx = _FakeCtx("性能提升 30%")
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertEqual(rail.last_audit["status"], "WOULD_BLOCK")
        self.assertFalse(ctx.extra["perf_evidence_rail"]["blocked"])

    def test_empty_content_and_tool_calls_skip(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("")
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertIsNone(rail.last_audit)
        ctx = _FakeCtx("", tool_calls=[object()])
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)

    def test_exception_strict_true_fail_closed(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30% " + self.comment)
        with mock.patch.object(core, "audit_bundle", side_effect=RuntimeError("boom")):
            run_async(rail.after_model_call(ctx))
        p = ctx.force_finish_payload
        self.assertIsNotNone(p)
        self.assertEqual(p["reason"], "audit_error")
        self.assertIn("组件异常", p["output"])
        self.assertTrue(p["perf_evidence_blocked"])
        self.assertEqual(rail.last_audit["status"], "ERROR")

    def test_exception_strict_false_no_block(self):
        rail = self.PerfEvidenceRail(strict=False)
        ctx = _FakeCtx("性能提升 30% " + self.comment)
        with mock.patch.object(core, "audit_bundle", side_effect=RuntimeError("boom")):
            run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)
        self.assertEqual(rail.last_audit["status"], "ERROR")
        self.assertFalse(ctx.extra["perf_evidence_rail"]["blocked"])

    def test_fallback_message_override(self):
        rail = self.PerfEvidenceRail(fallback_message="自定义兜底文案")
        ctx = _FakeCtx("性能提升 30%")
        run_async(rail.after_model_call(ctx))
        self.assertTrue(ctx.force_finish_payload["output"].startswith("自定义兜底文案"))

    def test_extra_candidate_bare_bundle_accepted(self):
        rail = self.PerfEvidenceRail()
        ctx = _FakeCtx("性能提升 30%", extra={"perf_ab_evidence": self.bundle})
        run_async(rail.after_model_call(ctx))
        self.assertIsNone(ctx.force_finish_payload)


# ---------------------------------------------------------------------------
# 确定性 / 无网络 / 示例文件
# ---------------------------------------------------------------------------


class TestDeterminismAndHygiene(unittest.TestCase):
    def test_triple_call_byte_identical(self):
        b = _proven_bundle()
        outs = [core.canonical_json(core.audit_bundle(b)) for _ in range(3)]
        self.assertEqual(outs[0], outs[1])
        self.assertEqual(outs[1], outs[2])
        proto_outs = [core.canonical_json(_protocol(seed=99)["protocol"]) for _ in range(3)]
        self.assertEqual(len(set(proto_outs)), 1)

    def test_no_network_access(self):
        def _deny(*a, **k):
            raise AssertionError("测试期间不允许网络访问")
        with mock.patch.object(socket, "socket", _deny), mock.patch.object(socket, "create_connection", _deny):
            core.build_protocol({"workload_id": "w", "metric": "m", "unit": "u",
                                 "direction": "lower_better", "samples": 10, "input_hash": "h"})
            core.audit_bundle(_proven_bundle())
            core.extract_perf_claims("性能提升 30%")

    def test_examples_are_real_tool_outputs(self):
        ex_dir = _INNER / "examples"
        for fname in ("protocol_latency.json", "audit_proven.json", "claim_overstated.json"):
            path = ex_dir / fname
            self.assertTrue(path.is_file(), fname)
            data = json.loads(path.read_text(encoding="utf-8"))
            for key in ("name", "tool", "input", "output"):
                self.assertIn(key, data)
            self.assertTrue(data["output"]["success"])
        p = json.loads((ex_dir / "protocol_latency.json").read_text(encoding="utf-8"))
        self.assertEqual(p["tool"], "perf_protocol_build")
        a = json.loads((ex_dir / "audit_proven.json").read_text(encoding="utf-8"))
        self.assertEqual(a["output"]["verdict"], "PROVEN")
        c = json.loads((ex_dir / "claim_overstated.json").read_text(encoding="utf-8"))
        self.assertEqual(c["output"]["overall"], "OVERCLAIM")

    def test_no_absolute_local_paths_in_package(self):
        bad_patterns = (r"C:\\Users\\", r"C:/Users/", r"C:\\ai\\", "C:/ai/")
        for py in list((_INNER / "lib").glob("*.py")) + list((_INNER / "tools").glob("*.py")) + list((_INNER / "rails").glob("*.py")):
            text = py.read_text(encoding="utf-8")
            for pat in bad_patterns:
                self.assertNotIn(pat, text, f"{py.name} 含本机绝对路径 {pat}")


class TestRound1AuditRegressions(unittest.TestCase):
    """红队第 1 轮发现并确认的 B 插件回归用例。"""

    def test_one_sided_unit_not_silently_computed(self):
        for text in ("延迟从 2 降到 120ms", "延迟从 200ms 降到 120"):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertIsNone(claims[0]["claimed_gain_pct"], text)
        # 两侧都无单位（同量纲假设）仍按原值计算
        both_none = core.extract_perf_claims("延迟从 200 降到 120")[0]
        self.assertAlmostEqual(both_none["claimed_gain_pct"], 40.0, places=6)

    def test_spaced_modifier_words(self):
        for text, expect in (
            ("性能提升了 约 30%", 30.0),
            ("性能提升了 达到 30%", 30.0),
            ("性能提升了 超过 25%", 25.0),
        ):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertAlmostEqual(claims[0]["claimed_gain_pct"], expect, places=6, msg=text)

    def test_collection_template_items_independent(self):
        r = _protocol(samples=5)
        tpl = r["collection_template"]
        tpl["before"][0]["metric"] = "latency"
        tpl["after"][0]["metric"] = "latency"
        self.assertTrue(all(x["metric"] is None for x in tpl["before"][1:]))
        self.assertTrue(all(x["metric"] is None for x in tpl["after"][1:]))


class TestRound2AuditRegressions(unittest.TestCase):
    """第 2 轮红队发现并确认的 B 插件回归用例。"""

    def _bundle(self, before, after, **proto_over):
        proto = _protocol(**proto_over)["protocol"]
        return {"schema": core.EVIDENCE_SCHEMA, "protocol": proto,
                "before": before, "after": after,
                "output_hash_before": "h", "output_hash_after": "h",
                "environment_id": proto["environment_id"],
                "input_hash": proto["input_hash"], "warmup_completed": True}

    def test_paired_bootstrap_preserves_pairing(self):
        before = [100.0, 90.0, 110.0, 95.0, 105.0, 85.0, 115.0, 100.0, 120.0, 80.0]
        after = [x * 0.9 for x in before]
        r = core.audit_bundle(self._bundle(before, after))
        self.assertEqual(r["verdict"], "PROVEN")
        self.assertAlmostEqual(r["ci95_pct"][0], 10.0, places=4)
        self.assertAlmostEqual(r["max_claimable_gain_pct"], 10.0, places=4)

    def test_from_to_and_speed_direction_contradiction(self):
        for text in ("延迟从 100ms 涨到 110ms", "吞吐从 1000 降到 800 qps",
                     "响应速度降低 30%", "速度下降 30%"):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertIsNone(claims[0]["claimed_gain_pct"], text)

    def test_non_perf_context_does_not_drop_real_claim(self):
        claims = core.extract_perf_claims("延迟降低了 30%，同时节省了大量成本")
        self.assertEqual(len(claims), 1)
        self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 30.0)
        self.assertEqual(core.extract_perf_claims("性能测试覆盖率提升了 30%"), [])

    def test_hedge_single_chars_do_not_false_suppress(self):
        for text in ("按需求优化后，延迟降低了 30%",
                     "模拟生产环境后，延迟降低了 30%",
                     "未修改任何业务逻辑，延迟降低了 30%"):
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertAlmostEqual(claims[0]["claimed_gain_pct"], 30.0)
        self.assertEqual(core.extract_perf_claims("目标提升 30%"), [])

    def test_claim_format_variants(self):
        cases = [
            ("性能提升了 **30%**", 30.0),
            ("延迟降低了 `30%`", 30.0),
            ("本次优化提速 30%", 30.0),
            ("p95 从 200ms 降至 120ms", 40.0),
            ("延迟降低了 30-40%", 40.0),
            ("延迟降低了 30％", 30.0),
            ("延迟降低了\n30%", 30.0),
        ]
        for text, expect in cases:
            claims = core.extract_perf_claims(text)
            self.assertEqual(len(claims), 1, text)
            self.assertAlmostEqual(claims[0]["claimed_gain_pct"], expect, places=4, msg=text)

    def test_malformed_protocol_no_exception(self):
        base = self._bundle([100.0] * 10, [90.0] * 10)
        p = dict(base["protocol"])
        b = dict(base); b["protocol"] = {**p, "pass_criteria": None}
        self.assertFalse(core.audit_bundle(b)["success"])
        b = dict(base); b["protocol"] = {**p, "pass_criteria": {"min_relative_gain": -1.0}}
        self.assertFalse(core.audit_bundle(b)["success"])
        b = dict(base); b["protocol"] = {**p, "bootstrap_iterations": 10 ** 9}
        self.assertFalse(core.audit_bundle(b)["success"])
        b = dict(base); b["protocol"] = {**p, "extra": {1, 2}}
        self.assertFalse(core.audit_bundle(b)["success"])
        b = dict(base); b["before"] = [10 ** 400] * 10
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "INVALID_SAMPLE_VALUE"))
        b = dict(base); b["before"] = [object()] * 10
        r = core.audit_bundle(b)
        self.assertEqual((r["verdict"], r["reason_code"]), ("INVALID", "INVALID_SAMPLE_VALUE"))

    def test_inconclusive_corrected_claim_does_not_recommend_positive_claim(self):
        before = [100.0, 101.0, 99.0, 100.5, 99.5, 100.0, 101.5, 99.0, 100.0, 100.5]
        after = [95.0, 96.0, 94.0, 95.5, 94.5, 95.0, 96.5, 94.0, 95.0, 95.5]
        b = self._bundle(before, after, min_relative_gain=0.5)
        t3 = _load_module(_INNER / "tools" / "perf_claim_audit.py", "t_ca_r2").PerfClaimAuditTool()
        r = run_async(t3.invoke({"claim_text": "性能提升 30%", "evidence": b}))
        self.assertEqual(r["overall"], "UNSUPPORTED")
        self.assertIn("不得宣称", r["corrected_claim"])
        self.assertNotIn("实测中位数改善约 4", r["corrected_claim"])


if __name__ == "__main__":
    unittest.main(verbosity=2)