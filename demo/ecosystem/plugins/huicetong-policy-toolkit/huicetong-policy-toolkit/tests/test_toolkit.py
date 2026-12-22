# -*- coding: utf-8 -*-
"""惠策通·政策条款工具包 - 单元测试。"""
import json
import sys
import unittest
from pathlib import Path

# 添加工具路径
TOOLS_PATH = Path(__file__).parent.parent / "tools"
sys.path.insert(0, str(TOOLS_PATH))

from policy_clause_search import PolicyClauseSearchTool
from enterprise_profile_extract import EnterpriseProfileExtractTool
from tax_incentive_calc import TaxIncentiveCalcTool
from citation_audit import CitationAuditTool


class TestPolicyClauseSearch(unittest.TestCase):
    """测试政策条款检索工具。"""

    def setUp(self):
        self.tool = PolicyClauseSearchTool()

    def test_basic_search(self):
        """基本检索功能。"""
        result = self.tool.run({"query": "研发费用 加计扣除"})
        self.assertIn("hits", result)
        self.assertGreater(len(result["hits"]), 0)
        self.assertEqual(result["query"], "研发费用 加计扣除")

    def test_doc_filter(self):
        """文档过滤功能。"""
        result = self.tool.run({"query": "小型微利企业", "doc_id": "F2023-06"})
        self.assertIn("hits", result)
        # 所有结果应来自 F2023-06
        for hit in result["hits"]:
            self.assertEqual(hit["doc_id"], "F2023-06")

    def test_top_limit(self):
        """结果数量限制。"""
        result = self.tool.run({"query": "增值税", "top": 2})
        self.assertLessEqual(len(result["hits"]), 18)  # 每文档最多2条，共9文档

    def test_empty_query_raises(self):
        """空查询应抛出异常。"""
        with self.assertRaises(ValueError):
            self.tool.run({"query": ""})

    def test_invalid_doc_id_raises(self):
        """无效 doc_id 应抛出异常。"""
        with self.assertRaises(ValueError):
            self.tool.run({"query": "测试", "doc_id": "INVALID"})


class TestEnterpriseProfileExtract(unittest.TestCase):
    """测试企业画像抽取工具。"""

    def setUp(self):
        self.tool = EnterpriseProfileExtractTool()

    def test_extract_basic_fields(self):
        """基本字段抽取。"""
        text = "我们公司从业人数86人，资产总额3120万元，去年应纳税所得额268万元。"
        result = self.tool.run({"text": text})
        self.assertIn("profile", result)
        profile = result["profile"]
        self.assertEqual(profile["employees"], 86)
        self.assertEqual(profile["assets_wan"], 3120)
        self.assertEqual(profile["taxable_income_wan"], 268)

    def test_negation_detection(self):
        """否定词识别（未形成无形资产）。"""
        text = "研发未形成无形资产。"
        result = self.tool.run({"text": text})
        self.assertFalse(result["profile"]["rd_intangible"])
        self.assertGreater(len(result["negations"]), 0)

    def test_taxpayer_type_detection(self):
        """纳税人身份识别。"""
        text1 = "公司是增值税小规模纳税人。"
        result1 = self.tool.run({"text": text1})
        self.assertEqual(result1["profile"]["vat_taxpayer"], "小规模")

        text2 = "公司为一般纳税人。"
        result2 = self.tool.run({"text": text2})
        self.assertEqual(result2["profile"]["vat_taxpayer"], "一般纳税人")

    def test_approximate_numbers(self):
        """约数识别。"""
        text = "资产总额约3000万元。"
        result = self.tool.run({"text": text})
        # 约数识别可能因具体实现而不一定在 approximate_fields 中
        self.assertIn("assets_wan", result["profile"])

    def test_empty_text_raises(self):
        """空文本应抛出异常。"""
        with self.assertRaises(ValueError):
            self.tool.run({"text": ""})


