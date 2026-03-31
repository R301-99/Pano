# Phase 2 设计文档：Coding Agent 专业化

**作者**：TL（开发团队负责人）
**日期**：2026-03-20
**状态**：已批准
**前置文档**：`docs/MACS.md` v2.3, `docs/phase1-design.md`, `docs/context_engineering.md`, `docs/research.md`

---

## 0. 设计总纲

Phase 2 的目标是让 MACS 从"能干活"进化为"干好活" — 解决 Phase 1 实测暴露的四个瓶颈：全文重写浪费、Agent 失忆、用户体验割裂、安全软约束不可靠。

### 里程碑概览

| 里程碑 | 内容 | 预期工时 | UX 附带交付 |
|--------|------|---------|------------|
| M2.1 | Scratchpad 工作记忆 + LLM 摘要压缩 | 3-4 天 | `/status` 命令；思考过程透传 |
| M2.2 | 精准编辑系统（SEARCH/REPLACE） | 3-4 天 | diff 预览；`/diff` 命令 |
| M2.3 | MACS.md 注入 + 确定性 Middleware | 3-4 天 | 后置测试验证 |
| M2.4 | 复杂任务攻坚 + Phase 2 综合评测 | 3-4 天 | Phase 1 vs Phase 2 对比报告 |

### 里程碑排序理由

C 老师原方案将精准编辑排在第一。TL 调整为 Scratchpad 优先，理由：

1. **Aider 的 SEARCH/REPLACE 要求逐字符精确匹配**。Aider 自己都禁用了模糊匹配（引入 bug），改为"精确匹配 + 失败反馈"。这意味着精准编辑的成功率高度依赖 Agent 对文件当前状态的准确记忆。如果上下文中关键信息被 truncate 丢失，SEARCH 块匹配失败，Agent 陷入死循环。
2. **MCP 迁移推迟到 Phase 3**。当前 4 个手写工具运行良好（Phase 1 评测 100% 通过率）。OpenCode 明确警告"MCP 会显著增加上下文与工具描述 token"。贸然迁移增加风险无明显收益。
3. **UX 改进分散到每个里程碑**。每个 Sprint 交付时顺带改善对应 UX，而非攒到最后一起做。

### 核心设计原则

1. **记忆先于编辑**：好的记忆是精准编辑的前提
2. **数据驱动复杂度**：不在东西坏掉之前增加复杂度（Letta 原则）
3. **确定性优于概率**：关键行为用代码强制，不靠提示词建议
4. **渐进式增强**：每个里程碑独立可交付，不依赖后续里程碑

---

## 1. M2.1 Scratchpad 工作记忆 + LLM 摘要压缩

### 调研基础

- **Letta Code Memory Block 模式**：上下文窗口中命名的、结构化的字段，Agent 每轮可读写。验证了"不可压缩工作记忆区"的价值。
- **docs/context_engineering.md**：四大策略框架（Write/Select/Compress/Isolate），Scratchpad 属于 Write 策略。
- **B-008 技术债**：Phase 1 预留的 LLM 摘要层接口，现在有数据支撑可以补上。
- **Anthropic 研究**：四大上下文策略可提升 Agent 性能 90%。

### 技术方案

#### Scratchpad（不可压缩工作记忆区）

在系统提示词末尾注入 `[WORKING MEMORY]` 结构化块，Agent 被要求在每轮结束时更新它。`history_processors` 在压缩时识别并跳过包含 Scratchpad 标记的消息。

Scratchpad 结构：
```
[WORKING MEMORY]
- 任务目标：{一句话}
- 已完成：{列表}
- 失败尝试：{列表 — 防止重蹈覆辙}
- 当前文件状态：{已修改/新建的文件}
- 下一步：{明确的下一个动作}
```

实现要点：
- Scratchpad 内容嵌入系统提示词的 `instructions` 参数中
- `CompactionProcessor` 在 prune/truncate 时跳过第一条消息（含系统指令 + Scratchpad）
- Agent 通过自然语言输出更新 Scratchpad，编排层提取并注入下一轮
- Scratchpad 限制 ~500 tokens，Agent 自行精简

#### LLM 摘要压缩（第二层）

在 prune 之后、truncate 之前插入 LLM 摘要层：

1. prune 后仍超过 `threshold_compact`（默认 0.90）
2. 调用一次 LLM，将早期历史压缩为结构化摘要
3. 摘要替换被压缩的消息，保留最近 N 轮完整历史
4. 使用 `COMPACTION_PROMPT`（已在 prompts.py 中预定义）

#### 思考过程透传

系统提示词要求 Agent 在每次工具调用前用一句话说明意图。编排层在终端中以不同格式展示。

### 验收标准

- 20 轮以上复杂任务中 Agent 不重复已失败方案
- `/status` 命令可查看当前 Scratchpad 内容
- LLM 摘要在日志中可见（压缩前后 token 数、触发层级）
- 所有 Phase 1 测试通过（零回归）

---

## 2. M2.2 精准编辑系统

### 调研基础

- **Aider SEARCH/REPLACE**：业界验证最充分的编辑格式。精确匹配 + 失败反馈策略优于模糊匹配。
- **Aider `flexible_search_and_replace`**：三级匹配策略 — 精确 > 缩进容差 > 分段替换。
- **Phase 1 数据**：write_file 的 `changed_ratio` 接近 100%，Agent 倾向全文重写。

### 技术方案

新增 `src/macs/tools/edit_file.py`，实现 SEARCH/REPLACE 工具：

```
edit_file(path, search, replace)
```

