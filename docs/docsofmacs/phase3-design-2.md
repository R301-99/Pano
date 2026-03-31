# Phase 3 Design 2：Planner + Coder 双角色编排（M3.3）

**覆盖里程碑**：M3.3（Planner + Coder 双角色编排）
**前置依赖**：M3.1 + M3.2 完成（代码理解工具 + 确定性门控）
**验收目标**：Planner+Coder 在 L8-L10 上与单体 2.0 基线直接对比
**设计日期**：2026-03-26

---

## 1. 战略定位

M3.3 是 Phase 3 的核心升级——第一次将 Isolate 能力做进系统。

**核心假设（需评测验证）：**
1. Planner 的结构化 Plan 能提升 Coder 在复杂任务上的成功率
2. Isolate（每个 step 独立上下文）能降低总 token 消耗
3. Planner 显式标注 `read_files` 能解决"Agent 不知道该先读什么"的问题（L10 暴露）

**设计哲学来源：**
- `cchat-p3.md`："Isolate 是核心能力"——不同 Agent 只看到自己需要的信息
- `cchat-p3.md`："契约优于散文"——Plan 是 Pydantic Model，不是自然语言
- `cchat-p3.md`："编排即 Prompt"——Coder 看到什么比提示词怎么写更重要
- `view.md`："SQLite 精神"——纯 Python 函数调用，不引入新框架

---

## 2. Plan 数据结构

```python
class PlanStep(BaseModel):
    description: str           # 这一步要做什么
    target_files: list[str]    # 需要创建/修改的文件
    read_files: list[str]      # Coder 执行前需要预读的文件 ← Dx 提议
    action_type: Literal["create", "modify", "delete", "test"]
    verify_command: str | None  # 验证命令（如 pytest test_xxx.py）

class TaskPlan(BaseModel):
    analysis: str              # 任务整体分析
    steps: list[PlanStep]      # 执行步骤列表
    estimated_complexity: Literal["low", "medium", "high"]
```

`read_files` 是本设计最关键的字段——Planner 在规划时就显式标注
"执行这一步之前 Coder 需要读取哪些文件"。编排层按 Planner 指示
直接将文件内容注入 Coder 上下文，无需猜测。

---

## 3. Planner Agent

**角色**：只读分析专家，不修改任何文件。

**工具集（5 个只读工具）**：
- `list_dir` — 列出目录结构
- `read_file` — 读取文件内容
- `get_symbols` — 查看文件的函数/类签名
- `find_references` — 搜索符号引用
- `get_dependencies` — 查看 import 依赖

**输出**：结构化 `TaskPlan`（PydanticAI `result_type`）

**设计决策**：
- Planner 不接触 bash/write_file/edit_file，从工具层面强制只读
- Planner 的分析过程不传递给 Coder（Isolate）
- Planner 使用与 Coder 相同的模型（简化归因）

---

## 4. Coder 上下文编译

编排层为每个 step 编译最小化上下文：

1. Coder 系统提示词（现有 `CODING_AGENT_SYSTEM_PROMPT`）
2. 步骤描述（`step.description`）
3. `read_files` 的实际文件内容（预注入，Coder 无需额外 read_file）
4. Planner 的 `analysis` 摘要（仅结论，非推理过程）
5. 验证命令（如果有）

**Isolate 体现**：
- Coder 不看到 Planner 的工具调用过程
- Coder 不看到其他 step 的细节
- 每个 step 的 Coder 是独立实例，无状态共享

**预读文件 → `_read_files` 预注册**：
文件内容注入上下文后，同时将路径注册到 Coder 的 `_read_files` 集合，
使 `pre_edit_read_check` 门控不会阻断对这些文件的编辑。

---

## 5. 编排循环

纯 Python 函数调用（SQLite 精神）：

```
Planner.plan(task) → TaskPlan
for i, step in enumerate(plan.steps):
    context = compile_step_context(step, plan.analysis, workspace)
    coder = AgentRunner(config, tracker)
    coder._read_files = {预读文件}
    result = coder.run(context, post_verify=(i == last))
```

**关键决策**：
- M3.3 不做 replan（Coder 失败不回 Planner），保持归因简洁
- 中间 step 禁用 post_verify middleware（中间步骤测试可能不全通过）
- 最后一个 step 启用 post_verify（全量测试验证）
- 单步 Coder max_turns=15（防止单步失控）

---

## 6. CLI 集成

```bash
# 单体模式（默认，现有行为）
macs run "修复 bug" -w ./workspace

# 双角色模式
macs run "修复 bug" -w ./workspace --plan

# 只看计划不执行
macs run "修复 bug" -w ./workspace --plan --plan-only

# 搭配 admin 调试
macs run "修复 bug" -w ./workspace --plan --admin acf
```

---

## 7. 评测设计

| 对比项 | 单体 2.0 | Planner+Coder |
|--------|---------|---------------|
| L8 成功率 | 基线 | 目标 ≥ 基线 |
| L9 成功率 | 基线 | 目标 > 基线 |
| L10 成功率 | 基线 | 目标 > 基线 |
| Token 总消耗 | 基线 | 观测（可能更高或更低） |
| 代码理解工具使用率 | 基线 | 目标 > 基线（Planner 强制使用） |

---

## 8. 验收标准

| 项目 | 标准 |
|------|------|
| 单元测试 | `test_planner.py` 全过 |
| CLI 集成 | `--plan` 和 `--plan-only` 正常工作 |
| Plan 结构 | Planner 输出包含 `read_files` 且非空 |
| Isolate | Coder 不看到 Planner 推理过程 |
| 中间 step | 不触发 post_verify，最后 step 触发 |
| 回归 | 不带 `--plan` 时行为不变 |
| 评测对比 | L8-L10 有 Planner+Coder vs 单体 2.0 的对比数据 |

---

## 9. 风险与缓解

| 风险 | 缓解 |
|------|------|
| Planner 输出的 Plan 质量差 | PydanticAI 结构化输出 + 重试；Plan 展示给用户可审查 |
| qwen3.5-flash 结构化输出不稳定 | result_type 有 schema 约束；失败时报错而非默默继续 |
| 两次 LLM 调用的总成本高于单体 | 评测对比，如果成本优势不明显则需调整策略 |
| Planner 遗漏关键 read_files | Coder 仍有完整工具集，可自行 read_file 补充 |
| 中间 step 失败连锁后续 step | 继续执行但标记失败，整体结果体现部分完成 |

---

## 10. 实施顺序

| 步骤 | 内容 | 文件 |
|------|------|------|
| 1 | PLANNER_SYSTEM_PROMPT | `prompts.py` |
| 2 | PlanStep/TaskPlan 模型 + PlannerRunner | `planner.py` (新) |
| 3 | compile_step_context + display_plan | `planner.py` |
| 4 | run_planned_task 编排循环 | `planner.py` |
| 5 | AgentRunner.run() 增加 post_verify 参数 | `agent.py` |
| 6 | CLI --plan/--plan-only + 结果展示 | `cli.py` |
| 7 | 测试覆盖 | `test_planner.py` (新) |
| 8 | 文档更新 | backlog, progress |