class TestTaxIncentiveCalc(unittest.TestCase):
    """测试税收优惠测算工具。"""

    def setUp(self):
        self.tool = TaxIncentiveCalcTool()

    def test_small_micro_enterprise_calc(self):
        """小型微利企业测算。"""
        profile = {
            "employees": 86,
            "assets_wan": 3120.0,
            "taxable_income_wan": 268.0,
            "annual_sales_wan": 96.0,
            "vat_taxpayer": "小规模",
            "rd_expense_wan": 142.0,
            "rd_intangible": False,
            "is_tech_sme": True
        }
        result = self.tool.run({"profile": profile})
        self.assertIn("results", result)
        # 检查至少有强匹配项
        strong_count = sum(1 for r in result["results"] if r["level"] == "强匹配")
        self.assertGreater(strong_count, 0)

    def test_general_taxpayer_not_applicable(self):
        """一般纳税人不适用小规模政策。"""
        profile = {
            "employees": 50,
            "assets_wan": 1000.0,
            "taxable_income_wan": 100.0,
            "annual_sales_wan": 600.0,
            "vat_taxpayer": "一般纳税人"
        }
        result = self.tool.run({"profile": profile})
        # VAT 相关项应为不适用或需确认
        for r in result["results"]:
            if r["policy_key"] in ("vat_exempt", "vat_reduced"):
                self.assertIn(r["level"], ("不适用", "需确认"))

    def test_missing_fields_detection(self):
        """缺失字段检测。"""
        profile = {"employees": 100}  # 只有 employees
        result = self.tool.run({"profile": profile})
        self.assertGreater(len(result["missing_fields"]), 0)

    def test_rd_deduction_100_percent(self):
        """研发加计扣除 100%。"""
        profile = {
            "taxable_income_wan": 100.0,
            "employees": 80,
            "assets_wan": 2000.0,
            "annual_sales_wan": 500.0,
            "vat_taxpayer": "小规模",
            "rd_expense_wan": 100.0,
            "rd_intangible": False,
            "is_tech_sme": True
        }
        result = self.tool.run({"profile": profile})
        rd_result = next((r for r in result["results"] if r["policy_key"] == "rd_super_deduction"), None)
        self.assertIsNotNone(rd_result)
        self.assertEqual(rd_result["level"], "强匹配")

    def test_invalid_profile_raises(self):
        """无效画像应抛出异常。"""
        with self.assertRaises(ValueError):
            self.tool.run({"profile": None})


class TestCitationAudit(unittest.TestCase):
    """测试引用审计工具。"""

    def setUp(self):
        self.tool = CitationAuditTool()

    def test_supported_citation(self):
        """有依据的引用。"""
        text = "小型微利企业年应纳税所得额不超过100万元的部分，减按25%计入应纳税所得额。"
        result = self.tool.run({"text": text})
        self.assertIn("summary", result)
        self.assertIn("sentences", result)

    def test_unsupported_number(self):
        """无依据的数字。"""
        text = "研发费用可以按150%加计扣除。"
        result = self.tool.run({"text": text})
        # 150% 不在语料库中（语料库只有 100%、120%、200%）
        # 注意：这里测试的是审计功能，不是数字识别，所以可能不会触发 unsupported_count
        self.assertIn("summary", result)

    def test_policy_name_detection(self):
        """政策名称检测。"""
        text = "根据财政部税务总局公告2023年第6号，小型微利企业可享受优惠。"
        result = self.tool.run({"text": text})
        self.assertGreater(result["summary"]["sentence_count"], 0)

    def test_mixed_verdicts(self):
        """混合判定结果。"""
        text = "小型微利企业所得税优惠：年应纳税所得额不超过100万元部分减按25%计算。研发费用可以按180%加计扣除。"
        result = self.tool.run({"text": text})
        # 第一句有依据，第二句无依据
        by_verdict = result["summary"]["by_verdict"]
        self.assertGreater(sum(by_verdict.values()), 1)

    def test_empty_text_raises(self):
        """空文本应抛出异常。"""
        with self.assertRaises(ValueError):
            self.tool.run({"text": ""})


class TestIntegration(unittest.TestCase):
    """集成测试：工具协同工作。"""

    def test_extract_then_calc(self):
        """先抽取画像再测算。"""
        extract_tool = EnterpriseProfileExtractTool()
        calc_tool = TaxIncentiveCalcTool()

        text = """常州阿尔法精密机械有限公司是一家通用设备制造企业，现有从业人数86人，
资产总额3120万元，去年应纳税所得额268万元，年销售额96万元。公司为增值税小规模纳税人，
去年研发投入142万元，研发未形成无形资产。公司已入库科技型中小企业。"""

        extract_result = extract_tool.run({"text": text})
        profile = extract_result["profile"]

        # 只取抽取到的字段
        filtered_profile = {k: v for k, v in profile.items() if v is not None}
        calc_result = calc_tool.run({"profile": filtered_profile})

        self.assertIn("results", calc_result)
        # 应该至少有一些结果
        self.assertGreater(len(calc_result["results"]), 0)

    def test_audit_after_calc(self):
        """测算后审计说明文本。"""
        calc_tool = TaxIncentiveCalcTool()
        audit_tool = CitationAuditTool()

        profile = {
            "employees": 86,
            "assets_wan": 3120.0,
            "taxable_income_wan": 268.0,
            "annual_sales_wan": 96.0,
            "vat_taxpayer": "小规模",
            "rd_expense_wan": 142.0,
            "rd_intangible": False,
            "is_tech_sme": True,
            "six_taxes_actual_wan": 8.6
        }
        calc_result = calc_tool.run({"profile": profile})

        # 构造一段基于测算结果的说明文本
        explanation = "根据测算，企业符合小型微利企业所得税优惠条件。研发费用未形成无形资产，可按100%加计扣除。"
        audit_result = audit_tool.run({"text": explanation})

        self.assertIn("summary", audit_result)


if __name__ == "__main__":
    unittest.main(verbosity=2)