# -*- coding: utf-8 -*-
"""生成 docs/coverage_matrix.csv：遍历 corpus.json 全部 9 份 / 153 条原文，
逐条标注 role（条款角色）与 mapped（是否被机器判定直接引用）。

mapped 判定口径：该原文行被 core.py 的 corpus.find(...) 证据锚点、或
agents.py PolicyParser 的门槛抽取锚点直接命中 → True（机器逐条判定用到）；
其余为标题/发文/原则/口径说明/背景 → False（入语料供检索与原文核对，不假装全部判定）。

role 取值：
  threshold         数值门槛 / 上限 / 免征线 / 加计比例等可计算规则
  qualifier         适用条件 / 定义 / 行业排除 / 前置资格
  calculation        比例 / 税率 / 口径 / 计算公式
  deadline          有效期 / 施行期限 / 废止
  scope_boundary    政策范围 / 不适用 / 排除说明
  context           标题 / 发文机关 / 日期 / 原则性表述

运行：python demo/evaluation/build_coverage.py
输出：docs/coverage_matrix.csv（153 行 + 表头）
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
DEMO = HERE.parent
REPO = DEMO.parent

CORPUS = json.loads((DEMO / "corpus.json").read_text(encoding="utf-8"))

# ---------------------------------------------------------------- 机器判定锚点
# core.py / agents.py 里 corpus.find(doc, *needles) 命中的行（0-based 由 find 返回）。
# 这里用同样的 needles 在 corpus 里定位，保证与内核证据链一致。
FIND_SPECS = [
    ("F2023-12", ["本公告所称小型微利企业", "三个条件"], "small_profit_income_tax", "qualifier"),
    ("F2023-12", ["减按", "%的税率", "延续执行"], "small_profit_income_tax", "calculation"),
    ("F2023-12", ["减半征收资源税", "教育费附加"], "six_taxes_two_fees", "threshold"),
    ("F2023-19", ["月销售额", "免征增值税"], "vat_small_scale", "threshold"),
    ("F2023-19", ["减按1%征收率"], "vat_small_scale", "calculation"),
    ("F2023-19", ["执行至"], "vat_small_scale", "deadline"),
    ("F2023-01-ZG", ["季度销售额未超过"], "vat_small_scale", "threshold"),
    ("F2023-07", ["企业开展研发活动中实际发生的研发费用"], "rd_super_deduction", "calculation"),
    ("F2023-07", ["同时废止"], "rd_super_deduction", "deadline"),
    ("F2023-44", ["再按照实际发生额的120%"], "rd_super_deduction", "calculation"),
    ("F2022-63-JD", ["所有在中华人民共和国境内工商注册登记"], "specialized_sme", "scope_boundary"),
    ("F2022-63-JD", ["暂不列为我们培育的对象"], "specialized_sme", "scope_boundary"),
    ("F2022-63-JD", ["专精特新中小企业认定，由创新型中小企业"], "specialized_sme", "qualifier"),
    ("F2022-63-JD", ["不委托任何机构"], "specialized_sme", "context"),
]

# agents.py PolicyParser 额外抽的门槛（cap_income/cap_people/cap_assets 复用 F2023-12 定义行；
# cap_month_sales/cap_quarter_sales 复用上面；rd_general_* 复用 F2023-07 第一条行）。
# 因此上面 14 条 find 已覆盖全部机器判定锚点。

# 定位每个 find 命中的 0-based 行号 → (doc, line_no) 集合
MAPPED: dict[tuple[str, int], tuple[str, str]] = {}
for doc, needles, policy_key, role in FIND_SPECS:
    lines = CORPUS[doc]["lines"]
    hit = None
    for i, text in enumerate(lines):
        if all(n in text for n in needles):
            hit = i
            break
    assert hit is not None, f"find 未命中：{doc} {needles}"
    MAPPED[(doc, hit)] = (policy_key, role)


# ---------------------------------------------------------------- role 规则
def classify(doc: str, line_no: int, text: str) -> tuple[str, str, str]:
    """返回 (role, mapped, note)。mapped 以 MAPPED 为准；role 优先用 MAPPED 的 role，
    未命中机判的按内容启发式归类。"""
    t = text.strip()
    if (doc, line_no) in MAPPED:
        policy_key, role = MAPPED[(doc, line_no)]
        return role, "yes", f"机器判定直接引用（{policy_key}）"

    # 未命中机判：按内容归类，note 写清为何不纳入机器判定
    if line_no == 0 or re.match(r"^(关于|《)", t):
        return "context", "no", "标题/文件名，供检索定位，不参与判定"
    if re.match(r"^(财政部|税务总局|科技部|国家发展改革委|工业和信息化部|国家税务总局)", t) \
            and len(t) <= 20:
        return "context", "no", "发文机关落款，不参与判定"
    if re.match(r"^\d{4}年\d{1,2}月\d{1,2}日$", t):
        return "context", "no", "发文日期，不参与判定"
    if t in ("特此公告。", "附件：", "附件：先进工业母机产品基本标准") or t.startswith("附件"):
        return "context", "no", "公告结尾/附件标记，不参与判定"
    if re.match(r"^(一、|二、|三、|四、|五、|六、|七、|八、|九、|十、)", t):
        # 带条号但未被机判引用：多为口径/管理要求/征管说明
        if re.search(r"口径|管理要求|征管|申报|填报|预缴|汇算清缴|抵减|退还|废止|施行|执行期限", t):
            return "scope_boundary", "no", "口径/征管/有效期说明，未纳入 5 条政策机器判定"
        if re.search(r"减按|税率|加计|摊销|减半|免征|征收率|%\s*(在税前|计入|摊销|扣除)", t):
            return "calculation", "no", "比例/税率口径，未被本 DEMO 机器判定直接引用"
        return "context", "no", "条文表述，未纳入 5 条政策机器判定"
    if re.search(r"是指|所称|条件|资格|前置|须先|由.*提出|属地原则|自愿", t):
        return "qualifier", "no", "适用条件/定义表述，未纳入机器判定"
    if re.search(r"暂不列为|不属于|不适用|排除|禁止|限制|淘汰", t):
        return "scope_boundary", "no", "范围/排除表述，未纳入机器判定"
    if re.search(r"季度平均值|计算公式|＝|÷|平均值", t):
        return "calculation", "no", "计算口径说明，未纳入机器判定"
    if re.search(r"执行至|执行期限|施行|自\d{4}年|废止|停止执行|有效期", t):
        return "deadline", "no", "有效期/废止表述，未纳入机器判定"
    if re.search(r"解读|考虑|主要内容|区别和联系|梯度|培育|原则|发力|合力|获得感|内生动力", t):
        return "context", "no", "解读/原则性表述，供背景检索，不参与判定"
    if re.search(r"万元|人|%", t) and re.search(r"不超过|未超过|以下|门槛|上限", t):
        return "threshold", "no", "数值门槛表述，未被本 DEMO 机器判定直接引用"
    return "context", "no", "背景/说明性原文，入语料供检索，不参与机器判定"


def excerpt(text: str, width: int = 60) -> str:
    t = text.strip().replace("\n", " ")
    return t if len(t) <= width else t[: width - 1] + "…"


def main() -> int:
    out_rows: list[list[str]] = []
    for doc, d in CORPUS.items():
        for line_no, text in enumerate(d["lines"]):
            role, mapped, note = classify(doc, line_no, text)
            policy_key = MAPPED.get((doc, line_no), ("", ""))[0]
            gate_or_rule = ""
            if mapped == "yes":
                gate_or_rule = policy_key
            coverage_level = "judgeable" if mapped == "yes" else "context_only"
            out_rows.append([
                doc, str(line_no), f"{doc}#L{line_no}", excerpt(text),
                role, policy_key, gate_or_rule, mapped, coverage_level, note,
            ])

    out_path = REPO / "docs" / "coverage_matrix.csv"
    with open(out_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["doc_id", "line_no", "anchor", "text_excerpt", "role",
                    "policy_key", "gate_or_rule", "mapped", "coverage_level", "note"])
        w.writerows(out_rows)

    # 摘要
    total = len(out_rows)
    mapped_yes = sum(1 for r in out_rows if r[7] == "yes")
    from collections import Counter
    role_c = Counter(r[4] for r in out_rows)
    print(f"written {out_path} ({total} rows)")
    print(f"mapped=yes {mapped_yes} / mapped=no {total - mapped_yes}")
    print("role 分布:", dict(role_c))
    return 0


if __name__ == "__main__":
    sys.exit(main())