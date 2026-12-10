# 边界与异常处理

## Resource Constraints

| 约束项 | 值 |
|--------|-----|
| max_parallel_teammates | 3 |
| total_wall_clock_budget | 15 分钟 |
| total_token_budget | 40000 |
| max_input_size_per_snapshot | 200 KB |

## Behavioral Constraints

- Leader 不直接解析政策条款，只负责调度与最终呈现。
- collector 只负责解析与对齐，不判断影响面。
- differ 只负责计算差异，不生成待办动作。
- impact-analyst 负责影响评估与待办，但不做独立复核。
- risk-reviewer 独立复核，不修改原始差异计算结果。
- 各角色之间不互相看到对方的原始输出，只接收 coordinator 分派的结构化输入。
- 所有结论必须能回指到 `doc_id#clause_id` 锚点，禁止编造条款内容。

## Failure Handling

### 输入快照缺失或格式错误
- **策略**: coordinator 立即停止流程，返回明确的错误字段。
- **输出**: `{"error": "invalid_input", "detail": "..."}`

### 条款编号缺失
- **策略**: collector 按行号自动生成 `L1/L2/...`，并在报告中标注。

### differ 计算超时
- **策略**: 跳过该文档分片，在报告中标注缺失。
- **降级**: coordinator 提示用户缩小输入范围后重试。

### 影响评估与复核结论冲突
- **策略**: risk-reviewer 记录冲突理由，coordinator 在报告中并列呈现，不强行覆盖。

### 输出过大
- **策略**: coordinator 先生成人读摘要，JSON 报告保留完整字段。
- **降级**: 仅输出高影响条款与待办，省略低影响明细。

## 禁止事项

- 禁止在没有新条款文本的情况下声称“政策收紧/放宽”。
- 禁止把日期中的数字（如 2027年）当作独立数值变化计入。
- 禁止为未变条款生成 unchanged 条目或待办动作。
- 禁止在报告中输出未经复核的推测性结论。