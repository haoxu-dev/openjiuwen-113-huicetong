# 惠策通·政策条款工具包

基于本地政策语料库的离线工具集，提供政策条款检索、企业画像抽取、税收优惠测算、引用审计四项功能。

## 功能特点

- **纯标准库实现**：无需第三方依赖，可离线运行
- **9份政策语料**：覆盖小微企业所得税、研发费用加计扣除、增值税减免等政策
- **可复现计算**：所有比例和门槛从语料库原文正则抽取
- **否定词识别**：正确处理"未形成无形资产"等否定表述

## 工具列表

### 1. 政策条款检索 (policy_clause_search)

从语料库中检索政策条款，支持关键词匹配和文档过滤。

**参数：**
- `query` (string, required): 查询关键词，空格分隔多个词
- `doc_id` (string, optional): 限定文档ID
- `top` (integer, optional): 返回结果数量，默认5

**示例：**
```bash
echo '{"query": "研发费用 加计扣除"}' | python tools/policy_clause_search.py
```

### 2. 企业画像抽取 (enterprise_profile_extract)

从自由中文文本抽取企业画像，支持数值、布尔字段和否定词判定。

**参数：**
- `text` (string, required): 企业描述文本

**返回字段：**
- `employees`: 从业人数
- `assets_wan`: 资产总额（万元）
- `taxable_income_wan`: 应纳税所得额（万元）
- `annual_sales_wan`: 年销售额（万元）
- `rd_expense_wan`: 研发费用（万元）
- `vat_taxpayer`: 纳税人身份（小规模/一般纳税人）
- `is_tech_sme`: 是否科技型中小企业
- `rd_intangible`: 研发是否形成无形资产

**示例：**
```bash
echo '{"text": "公司从业人数86人，资产总额3120万元"}' | python tools/enterprise_profile_extract.py
```

### 3. 税收优惠测算 (tax_incentive_calc)

根据企业画像测算税收优惠金额，所有比例从语料库原文抽取。

**参数：**
- `profile` (object, required): 企业画像对象

**测算项目：**
- 小型微利企业所得税优惠
- 小规模纳税人增值税减免
- 六税两费减半征收
- 研发费用税前加计扣除

**示例：**
```bash
echo '{"profile": {"employees": 86, "assets_wan": 3120.0, "taxable_income_wan": 268.0, "vat_taxpayer": "小规模"}}' | python tools/tax_incentive_calc.py
```

### 4. 引用审计 (citation_audit)

审计回答中的数字和政策名称，检查是否有语料库依据。

**参数：**
- `text` (string, required): 待审计的回答文本

**返回：**
- 每句话的审计结果（有依据/部分有依据/无依据）
- 数字和政策名称的回查证据

**示例：**
```bash
echo '{"text": "小型微利企业年应纳税所得额不超过100万元"}' | python tools/citation_audit.py
```

## 安装使用

1. 将 `huicetong-policy-toolkit` 目录放入 Agentic Hub 的 plugins 目录
2. 工具通过 JSON stdin/stdout 调用，可被宿主类加载或直接 CLI 调用

## 测试

```bash
python -m unittest discover -s huicetong-policy-toolkit/tests -v
```

## 语料库来源

- 财政部税务总局公告2023年第6号（小微企业所得税优惠）
- 财政部税务总局公告2023年第12号（税费政策延续）
- 财政部税务总局公告2023年第7号（研发费用加计扣除）
- 财政部税务总局公告2023年第19号（增值税小规模纳税人减免）
- 等9份gov.cn官方文件

## 免责声明

本工具仅供申报前参考，不替代主管税务机关认定。具体政策适用以企业账载与主管部门口径为准。