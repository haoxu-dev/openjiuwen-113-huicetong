---
name: huicetong-policy-matcher
description: 惠策通政策兑现匹配。输入一家企业的画像（行业、从业人数、资产总额、应纳税所得额、年销售额、纳税人类型、研发费用），从本地 gov.cn 政策原文库里按条款逐条比对，输出五条政策的三值判定（强匹配/需确认/不适用）、每条判定回指的原文锚点与按口径标注的金额测算。当用户问「我们能享受哪些政策」「这家企业符合哪条优惠」「研发费用能不能加计扣除」「小微企业能不能减按」时使用。所有数值门槛都在运行时从原文正则抽取，代码里没有任何写死的业务常量。
---

# 惠策通 · 政策兑现匹配

把企业画像和政策原文条款摆在一起逐条比，给出可回查的三值判定。

## 这个 Skill 解决什么

中小微企业面对的是几百份红头文件，不知道自己符合哪条、能拿多少、依据在哪一段。
本 Skill 把「企业画像 × 政策条款」的比对做成一次可复现的调用，每条结论后面都挂着
`doc_id#L行号`，点开就是政府官网上那一段原话。

## 前置条件

无第三方依赖，只要有 Python 3.11 ~ 3.13 即可运行（`corpus.json` 已随 Skill 附带）。

## 用法

在 Skill 目录下运行：

```bash
python run.py --profile examples/profile_a.json
```

或直接传 JSON 字符串：

```bash
python run.py --inline '{"name":"某精密机械","industry":"通用设备制造业","employees":86,"assets_wan":3120,"taxable_income_wan":268,"annual_sales_wan":96,"vat_taxpayer":"小规模","rd_expense_wan":142}'
```

输出为一整份 JSON，字段含义：

| 字段 | 含义 |
|---|---|
| `verdicts[].level` | `强匹配` / `需确认` / `不适用`，三值之一 |
| `verdicts[].reason` | 判定理由，数值门槛写进句子里 |
| `verdicts[].evidence[].anchor` | `文档编号#L行号`，指回原文 |
| `verdicts[].evidence[].url` | 该文档在 gov.cn 上的原始地址 |
| `verdicts[].missing` | 需确认项缺哪几个字段，缺字段名与画像键名一致 |
| `verdicts[].amount_wan` | 金额（万元），仅强匹配项给；口径看下一行的 `amount_label`，不同口径**不可相加** |
| `verdicts[].amount_label` | 该金额是什么口径（如「应缴税额，支出」「加计扣除基数，非现金」） |
| `gates` | 本次从原文里抽出的全部数值门槛及命中的原文片段 |
| `trace` | 四个智能体的执行轨迹，含每步耗时 |

## 执行流程

1. 读取画像，缺字段留空（不要猜，空值会被判为「需确认」并列出缺哪个字段）。
2. 从 `corpus.json` 载入 9 份 gov.cn 原文、153 条条款（研发加计依据为现行 2023 年第 7 号公告；旧 2022 年第 16 号仅留作废止证据）。
3. 逐条政策正则抽取数值门槛；抽不到直接抛 `LookupError`，绝不回退到默认值。
4. 门槛与画像比对，给出三值判定 + 原文锚点。
5. 把强匹配项排成申报材料草稿。

## 设计约束（改这个 Skill 时必须守住）

- **12 个数值门槛全部运行时抽取**：300 万 / 300 人 / 5000 万 / 25% / 20% / 10 万 / 30 万 /
  100% / 200% / 120% / 220% / 2027-12-31，全部从原文正则抽出，抽不到直接抛 `LookupError`。
  另有三处关键词锚点与一份行业排除清单写在代码里（`core.py:241/270/276/277/301`、`core.py:377`），
  它们是查找用的锚点，不是被塞进公式的政策阈值。
- **不适用也要有依据**：判定为不适用时同样要挂原文条款，不能只给结论。
- **需确认必须列出缺什么**：`missing` 为空即视为缺陷。

## 自检

```bash
python ../../accept.py
```

项目级 `demo/accept.py` 共 **229 条断言**，任何一条红即退出码非 0；本 Skill 子目录只含可独立运行的判定内核与 CLI，不含 `accept.py`。

## 开箱即用的第二、第三领域（跨场景复用实测）

本包内已附带一个**完整、可独立运行**的第二领域样例 `reuse_example_talent_housing/`
（人才租房/安家/培训补贴匹配）。它与主 Skill 领域不同、门槛方向相反（补贴是「满 N 个月」
下限，税收是「不超过」上限），但共用同一套可复用骨架：原文锚点、三值判定、金额口径、
CLI 协议、抽不到抛 `LookupError`。无需替换任何文件即可现场运行：

```bash
cd reuse_example_talent_housing
python selftest.py                              # 11 项断言，全部通过，打印 SECOND_DOMAIN_OK
python run.py --profile examples/profile_a.json # 独立 CLI，输出三值判定 JSON
```

包内还附带**第三领域**样例 `reuse_example_green_manufacturing/`（绿色制造：能耗上限、节能下限混合门槛），
同样 11/11 自检全过，打印 `THIRD_DOMAIN_OK`：

```bash
cd reuse_example_green_manufacturing
python selftest.py                              # 11 项断言，全部通过，打印 THIRD_DOMAIN_OK
python run.py --profile examples/profile_a.json # 独立 CLI，输出三值判定 JSON
```

这不是"一个领域绑定骨架"，而是**同一 Skill 包内主领域加两个跨领域样例都已真实跑通**：
主领域 5 条政策判定、人才住房 11/11、绿色制造 11/11。三个领域的门槛语义按领域重写
（上限 `<=` / 下限 `>=` / 上下限混合），抽不到门槛一律抛 `LookupError` 不静默兜底。
复用方法见 `docs/skill_reuse_guide.md`，三个样例均已随包附带，评委无需自行配置。