匹配策略三级递进：
1. **精确匹配**：search 块与文件内容逐字符匹配
2. **缩进容差**：忽略前导空白差异（LLM 常丢失缩进）
3. **失败反馈**：匹配失败时返回文件中最相似的片段，帮助 Agent 修正

安全规则：
- 多处匹配时拒绝执行，要求 Agent 提供更多上下文
- 空 search 块 = 在文件末尾追加
- 保留 write_file 用于新建文件场景

UX 附带交付：
- Agent 编辑文件后用 Rich Syntax 显示 diff 预览
- `/diff` 命令显示会话内所有文件变更

### 验收标准

- 500 行以上文件修改 1 行，Agent 不重写整个文件
- `changed_ratio` 从接近 100% 降到 10% 以下
- 所有 Phase 1 评测任务仍然通过
- 匹配失败时 Agent 能根据反馈自动修正

---

## 3. M2.3 MACS.md 注入 + 确定性 Middleware

### 调研基础

- **Open SWE AGENTS.md**：迁移成本最低、收益最稳的上下文工程手段
- **Claude Code Hooks PostToolUse**：文件写入后自动 lint/test，100% 合规率
- **Agent RuleZ**：确定性策略引擎，10ms 内评估，无 LLM 参与
- **B-005 数据**：Agent 有 30-40% 概率跳过测试

### 技术方案

#### MACS.md 上下文注入

- Agent 启动时检查工作目录下是否存在 `MACS.md`
- 存在则读取内容，注入系统提示词（通过 `@agent.system_prompt` 动态注入）
- 不存在则优雅降级，不影响 Agent 行为

#### 确定性 Middleware

在 `AgentRunner.run()` 的编排层实现后置验证：

1. Agent 声称任务完成时，系统自动检测工作目录是否有测试文件
2. 如有，自动执行 `pytest`
3. 测试不过 → 将失败信息注入消息历史，让 Agent 继续修
4. 测试全过 → 真正标记为"成功"

这不是提示词建议，是硬编码强制。

#### 沙箱增强

- 扩展命令白名单机制，增加路径级规则
- 禁止 Agent 写入 workspace 外的路径（当前已有 `validate_path_in_workspace`，增强检测）

### 验收标准

- MACS.md 中写"使用 snake_case"，Agent 生成的代码遵循
- 即使 Agent 跳过测试，系统也会自动验证
- skipped_tests_count 指标归零（Middleware 兜底）
- 所有 Phase 1 评测任务仍然通过

---

## 4. M2.4 复杂任务攻坚 + 综合评测

### 调研基础

- Phase 1 M1.4 基线数据（30 次运行 100% 成功率，qwen3.5-flash）
- MACS.md v2.2 中 M2.6 的验收标准

### 技术方案

#### 新增评测任务

- **L6 精准编辑**：500 行以上文件，修改 1 行逻辑错误，验证 edit_file 使用率
- **L7 长任务**：需要 20 轮以上的多文件重构，验证 Scratchpad + 摘要效果

#### 评测维度扩展

在 Phase 1 基础上新增：
- **精准编辑率**：edit_file vs write_file 的使用比例
- **Middleware 兜底率**：有多少次是后置验证发现 Agent 跳过测试
- **Token 效率**：相同任务的 Token 消耗对比
- **Scratchpad 利用率**：Agent 是否有效更新工作记忆

### 验收标准

- L1-L3 成功率不低于 Phase 1（不退化）
- L4-L5 成功率有可量化提升
- Token 效率有可量化改善
- 产出 Phase 2 vs Phase 1 对比报告

---

## 5. 依赖清单增量

Phase 2 不新增外部依赖。LLM 摘要压缩使用当前模型（qwen3.5-flash），不引入额外 LLM 客户端。

---

## 6. 风险与缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| Scratchpad 被 Agent 忽略不更新 | 工作记忆退化为空 | 系统提示词强调必须更新；评测中监控更新频率 |
| LLM 摘要丢失关键信息 | 后续轮次推理质量下降 | 结构化摘要模板保留文件路径/错误信息/测试结果 |
| SEARCH/REPLACE 匹配率低 | Agent 退化为全文重写 | 三级匹配策略 + 失败反馈；保留 write_file 降级 |
| 确定性 Middleware 误判 | 无测试项目被强制跑 pytest | 检测测试文件存在性再触发；可配置关闭 |
| 系统提示词过长 | 占用过多上下文窗口 | Scratchpad 限制 500 tokens；MACS.md 限制 2000 tokens |

---

## 7. Sprint 计划

| Sprint | 里程碑 | 预期工时 | 交付物 |
|--------|--------|---------|--------|
| Sprint 9 | M2.1 Scratchpad + LLM 摘要 | 3-4 天 | compaction.py 升级 + prompts.py + /status 命令 |
| Sprint 10 | M2.2 精准编辑 | 3-4 天 | edit_file.py + diff 预览 + /diff 命令 |
| Sprint 11 | M2.3 MACS.md + Middleware | 3-4 天 | 动态提示注入 + 后置验证 + 沙箱增强 |
| Sprint 12 | M2.4 评测 | 3-4 天 | L6-L7 任务集 + 对比报告 |

**总计**：12-16 天完成 Phase 2 全部 4 个里程碑。

---

---

## 8. 实施状态

| 里程碑 | 状态 | 完成日期 |
|--------|------|---------|
| M2.1 Scratchpad + LLM 摘要 | ✅ 完成 | 2026-03-20 |
| M2.2 精准编辑 | ✅ 完成 | 2026-03-20 |
| M2.3 MACS.md + Middleware | ✅ 完成 | 2026-03-20 |
| M2.4 评测 | ✅ 完成 | 2026-03-20 |

*Phase 2 全部里程碑已完成。*
