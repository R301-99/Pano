# M3.1+M3.2 改进设计：L10 执行分析驱动

**覆盖范围**：M3.1 代码理解 + M3.2 确定性门控 + CLI 交互  
**来源**：L10 五次执行记录 + C老师 Review（docs/L10rec.md）+ TL 分析  
**设计日期**：2026-03-26

---

## 诊断总结

| 问题 | 来源 | 严重度 | 影响 |
|------|------|--------|------|
| 轮次耗尽直接放弃，用户无法续跑 | Dx 需求 | 高 | 用户体验 |
| 放弃运行的"轮次"显示为 0 | C老师 #1 | 中 | 误导用户 |
| 门控表格被重复 lint 警告刷屏 | C老师 #2 | 中 | 信息淹没 |
| 执行过程缺乏阶段感 | C老师 #3 | 中 | 可读性差 |
| tool_io 截断丢失 pytest 摘要 | C老师 #4 | 低 | admin 体验 |
| Agent 仍尝试 `cd /testbed` | TL Review | 中 | 浪费轮次 |
| Agent 先覆写原文件再回头找参考 | C老师 核心发现 | 高 | 成功率瓶颈 |

---

## 改进 1：轮次耗尽自动续跑（Dx 需求）

**现状**：`macs run` 达到 max_turns 后直接放弃，打印"任务放弃"并退出。  
**改为**：暂停并向用户展示进度 + 消费，询问是否追加轮次。

### 交互设计

```
╭──────────────── 轮次已用完 ────────────────╮
│ 已使用 30/30 轮 | 工具调用 28 次           │
│ 消费: $0.0135 | Token: 393K+9K             │
│                                            │
│ 输入追加轮次数继续（如 20），或 n 放弃:    │
╰────────────────────────────────────────────╯
> 20
  继续执行（额外 20 轮）...
```

### 实现方案

1. `AgentRunner.run()` 新增 `message_history` 参数用于续跑
2. 续跑时不清空 `_read_files`/`_gate_events`/`_accumulated_cost`
3. `cli.py:_run_task()` 在 `result.abandoned` 时进入续跑循环
4. 续跑 prompt："请继续完成任务。" + 传入已有 message_history

---

## 改进 2：轮次计数 Bug 修复

**根因**：`_sum_usage_from_messages()` 累加 `ModelResponse.usage`（类型是 `Usage`，不含 requests），但 `RunUsage.requests` 始终为 0。  
**修复**：对每个 `ModelResponse` 调用 `incr(u, requests=1)` 手动计数。

---

## 改进 3：门控事件去重

**现状**：同一个 `F401 unused import` 重复展示 7 次，淹没 BLOCKED 事件。  
**改为**：
- BLOCKED 事件始终独立展示（红色高亮）
- 相同 `(gate_name, message_prefix)` 的 pass 事件合并为一行 + 计数
- 只有首次出现的新警告类型展开显示

---

## 改进 4：阶段分隔符

每次 Agent 调用 `bash(pytest ...)` 后，CLI 自动插入视觉分隔线：

```
  tool bash python -m pytest ... OK
  ─────────── ▲ 测试运行 ───────────
```

在 `_log_tool_call()` 中检测 pytest 调用并输出分隔符。

---

## 改进 5：tool_io 智能截断

截断 ToolReturnPart 时，如果内容包含 pytest 输出特征（`passed`/`failed`），
保留最后一行摘要（如 `61 passed in 0.22s`）。

---

## 改进 6：系统提示词补强

1. 明确禁止 `cd` 命令：所有工具已在 workspace 中执行
2. 强化 "先完整读取测试文件，确认 API 契约" — 针对重构场景
3. 明确 "创建新文件后可直接 edit_file，无需再次 read_file"

---

## 验收标准

1. 全量 144 测试零回归
2. `macs run` 轮次耗尽后出现续跑提示
3. 放弃运行的轮次不再为 0
4. 重复 lint 警告合并展示
5. pytest 后出现分隔线
