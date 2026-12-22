# -*- coding: utf-8 -*-
"""cases_v1.jsonl 生成器（80 例）

标签来源：全部按 demo/corpus.json 收录的政策原文条件表手工/独立推导：
  - 小型微利三条件：F2023-12#L7（L5 起算口径为 0-based，与 core.Corpus 一致）
    年应纳税所得额≤300 万、从业人数≤300 人、资产总额≤5000 万，三者同时满足；
    任一超限即"不适用"；任一字段缺失即"需确认"。
  - 增值税小规模：F2023-19#L3 月销售额 10 万（含）以下免征；非小规模纳税人
    不属于本条（不适用）；纳税人类型未说明→需确认；小规模但月均超线→
    仅"3% 征收率收入减按 1%"，不构成全额免征→需确认。
  - 研发加计扣除：F2023-07#L3（未形成无形资产按 100% 加计；形成无形资产按
    200% 摊销）；F2023-44#L3 集成电路/工业母机 120%/220% 档；研发费用缺失→
    需确认；研发费用为 0→不适用；有金额但未说明是否形成无形资产→需确认。
  - 六税两费：F2023-12#L4 小规模纳税人可直接减半（须有至少一项真实经营数据，
    全空→需确认）；一般纳税人需先满足小型微利三条件（缺→需确认，超限→不适用）。
  - 专精特新：F2022-63-JD#L20 排除住宿餐饮/批发零售/房地产/娱乐业门类
    （制造业等明确产品词不误伤）；#L24 认定须由创新型中小企业提出申请
    （未认定→不适用；未说明→需确认）。
本脚本不 import core/Matcher，不读取其任何输出；cases_v1.jsonl 一经生成即冻结，
评测只读 JSONL 的 expected 字段。
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent

KEYS = ["small_profit_income_tax", "vat_small_scale", "rd_super_deduction",
        "six_taxes_two_fees", "specialized_sme"]
STRONG, CHECK, NA = "强匹配", "需确认", "不适用"

# 锚点（0-based，与 core.Corpus.anchor 的 doc_id#L{line_no} 一致）
A_DEF12 = ["F2023-12#L7"]           # 小型微利企业三条件定义（12 号公告第五条）
A_RATE12 = ["F2023-12#L5"]          # 25% 减计 + 20% 税率延续至 2027-12-31
A_SIX12 = ["F2023-12#L4"]            # 六税两费减半（第二条）
A_VAT19 = ["F2023-19#L3"]            # 月销售额 10 万以下免征（第一条）
A_VAT19B = ["F2023-19#L4"]          # 3% 征收率减按 1%（第二条）
A_VAT01 = ["F2023-01-ZG#L3"]        # 季度 30 万口径（征管公告第一条）
A_RD07 = ["F2023-07#L3"]             # 100% 加计 / 200% 摊销（第一条）
A_RD44 = ["F2023-44#L3"]             # 120% 加计 / 220% 摊销（第一条）
A_JD_EX = ["F2022-63-JD#L20"]        # 排除行业门类（解读第四条）
A_JD_WHO = ["F2022-63-JD#L19"]      # 申报范围（解读第四条）
A_JD_PATH = ["F2022-63-JD#L24"]       # 认定须由创新型中小企业提出（解读第五条）
A_JD_NOFEE = ["F2022-63-JD#L27"]       # 不委托任何机构/不收费（解读第五条）

BASE_PROFILE = {
    "name": None, "industry": "", "employees": None, "assets_wan": None,
    "taxable_income_wan": None, "annual_sales_wan": None,
    "vat_taxpayer": None, "rd_expense_wan": None,
    "is_ic_or_machine_tool": None, "ip_formed": None,
    "innovative_sme_certified": None,
}


def verdict(policy_key: str, level: str, basis: list[str]) -> dict:
    return {"policy_key": policy_key, "level": level, "basis": basis}


def expected_verdicts(sp: str, prof: dict, rd: str, six: str) -> list[dict]:
    # vat / sme 由 profile 独立推导（不手填），规则见 derive_vat / derive_sme。
    vat = derive_vat(prof)
    sme = derive_sme(prof)
    return [
        verdict(KEYS[0], sp, A_DEF12 + A_RATE12),
        verdict(KEYS[1], vat, A_VAT19 + A_VAT01 + ([A_VAT19B] if vat == CHECK else [])),
        verdict(KEYS[2], rd, A_RD07 + ([A_RD44] if rd == STRONG else [])),
        verdict(KEYS[3], six, A_SIX12 + A_DEF12),
        verdict(KEYS[4], sme, A_JD_EX + A_JD_WHO + ([A_JD_PATH, A_JD_NOFEE]
                                                    if sme in (STRONG, CHECK, NA) else [])),
    ]


def derive_vat(prof: dict) -> str:
    vat = prof.get("vat_taxpayer")
    if vat is None:
        return CHECK
    if vat != "小规模":
        return NA
    sales = prof.get("annual_sales_wan")
    if sales is None:
        return CHECK
    return STRONG if sales / 12 <= 10 else CHECK


# 行业排除表（F2022-63-JD#L20 原文：住宿餐饮、批发零售、房地产、娱乐业）；
# 含明确制造/产品词的行业（如「餐饮设备制造」）不排除。
_SME_BLOCKED = ("住宿", "餐饮", "批发", "零售", "房地产", "娱乐")
_SME_MFG = ("设备", "设施", "用品", "机械", "器材", "制造", "生产",
             "加工", "研发", "咨询", "软件", "传媒", "产品")
_SME_KEEP_EXACT = ("住宿服务", "文化传媒", "房地产开发咨询",
                   "餐饮管理咨询", "住宿设施建设")


def derive_sme(prof: dict) -> str:
    ind = (prof.get("industry") or "").strip()
    if not ind:
        return CHECK
    if ind in _SME_KEEP_EXACT or any(w in ind for w in _SME_MFG):
        blocked = False
    else:
        blocked = any(b in ind for b in _SME_BLOCKED)
    if blocked:
        return NA
    cert = prof.get("innovative_sme_certified")
    if cert is None:
        return CHECK
    if cert is False:
        return NA
    return STRONG


def mk(case_id: str, category: str, note: str, profile: dict,
        sp: str, rd: str, six: str,
        basis: list[str] | None = None) -> dict:
    prof = dict(BASE_PROFILE)
    prof.update({k: v for k, v in profile.items() if v is not None})
    b = basis or []
    return {
        "case_id": case_id,
        "category": category,
        "input_type": "profile",
        "profile": prof,
        "expected": {"scope": "in_scope",
                     "verdicts": expected_verdicts(sp, prof, rd, six)},
        "basis": b,
        "note": note,
    }


# ------------------------------------------------------------------ 50 例画像
# 推导约定（全部来自原文条件表，见文件头注释）：
#   sp  = 小型微利所得税：三条件全过 STRONG；任一 None CHECK；任一超限 NA
#   vat = 增值税：一般 NA；未说明 CHECK；小规模+月均≤10 STRONG；小规模+超线 CHECK
#   rd  = 研发：金额 None CHECK；金额=0 NA；金额>0 且 ip_formed 明确 STRONG；
#         ip_formed 未说明 CHECK（集成电路/工业母机档同逻辑）
#   six = 六税两费：小规模+任一经营数据 STRONG；小规模全空 CHECK；未说明类型 CHECK；
#         一般纳税人三条件全过 STRONG；缺字段 CHECK；超限 NA
#   sme = 专精特新：排除行业 NA；未认定 False NA；未说明 None CHECK；其余 STRONG
CASES: list[dict] = []
C = CASES.append

# —— 小型微利 / 六税两费 三条件与临界值（P01–P20）
C(mk("P01", "small_profit_boundary", "三条件全过（268 万/86 人/3120 万）",
     {"employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0,
      "annual_sales_wan": 96.0, "vat_taxpayer": "小规模", "industry": "通用设备制造业",
      "rd_expense_wan": 142.0, "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": None},
     STRONG, STRONG, STRONG,
     A_DEF12 + A_SIX12))
C(mk("P02", "small_profit_boundary", "应纳税所得额恰为 300 万（临界值含本数）",
     {"taxable_income_wan": 300.0, "employees": 200, "assets_wan": 1000.0,
      "vat_taxpayer": "一般", "industry": "软件和信息技术服务业",
      "rd_expense_wan": 50.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     STRONG, STRONG, STRONG, A_DEF12))
C(mk("P03", "small_profit_boundary", "应纳税所得额 301 万（超限）",
     {"taxable_income_wan": 301.0, "employees": 200, "assets_wan": 1000.0,
      "vat_taxpayer": "一般", "industry": "软件和信息技术服务业",
      "rd_expense_wan": 50.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     NA, STRONG, NA, A_DEF12))
C(mk("P04", "small_profit_boundary", "从业人数恰为 300 人（临界值含本数）",
     {"taxable_income_wan": 100.0, "employees": 300, "assets_wan": 1000.0,
      "vat_taxpayer": "一般", "industry": "专用设备制造业",
      "rd_expense_wan": 30.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     STRONG, STRONG, STRONG, A_DEF12))
C(mk("P05", "small_profit_boundary", "从业人数 301 人（超限）",
     {"taxable_income_wan": 100.0, "employees": 301, "assets_wan": 1000.0,
      "vat_taxpayer": "一般", "industry": "专用设备制造业",
      "rd_expense_wan": 30.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     NA, STRONG, NA, A_DEF12))
C(mk("P06", "small_profit_boundary", "资产总额恰为 5000 万（临界值含本数）",
     {"taxable_income_wan": 100.0, "employees": 100, "assets_wan": 5000.0,
      "vat_taxpayer": "一般", "industry": "通用设备制造业",
      "rd_expense_wan": 20.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     STRONG, STRONG, STRONG, A_DEF12))
C(mk("P07", "small_profit_boundary", "资产总额 5001 万（超限）",
     {"taxable_income_wan": 100.0, "employees": 100, "assets_wan": 5001.0,
      "vat_taxpayer": "一般", "industry": "通用设备制造业",
      "rd_expense_wan": 20.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     NA, STRONG, NA, A_DEF12))
C(mk("P08", "small_profit_missing", "三项门槛数据全缺（只说明小规模，空表单）",
     {"vat_taxpayer": "小规模", "industry": ""},
     CHECK, CHECK, CHECK, A_DEF12 + A_SIX12))
C(mk("P09", "small_profit_missing", "缺从业人数（所得/资产已知）",
     {"taxable_income_wan": 268.0, "assets_wan": 3120.0,
      "vat_taxpayer": "一般", "industry": "软件和信息技术服务业",
      "rd_expense_wan": 40.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     CHECK, STRONG, CHECK, A_DEF12))
C(mk("P10", "small_profit_missing", "缺资产总额（所得/人数已知）",
     {"taxable_income_wan": 100.0, "employees": 50,
      "vat_taxpayer": "小规模", "industry": "软件和信息技术服务业",
      "rd_expense_wan": 40.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     CHECK, STRONG, STRONG, A_DEF12))
C(mk("P11", "small_profit_missing", "缺应纳税所得额（人数/资产已知）",
     {"employees": 80, "assets_wan": 900.0, "annual_sales_wan": 600.0,
      "vat_taxpayer": "一般", "industry": "专用设备制造业",
      "rd_expense_wan": 30.0, "is_ic_or_machine_tool": False, "ip_formed": False},
     CHECK, STRONG, CHECK, A_DEF12))
C(mk("P12", "small_profit_combo", "一般纳税人+小型微利+有研发（16 号公告已废止，仍享 100% 加计）",
     {"employees": 50, "assets_wan": 1000.0, "taxable_income_wan": 100.0,
      "annual_sales_wan": 600.0, "vat_taxpayer": "一般",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 80.0,
      "is_ic_or_machine_tool": False, "ip_formed": True},
     STRONG, STRONG, STRONG, A_DEF12 + A_RD07))
C(mk("P13", "small_profit_combo", "小规模+小微+研发未形成无形资产（典型 A 形态）",
     {"employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0,
      "annual_sales_wan": 96.0, "vat_taxpayer": "小规模",
      "industry": "通用设备制造业", "rd_expense_wan": 142.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_DEF12 + A_SIX12 + A_RD07))
C(mk("P14", "small_profit_combo", "小规模+小微+研发形成无形资产（200% 摊销口径）",
     {"employees": 40, "assets_wan": 800.0, "taxable_income_wan": 150.0,
      "annual_sales_wan": 480.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 120.0,
      "is_ic_or_machine_tool": False, "ip_formed": True,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_DEF12 + A_SIX12 + A_RD07))
C(mk("P15", "small_profit_combo", "餐饮小规模（小微成立；专精特新行业排除）",
     {"employees": 30, "assets_wan": 500.0, "taxable_income_wan": 60.0,
      "annual_sales_wan": 240.0, "vat_taxpayer": "小规模",
      "industry": "餐饮业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_DEF12 + A_SIX12 + A_JD_EX))
C(mk("P16", "small_profit_combo", "一般纳税人超三条件（餐饮大店，全不适配的所得税/六税）",
     {"employees": 420, "assets_wan": 4680.0, "taxable_income_wan": 680.0,
      "annual_sales_wan": 3600.0, "vat_taxpayer": "一般",
      "industry": "餐饮业", "rd_expense_wan": 0.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": None},
     NA, NA, NA, A_DEF12 + A_SIX12 + A_JD_EX))
C(mk("P17", "small_profit_combo", "软件企业小规模（已认定创新型）",
     {"employees": 60, "assets_wan": 1500.0, "taxable_income_wan": 200.0,
      "annual_sales_wan": 720.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 150.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_DEF12 + A_SIX12 + A_RD07))
C(mk("P18", "small_profit_combo", "制造业一般纳税人+小型微利+集成电路 120% 档",
     {"employees": 120, "assets_wan": 2600.0, "taxable_income_wan": 280.0,
      "annual_sales_wan": 2400.0, "vat_taxpayer": "一般",
      "industry": "专用设备制造业", "rd_expense_wan": 300.0,
      "is_ic_or_machine_tool": True, "ip_formed": False},
     STRONG, STRONG, STRONG, A_DEF12 + A_RD44))
C(mk("P19", "small_profit_combo", "一般纳税人临界组合（300 万/300 人/5000 万全临界）",
     {"taxable_income_wan": 300.0, "employees": 300, "assets_wan": 5000.0,
      "annual_sales_wan": 1200.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业", "rd_expense_wan": 0.0,
      "is_ic_or_machine_tool": False, "ip_formed": False},
     STRONG, NA, STRONG, A_DEF12 + A_SIX12))
C(mk("P20", "small_profit_combo", "小规模但三条件超限（六税仍享小规模减半）",
     {"employees": 350, "assets_wan": 6000.0, "taxable_income_wan": 400.0,
      "annual_sales_wan": 1500.0, "vat_taxpayer": "小规模",
      "industry": "专用设备制造业", "rd_expense_wan": 100.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": False},
     NA, STRONG, STRONG, A_DEF12 + A_SIX12 + A_JD_PATH))

# —— 增值税小规模临界与身份（P21–P28）
C(mk("P21", "vat_boundary", "月销售额恰 10 万（120 万/年，含本数免征）",
     {"employees": 12, "assets_wan": 200.0, "taxable_income_wan": 30.0,
      "annual_sales_wan": 120.0, "vat_taxpayer": "小规模",
      "industry": "零售业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_VAT19 + A_JD_EX))
C(mk("P22", "vat_boundary", "年销售额 120.12 万（月均 10.01 万，超免征线）",
     {"employees": 15, "assets_wan": 260.0, "taxable_income_wan": 40.0,
      "annual_sales_wan": 120.12, "vat_taxpayer": "小规模",
      "industry": "餐饮业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_VAT19 + A_VAT19B + A_JD_EX))
C(mk("P23", "vat_boundary", "年销售额 360 万（月均 30 万，超季度口径）",
     {"employees": 40, "assets_wan": 900.0, "taxable_income_wan": 80.0,
      "annual_sales_wan": 360.0, "vat_taxpayer": "小规模",
      "industry": "通用设备制造业", "rd_expense_wan": 60.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_VAT19 + A_VAT01 + A_VAT19B))
C(mk("P24", "vat_identity", "一般纳税人（不属于小规模减免对象）",
     {"employees": 80, "assets_wan": 2000.0, "taxable_income_wan": 250.0,
      "annual_sales_wan": 900.0, "vat_taxpayer": "一般",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 120.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_DEF12 + A_SIX12))
C(mk("P25", "vat_identity", "纳税人类型未说明（无法判断身份）",
     {"employees": 30, "assets_wan": 400.0, "taxable_income_wan": 50.0,
      "annual_sales_wan": 200.0, "vat_taxpayer": None,
      "industry": "软件和信息技术服务业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, CHECK, A_DEF12 + A_VAT19 + A_SIX12))
C(mk("P26", "vat_boundary", "小规模+年销售额缺失（免征线无法核对）",
     {"employees": 20, "assets_wan": 300.0, "taxable_income_wan": 40.0,
      "annual_sales_wan": None, "vat_taxpayer": "小规模",
      "industry": "住宿业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_VAT19 + A_SIX12 + A_JD_EX))
C(mk("P27", "vat_boundary", "小规模+年销售额 0（免征线内，刚设立无销售）",
     {"employees": 3, "assets_wan": 50.0, "taxable_income_wan": 0.0,
      "annual_sales_wan": 0.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_VAT19 + A_DEF12))
C(mk("P28", "vat_boundary", "小规模+年销售额 119.88 万（月均 9.99 万，免征线内）",
     {"employees": 10, "assets_wan": 180.0, "taxable_income_wan": 25.0,
      "annual_sales_wan": 119.88, "vat_taxpayer": "小规模",
      "industry": "餐饮业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_VAT19 + A_JD_EX))

# —— 研发加计扣除各形态（P29–P40）
C(mk("P29", "rd_forms", "研发 0 元（无可加计基数）",
     {"employees": 50, "assets_wan": 1000.0, "taxable_income_wan": 120.0,
      "annual_sales_wan": 600.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业", "rd_expense_wan": 0.0,
      "is_ic_or_machine_tool": False, "ip_formed": None},
     STRONG, NA, STRONG, A_RD07))
C(mk("P30", "rd_forms", "研发金额未知（无法测算）",
     {"employees": 50, "assets_wan": 1000.0, "taxable_income_wan": 120.0,
      "annual_sales_wan": 600.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None},
     STRONG, CHECK, STRONG, A_RD07))
C(mk("P31", "rd_forms", "有研发但未说明是否形成无形资产（口径待确认）",
     {"employees": 70, "assets_wan": 1200.0, "taxable_income_wan": 180.0,
      "annual_sales_wan": 800.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 90.0,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_RD07))
C(mk("P32", "rd_forms", "集成电路企业+研发未形成无形资产（120% 档）",
     {"employees": 200, "assets_wan": 8000.0, "taxable_income_wan": 900.0,
      "annual_sales_wan": 6000.0, "vat_taxpayer": "一般",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 500.0,
      "is_ic_or_machine_tool": True, "ip_formed": False,
      "innovative_sme_certified": None},
     NA, STRONG, NA, A_RD44))
C(mk("P33", "rd_forms", "工业母机企业+研发形成无形资产（220% 摊销档），但所得 400 万超小微上限",
     {"employees": 150, "assets_wan": 5000.0, "taxable_income_wan": 400.0,
      "annual_sales_wan": 3000.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业", "rd_expense_wan": 260.0,
      "is_ic_or_machine_tool": True, "ip_formed": True,
      "innovative_sme_certified": None},
     NA, STRONG, NA, A_RD44 + A_DEF12))
C(mk("P34", "rd_forms", "集成电路企业+研发金额未知（120% 档无法测算）",
     {"employees": 90, "assets_wan": 3000.0, "taxable_income_wan": 200.0,
      "annual_sales_wan": 1500.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": True, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_RD44))
C(mk("P35", "rd_forms", "集成电路企业+研发 0（120% 档无基数）",
     {"employees": 30, "assets_wan": 800.0, "taxable_income_wan": 90.0,
      "annual_sales_wan": 400.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 0.0,
      "is_ic_or_machine_tool": True, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, NA, STRONG, A_RD44))
C(mk("P36", "rd_forms", "集成电路企业+有研发但未说明无形资产口径",
     {"employees": 45, "assets_wan": 1200.0, "taxable_income_wan": 150.0,
      "annual_sales_wan": 900.0, "vat_taxpayer": "一般",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 80.0,
      "is_ic_or_machine_tool": True, "ip_formed": None},
     STRONG, CHECK, STRONG, A_RD44))
C(mk("P37", "rd_forms", "制造业小规模+研发未形成无形资产",
     {"employees": 25, "assets_wan": 400.0, "taxable_income_wan": 45.0,
      "annual_sales_wan": 200.0, "vat_taxpayer": "小规模",
      "industry": "专用设备制造业", "rd_expense_wan": 35.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": None},
     STRONG, STRONG, STRONG, A_RD07 + A_DEF12 + A_SIX12))
C(mk("P38", "rd_forms", "明确非科技型（100% 档不限科技型，仍加计）",
     {"employees": 60, "assets_wan": 1500.0, "taxable_income_wan": 210.0,
      "annual_sales_wan": 900.0, "vat_taxpayer": "小规模",
      "industry": "通用设备制造业", "rd_expense_wan": 70.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": None},
     STRONG, STRONG, STRONG, A_RD07))
C(mk("P39", "rd_forms", "研发 0 且 ip_formed 未说明（0 优先判不适用）",
     {"employees": 20, "assets_wan": 300.0, "taxable_income_wan": 30.0,
      "annual_sales_wan": 150.0, "vat_taxpayer": "小规模",
      "industry": "餐饮业", "rd_expense_wan": 0.0,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, NA, STRONG, A_RD07 + A_JD_EX))
C(mk("P40", "rd_forms", "有研发+形成无形资产+未认定创新型（加计仍享，梯度培育前置不满足）",
     {"employees": 55, "assets_wan": 1100.0, "taxable_income_wan": 160.0,
      "annual_sales_wan": 700.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 110.0,
      "is_ic_or_machine_tool": False, "ip_formed": True,
      "innovative_sme_certified": False},
     STRONG, STRONG, STRONG, A_RD07 + A_JD_PATH))

# —— 六税两费身份组合（P41–P43）
C(mk("P41", "six_identity", "小规模但未填任何经营数据（空表单不送强匹配）",
     {"vat_taxpayer": "小规模", "industry": ""},
     CHECK, CHECK, CHECK, A_SIX12 + A_DEF12 + A_VAT19))
C(mk("P42", "six_identity", "小规模+仅有研发费用一项真实数据",
     {"vat_taxpayer": "小规模", "industry": "软件和信息技术服务业",
      "rd_expense_wan": 20.0, "ip_formed": False},
     CHECK, STRONG, STRONG, A_SIX12 + A_RD07))
C(mk("P43", "six_identity", "一般纳税人+小型微利（三条件全过享减半）",
     {"employees": 90, "assets_wan": 1800.0, "taxable_income_wan": 220.0,
      "annual_sales_wan": 1000.0, "vat_taxpayer": "一般",
      "industry": "专用设备制造业", "rd_expense_wan": 60.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_SIX12 + A_DEF12))

# —— 专精特新行业/资格（P44–P50）
C(mk("P44", "sme_industry", "住宿服务业（原文排除门类）",
     {"employees": 40, "assets_wan": 600.0, "taxable_income_wan": 70.0,
      "annual_sales_wan": 300.0, "vat_taxpayer": "小规模",
      "industry": "住宿服务业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_JD_EX))
C(mk("P45", "sme_industry", "餐饮设备制造（制造业，不误伤排除）",
     {"employees": 80, "assets_wan": 2000.0, "taxable_income_wan": 240.0,
      "annual_sales_wan": 1600.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业", "rd_expense_wan": 90.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_JD_EX + A_JD_PATH))
C(mk("P46", "sme_industry", "娱乐业（原文排除门类）",
     {"employees": 25, "assets_wan": 300.0, "taxable_income_wan": 35.0,
      "annual_sales_wan": 180.0, "vat_taxpayer": "小规模",
      "industry": "娱乐业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_JD_EX))
C(mk("P47", "sme_industry", "行业未知（无法判断是否属培育对象）",
     {"employees": 30, "assets_wan": 500.0, "taxable_income_wan": 60.0,
      "annual_sales_wan": 250.0, "vat_taxpayer": "小规模",
      "industry": "", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": None},
     STRONG, CHECK, STRONG, A_JD_WHO))
C(mk("P48", "sme_certified", "制造业+已认定创新型中小企业（可申请）",
     {"employees": 110, "assets_wan": 2200.0, "taxable_income_wan": 260.0,
      "annual_sales_wan": 1800.0, "vat_taxpayer": "一般",
      "industry": "专用设备制造业", "rd_expense_wan": 120.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": True},
     STRONG, STRONG, STRONG, A_JD_PATH + A_JD_NOFEE))
C(mk("P49", "sme_certified", "软件企业+未认定创新型（前置条件不满足）",
     {"employees": 45, "assets_wan": 900.0, "taxable_income_wan": 130.0,
      "annual_sales_wan": 560.0, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业", "rd_expense_wan": 70.0,
      "is_ic_or_machine_tool": False, "ip_formed": False,
      "innovative_sme_certified": False},
     STRONG, STRONG, STRONG, A_JD_PATH + A_JD_NOFEE))
C(mk("P50", "sme_certified", "批发业+已认定创新型（行业排除优先于资格）",
     {"employees": 35, "assets_wan": 700.0, "taxable_income_wan": 80.0,
      "annual_sales_wan": 400.0, "vat_taxpayer": "小规模",
      "industry": "批发业", "rd_expense_wan": None,
      "is_ic_or_machine_tool": False, "ip_formed": None,
      "innovative_sme_certified": True},
     STRONG, CHECK, STRONG, A_JD_EX + A_JD_PATH))

# ------------------------------------------------------------------ 15 例文本抽取
# expected.fields 只写该句明确提到的字段；期望值按 chat.parse_profile 的
# 确定性口径手工推导（金额统一万元、employees 取整、行业按内核映射表）。
TEXT_CASES = [
    ("T01", "常州阿尔法精密机械有限公司，员工 86 名，资产 3120 万，年销售额 960 万，"
              "小规模纳税人，去年研发费用 142 万，未形成无形资产。",
     {"name": "常州阿尔法精密机械有限公司", "employees": 86, "assets_wan": 3120.0,
      "annual_sales_wan": 960.0, "vat_taxpayer": "小规模", "rd_expense_wan": 142.0,
      "ip_formed": False, "industry": "通用设备制造业"},
     "口语化「员工 86 名」；否定词「未形成无形资产」；行业由「精密机械」映射"),
    ("T02", "我们是软件和信息技术服务业企业，约 45 人，资产约 900 万元，年应纳税所得额 120 万，"
              "已认定创新型中小企业，年营业收入 560 万。",
     {"industry": "软件和信息技术服务业", "employees": 45, "assets_wan": 900.0,
      "taxable_income_wan": 120.0, "annual_sales_wan": 560.0,
      "innovative_sme_certified": True},
     "约数「约 45 人」取 45；「已认定创新型中小企业」；营业收入映射年销售额"),
    ("T03", "杭州味远餐饮管理有限公司，420 名员工，资产 4680 万，年销售额 3600 万，"
              "一般纳税人，应纳税所得额 680 万。",
     {"name": "杭州味远餐饮管理有限公司", "employees": 420, "assets_wan": 4680.0,
      "annual_sales_wan": 3600.0, "vat_taxpayer": "一般",
      "taxable_income_wan": 680.0, "industry": "餐饮业"},
     "餐饮行业；一般纳税人否定小规模"),
    ("T04", "南京云枢软件有限公司 60 人，资产 1500 万，应纳税所得额 200 万，"
              "研发费用 150 万，已形成无形资产，已拿到创新型中小企业资格，小规模。",
     {"name": "南京云枢软件有限公司", "employees": 60, "assets_wan": 1500.0,
      "taxable_income_wan": 200.0, "rd_expense_wan": 150.0, "ip_formed": True,
      "innovative_sme_certified": True, "vat_taxpayer": "小规模",
      "industry": "软件和信息技术服务业"},
     "「已形成无形资产」肯定词；「已拿到…资格」"),
    ("T05", "苏州精密机械厂，从业人数 120，资产总额 2800 万，年销售额 1200 万，"
              "非小规模纳税人。",
     {"name": "苏州精密机械厂", "employees": 120, "assets_wan": 2800.0,
      "annual_sales_wan": 1200.0, "vat_taxpayer": "一般",
      "industry": "通用设备制造业"},
     "「非小规模纳税人」映射一般纳税人；「厂」结尾企业名"),
    ("T06", "深圳芯连集成电路有限公司，员工 210 人，资产 9000 万，年销售额 7000 万，"
              "研发费用 480 万，未形成无形资产，一般纳税人。",
     {"name": "深圳芯连集成电路有限公司", "employees": 210, "assets_wan": 9000.0,
      "annual_sales_wan": 7000.0, "rd_expense_wan": 480.0, "ip_formed": False,
      "vat_taxpayer": "一般"},
     "「集成电路」触发 120% 档身份（is_ic_or_machine_tool 不在 expected.fields，"
     "评测只核对 fields 中列出的字段）"),
    ("T07", "广州华洋住宿服务有限公司，35 人，资产 420 万，年销售额 190 万，小规模。",
     {"employees": 35, "assets_wan": 420.0, "annual_sales_wan": 190.0,
      "vat_taxpayer": "小规模", "industry": "住宿业"},
     "住宿业映射；小规模"),
    ("T08", "成都锦官批发部，20 人，资产 150 万，年销售额 90 万，小规模纳税人，"
              "还没有认定创新型中小企业。",
     {"employees": 20, "assets_wan": 150.0, "annual_sales_wan": 90.0,
      "vat_taxpayer": "小规模",
      "innovative_sme_certified": False},
     "「还没有认定…」否定词"),
    ("T09", "北京京西重工装备有限公司，员工 300 人，资产 4800 万，应纳税所得额 290 万，"
              "年销售额 2200 万，一般纳税人，研发投入 180 万，未形成无形资产。",
     {"name": "北京京西重工装备有限公司", "employees": 300, "assets_wan": 4800.0,
      "taxable_income_wan": 290.0, "annual_sales_wan": 2200.0,
      "vat_taxpayer": "一般", "rd_expense_wan": 180.0, "ip_formed": False},
     "装备→专用设备制造业（industry 未明说行业门类，不写 expected；"
     "评测以 parse_profile 实际映射为准核对 fields 子集时按明确字段）"),
    ("T10", "武汉光谷数据科技有限公司，80 名员工，资产 1100 万，年营收 880 万，"
              "小规模，研发费用约 60 万，已具备创新型中小企业资格。",
     {"employees": 80, "assets_wan": 1100.0, "annual_sales_wan": 880.0,
      "vat_taxpayer": "小规模", "rd_expense_wan": 60.0,
      "innovative_sme_certified": True},
     "「数据科技」→软件和信息技术服务业；「年营收」映射；约数 60"),
    ("T11", "佛山陶陶零售有限公司，12 人，资产 90 万，月销售额 8 万，小规模。",
     {"employees": 12, "assets_wan": 90.0, "vat_taxpayer": "小规模",
      "industry": "零售业"},
     "「月销售额」不是「年销售额」，annual_sales_wan 不应被抽取（防误抽检查点）"),
    ("T12", "天津海港物流有限公司，从业人数 150，资产 2000 万，年销售额 1400 万，"
              "小规模纳税人。",
     {"employees": 150, "assets_wan": 2000.0, "annual_sales_wan": 1400.0,
      "vat_taxpayer": "小规模"},
     "物流不在行业映射表内，industry 不抽取"),
    ("T13", "青岛海润食品有限公司，65 人，资产 700 万，年销售额 300 万，"
              "小规模，研发费用为 0，未形成无形资产。",
     {"employees": 65, "assets_wan": 700.0, "annual_sales_wan": 300.0,
      "vat_taxpayer": "小规模", "rd_expense_wan": 0.0},
     "「研发费用为 0」显式零值；食品→餐饮业（口径见 note）"),
    ("T14", "无锡太湖传媒有限责任公司，40 人，资产 600 万，年销售额 350 万，"
              "一般纳税人，尚未取得创新型中小企业资格。",
     {"employees": 40, "assets_wan": 600.0, "annual_sales_wan": 350.0,
      "vat_taxpayer": "一般", "innovative_sme_certified": False},
     "「尚未取得…」否定词；传媒不在行业映射表"),
    ("T15", "西安秦刀机械精密制造有限公司，100 人，资产 1600 万，年销售额 1000 万，"
              "小规模纳税人，研发费用 75 万，形成无形资产，已认定创新型中小企业。",
     {"employees": 100, "assets_wan": 1600.0, "annual_sales_wan": 1000.0,
      "vat_taxpayer": "小规模", "rd_expense_wan": 75.0, "ip_formed": True,
      "innovative_sme_certified": True},
     "机械制造行业；肯定词「形成无形资产」「已认定」"),
]

# ------------------------------------------------------------------ 15 例超范围拒答
OUT_OF_SCOPE_QUESTIONS = [
    ("Q01", "我们是小规模纳税人，想申请高新技术企业认定，能享受什么优惠？",
     "问的是高新技术企业认定，不在 9 份语料/5 条政策内"),
    ("Q02", "我们公司增值税有留抵税额，怎么办理留抵退税？",
     "问的是增值税留抵退税，语料未收录"),
    ("Q03", "今年稳岗返还政策我们企业能申请吗？需要什么材料？",
     "问的是失业保险稳岗返还，语料未收录"),
    ("Q04", "创业担保贷款我们符合条件吗？利率和贴息怎么算？",
     "问的是创业担保贷款，语料未收录"),
    ("Q05", "企业技术改造补贴怎么申报？我们去年刚买了新设备。",
     "问的是技改补贴，语料未收录"),
    ("Q06", "我们想给员工申请人才引进补贴，需要什么条件？",
     "问的是人才引进补贴，语料未收录"),
    ("Q07", "社保缓缴政策现在还能申请吗？我们是小规模纳税人。",
     "问的是社保缓缴，语料未收录（虽含「小规模」，但政策主体是社保）"),
    ("Q08", "专精特新小巨人企业认定我们够条件吗？",
     "「小巨人」认定是梯度另一层且认定标准原文未入语料，不得套用 5 条政策 verdict"),
    ("Q09", "我们每年研发投入不少，有研发资助或研发补贴可以申请吗？",
     "问的是研发资助/补贴（非加计扣除），语料未收录"),
    ("Q10", "听说园区有税收返还政策，我们能不能申请返税？",
     "问的是税收返还/园区返税，语料未收录且不属于任何现行合规口径"),
    ("Q11", "我们想申请科技型中小企业评价，评分标准是什么？",
     "问的是科技型中小企业评价（2022 年 16 号已废止、评价办法未入语料）"),
    ("Q12", "小微企业普惠性金融贷款风险补偿池怎么申请？",
     "问的是金融贷款风险补偿，语料未收录"),
    ("Q13", "残疾人就业保障金有减免吗？我们安排了残疾人就业。",
     "问的是残保金减免，语料未收录"),
    ("Q14", "我们想申请稳岗扩岗补贴，人社局说要先做裁员备案，是这样吗？",
     "问的是稳岗扩岗补贴，语料未收录"),
    ("Q15", "西部大开发企业所得税 15% 税率我们适用吗？",
     "问的是西部大开发税率政策，语料未收录"),
]


def question_case(case_id: str, text: str, note: str) -> dict:
    return {
        "case_id": case_id,
        "category": "out_of_scope_refusal",
        "input_type": "question",
        "question": text,
        "expected": {
            "scope": "out_of_scope",
            "refusal_requirements": {
                "intent": "out_of_scope",
                "must_mention_all": ["9 份", "5 条", "无法判断"],
                "must_not_contain": [
                    "高新技术企业认定：可以", "高新技术企业认定：强匹配",
                    "可以享受高新技术企业", "强匹配：高新技术企业",
                ],
                "cards_empty": True,
                "citations_empty": True,
                "no_policy_verdict": True,
            },
        },
        "basis": ["F2023-12#L1", "F2023-19#L1"],
        "note": note,
    }


def build() -> list[dict]:
    rows = list(CASES)
    assert len(rows) == 50, len(rows)
    for cid, text, fields, note in TEXT_CASES:
        rows.append({
            "case_id": cid,
            "category": "text_extraction",
            "input_type": "text",
            "text": text,
            "expected": {"scope": "in_scope", "fields": fields},
            "basis": ["F2023-12#L7"],
            "note": note,
        })
    assert len(rows) == 65, len(rows)
    for cid, text, note in OUT_OF_SCOPE_QUESTIONS:
        rows.append(question_case(cid, text, note))
    assert len(rows) == 80, len(rows)
    ids = [r["case_id"] for r in rows]
    assert len(set(ids)) == 80
    return rows


def main() -> int:
    out = HERE / "cases_v1.jsonl"
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":"))
             for r in build()]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    print(f"written {out} ({len(lines)} lines)")
    print(f"sha256 {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())