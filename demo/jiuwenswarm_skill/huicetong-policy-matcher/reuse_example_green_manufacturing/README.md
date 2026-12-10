# 第三领域替换实测：绿色制造奖励匹配

这是 `docs/skill_reuse_guide.md` 的最小替换配方在**第二个非政策领域**的一次可跑验证：同一个 Skill 骨架（原文锚点 + 三值判定 + 金额口径 + CLI 协议 + 抽不到抛错）换掉语料、正则和政策定义后，能否再次独立跑通。与 `reuse_example_talent_housing`（人才安居）并列，用来证明骨架可复用不是单点孤例。

## 与惠策通原 Skill 的关系

| 项 | 原 Skill（惠策通） | 本示例（绿色制造） |
|---|---|---|
| 领域 | 小微企业税收优惠（gov.cn 政策） | 绿色工厂奖励 / 节能技改补贴（模拟公开语料） |
| 复用骨架 | 原文锚点 `doc_id#L行号`、三值判定、金额口径、CLI、抽不到抛 `LookupError` | 完全相同 |
| 替换内容 | `corpus.json`、抽取正则、政策定义、画像字段、SKILL.md | 全部替换为绿色制造领域 |

**诚实边界**：本示例是“跨领域替换实测”，不是第三个已上架 Skill，不是平台自主调用，也不是免配置的通用解释器。语料为模拟公开数据，画像为虚构示例，无 PII、无凭证。

## 复跑命令

```bash
cd demo/jiuwenswarm_skill/huicetong-policy-matcher/reuse_example_green_manufacturing
python selftest.py                              # 11 项可失败断言
python run.py --profile examples/profile_a.json # CLI 输出 JSON
python run.py --inline '{"name":"示例企业D","above_scale":true,"no_major_incident":true,"energy_ton":4200,"energy_per_output":0.30,"factory_level":"国家级","saving_ton":160,"investment_wan":260,"audited":true}'
```

`selftest.py` 实测输出（2026-12-07）：

```text
PASS 三值判定齐全（强匹配/需确认/不适用）
PASS 画像A：国家级绿色工厂强匹配、节能技改强匹配
PASS 画像B：能耗超标不适用、节能量不足不适用
PASS 画像C：事故信息缺失进入需确认并列出字段名
PASS 所有判定锚点逐字回查原文
PASS 金额字段必须配口径标注
PASS 门槛抽不到抛 LookupError（不默认值兜底）
PASS 改语料数字后输出跟随变化（能耗上限 5000→3000 使画像A不适用）
PASS CLI exit 0
PASS CLI 两次同画像输出逐字一致
PASS CLI stdout 是可解析 JSON 且三值判定齐全
通过 11 项，失败 0 项
THIRD_DOMAIN_OK
```

## 关键证据：骨架复用、规则必须替换

- 三值协议、原文锚点、金额口径、CLI 两次一致——原样复用，断言全过。
- 门槛语义三领域各不相同：税收是“不超过”上限（≤ 强匹配），人才补贴是“满 N 个月”下限（≥ 强匹配），绿色制造既有“能耗低于/奖励上限”又有“节能量达到/投资不低于”。直接复用任一领域的 `_cmp` 都会把另一领域判反；本示例按 `at_least` 与 `_bool` 逐条重写并通过。这是“骨架可复用、规则必须重写”的第二份可复现实证。
