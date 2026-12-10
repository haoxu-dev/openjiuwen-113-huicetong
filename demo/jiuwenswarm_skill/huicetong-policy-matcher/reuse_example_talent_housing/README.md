# 第二领域替换实测：人才安居补贴匹配

这是 `docs/skill_reuse_guide.md` 的最小替换配方在**非政策领域**的一次可跑验证，目的是用实测代替“文字承诺”：同一个 Skill 骨架（原文锚点 + 三值判定 + 金额口径 + CLI 协议 + 抽不到抛错）换掉语料、正则和政策定义后，能否独立跑通。

## 与惠策通原 Skill 的关系

| 项 | 原 Skill（惠策通） | 本示例（人才安居） |
|---|---|---|
| 领域 | 小微企业税收优惠（gov.cn 政策） | 人才租房/安家/培训补贴（园区通知，模拟公开语料） |
| 复用骨架 | 原文锚点 `doc_id#L行号`、三值判定、金额口径、CLI、抽不到抛 `LookupError` | 完全相同 |
| 替换内容 | `corpus.json`、抽取正则、政策定义、画像字段、SKILL.md | 全部替换为人才领域 |

**诚实边界**：本示例是“跨领域替换实测”，不是第二个已上架 Skill，不是平台自主调用，也不是免配置的通用解释器。语料为模拟公开数据，画像为虚构示例，无 PII、无凭证。

## 复跑命令

```bash
cd docs/reuse_examples/talent_housing
python selftest.py                              # 11 项可失败断言
python run.py --profile examples/profile_a.json # CLI 输出 JSON
python run.py --inline '{"name":"示例人才D","age":33,"education":"本科","title":null,"social_months":6,"employ_months":12,"contract_years":3,"skill_level":"中级"}'
```

`selftest.py` 实测输出（2026-12-05）：

```text
PASS 三值判定齐全（强匹配/需确认/不适用）
PASS 画像A：租房补贴强匹配、安家费不适用、培训补贴强匹配
PASS 画像B：博士安家费强匹配、租房因年龄不适用
PASS 画像C：缺社保月数进入需确认并列出字段名
PASS 所有判定锚点逐字回查原文
PASS 金额字段必须配口径标注
PASS 门槛抽不到抛 LookupError（不默认值兜底）
PASS 改语料数字后输出跟随变化（35→30 使画像A不适用）
PASS CLI exit 0
PASS CLI 两次同画像输出逐字一致
PASS CLI stdout 是可解析 JSON 且三值判定齐全
通过 11 项，失败 0 项
SECOND_DOMAIN_OK
```

## 关键证据：骨架复用、规则必须替换

- 三值协议、原文锚点、金额口径、CLI 两次一致——原样复用，断言全过。
- 门槛语义不同：税收是“不超过”上限（≤ 为强匹配），人才补贴是“满 N 个月”下限（≥ 为强匹配）。第一版直接复用原 `_cmp` 导致画像 A 三项全判“不适用”，自检 FAIL；改为 `at_least=True` 后通过。这正是“骨架可复用、规则必须重写”的可复现实证。
