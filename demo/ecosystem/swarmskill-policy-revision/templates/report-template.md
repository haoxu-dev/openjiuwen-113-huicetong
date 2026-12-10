# 政策修订影响评估报告（模板）

> 由 `swarm.py --format md` 自动生成，或 coordinator 角色按此结构手写。
> 尖括号占位符必须全部替换；无内容的小节写"（无）"，不允许删除小节。

- 版本：<旧版本号> -> <新版本号>
- 旧版：<旧版标题>
- 新版：<新版标题>

## 差异统计

- 差异条款：<total>（修改 <modified> / 新增 <added> / 删除 <removed>）
- 严重度：high <n> / medium <n> / low <n>

## 高影响条款

### <doc_id#clause_id>（<kind>，标签：<tags 用 / 连接>）
- 旧：<旧条款全文，removed 时必填>
- 新：<新条款全文，added 时必填>
- 变化：<type> <change> <value>

## 待办动作

- [<doc_id#clause_id>] <动作描述>

## 复核意见

- [<clause_id>] <confirmed|questioned>：<理由>
- [<clause_id>] 缺失待办：<说明>

## 元数据

- 自动生成编号：<auto_generated_ids，无则写"无">
- 运行时间：<ISO 时间>
- 运行模式：<正常 | 降级（复核跳过）>