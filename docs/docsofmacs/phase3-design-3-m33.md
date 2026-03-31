# Phase 3 Design 3：M3.3 Planner+Coder 完整设计

**覆盖里程碑**：M3.3（Planner+Coder 双角色编排 — 完整版）
**前置依赖**：M3.1（代码理解工具）+ M3.2（确定性门控）已交付
**设计日期**：2026-03-30
**状态**：待 Dx 审批

---

## 1. 战略定位与核心假设

### 1.1 为什么需要 Planner+Coder

Phase 2 的 L10（700 行电商系统拆分为 8 模块）暴露了单体 Agent 的三个系统性瓶颈：

1. **上下文过载**：Agent 需要同时理解 480 行源文件 + 414 行测试文件 + 8 个目标模块的依赖关系，单次上下文装不下
2. **角色混淆**：Agent 在"分析模块边界"和"写具体代码"之间反复跳跃，导致凭记忆重写而非精确复制（B-026）
3. **盲目执行**：Agent 不知道该先读什么文件，浪费大量轮次在探索上（L10 记录中平均 5 轮用于定位）

Planner+Coder 的核心价值是 **Isolate**——将"想清楚做什么"和"动手去做"分离到不同的上下文中。

### 1.2 核心假设（需评测验证）

| # | 假设 | 验证方式 |
|---|------|---------|
| H1 | Planner 的结构化 Plan 能提升复杂任务成功率 | L10 `--plan` vs 单体对比 |
| H2 | `symbols_to_extract` 能减少 Coder "凭记忆重写"的问题 | 观察 Coder 是否精确复制 |
| H3 | `read_files` 预注入能减少 Coder 的探索轮次 | 对比平均轮次 |
| H4 | Isolate（每步独立上下文）能降低单步 token 消耗 | 对比总 token |

### 1.3 设计哲学

- **Isolate 是核心能力**（`cchat-p3.md`）：Coder 只看到当前步骤需要的信息
- **契约优于散文**（`cchat-p3.md`）：Plan 是 Pydantic Model，不是自然语言
- **编排即 Prompt**（`cchat-p3.md`）：Coder "看到什么"比提示词怎么写更重要
- **SQLite 精神**（`view.md`）：纯 Python 函数调用，不引入新框架
- **认知分层**（`view.md` C老师建议）：战略层（analysis）→ 战术层（symbols/imports）→ 操作层（Coder 执行）

---

## 2. 数据结构

### 2.1 PlanStep — 最小执行单元

```python
class PlanStep(BaseModel):
    description: str                    # 这一步要做什么
    target_files: list[str]             # 需要创建/修改的文件
    read_files: list[str]               # Coder 执行前需要预读的文件
    action_type: Literal["create", "modify", "delete", "test"]
    verify_command: str | None          # 验证命令
    symbols_to_extract: list[str]       # 从源文件提取的具体符号名（类/函数）
    import_hints: list[str]             # 目标文件需要的 import 语句提示
```

**字段设计理由**：

| 字段 | 来源 | 解决的问题 |
|------|------|-----------|
| `read_files` | Dx 提议 | L10 暴露的"Agent 不知道该先读什么" |
| `symbols_to_extract` | C老师"认知分层"建议 | L10 暴露的"凭记忆重写而非精确复制" |
| `import_hints` | C老师"认知分层"建议 | Coder 不需要猜测依赖关系 |
| `verify_command` | 确定性门控延伸 | 每步可独立验证 |

### 2.2 TaskPlan — Planner 完整输出

```python
class TaskPlan(BaseModel):
    clarification_needed: list[str] | None  # 需要用户澄清的问题
    analysis: str                           # 任务整体分析
    steps: list[PlanStep]                   # 执行步骤列表
    estimated_complexity: Literal["low", "medium", "high"]
```

`clarification_needed` 解决 C老师指出的"问题定义"缺失——真实场景中 80% 时间花在搞清楚做什么。

### 2.3 运行结果

```python
class StepResult(BaseModel):
    step_idx: int
    description: str
    success: bool
    output: str
    turns: int
    input_tokens: int
    output_tokens: int
    cost_usd: float

class PlannedRunResult(BaseModel):
    plan: TaskPlan
    step_results: list[StepResult]
    planner_input_tokens: int
    planner_output_tokens: int
    planner_cost_usd: float
    total_input_tokens: int
    total_output_tokens: int
    total_cost_usd: float
    total_turns: int
    elapsed_ms: int
    success: bool
```

---

## 3. Planner Agent

### 3.1 角色定义

只读分析专家。从工具层面强制只读——没有 bash/write_file/edit_file。

### 3.2 工具集（5 个只读工具）

| 工具 | 用途 | 来源 |
|------|------|------|
| `list_dir` | 目录结构 | Phase 1 |
| `read_file` | 文件内容 | Phase 1 |
| `get_symbols` | 函数/类签名 | M3.1 |
| `find_references` | 符号引用追踪 | M3.1 |
| `get_dependencies` | import 依赖 | M3.1 |

### 3.3 输出约束

- PydanticAI `output_type=TaskPlan` 强制结构化输出
- Qwen3.5-flash thinking mode 与 `tool_choice=required` 冲突，Planner 禁用 thinking（`enable_thinking: False`）
- `UsageLimits(request_limit=20)` 防止 Planner 无限探索

### 3.4 系统提示词要点

- 步骤粒度：每步对应一个可独立验证的功能变更
- `read_files` 是最关键字段：Coder 不会看到 Planner 的分析过程
- `symbols_to_extract`：重构任务中必须列出具体符号名
- `import_hints`：为目标文件提供依赖提示
- `clarification_needed`：任务有歧义时主动追问

---

## 4. Coder 上下文编译

编排层为每个 step 编译最小化上下文（`compile_step_context`）：

```
1. 步骤位置："你正在执行 N 步计划的第 M 步"
2. 任务背景：plan.analysis（仅结论，非推理过程）
3. 当前步骤：step.description
4. 目标文件列表
5. 符号提取指令："请从源文件中精确复制这些符号的完整实现"
6. import 提示
7. 预读文件内容（read_files 的实际内容，截断 8000 字符/文件）
8. 验证命令
```

**Isolate 体现**：
- Coder 不看到 Planner 的工具调用过程
- Coder 不看到其他 step 的细节
- 每个 step 的 Coder 是独立实例，无状态共享
- `read_files` 预注册到 `_read_files` 集合，绕过 `pre_edit_read_check` 门控

---

## 5. 编排循环

### 5.1 主流程

```
用户输入任务
    ↓
Planner.plan(task) → TaskPlan
    ↓
[clarification_needed 非空？] → 暂停追问 → 用户回答 → 重新 plan
    ↓
展示 Plan（Plan Preview）
    ↓
[用户确认？] → Enter 继续 / n 取消
    ↓
for step in plan.steps:
    context = compile_step_context(step)
    coder = AgentRunner(config)
    coder._read_files = {预读文件}
    result = coder.run(context, post_verify=(step == last))
    ↓
展示摘要
```

### 5.2 关键决策

| 决策 | 选择 | 理由 |
|------|------|------|
| Replan | 不做 | 保持归因简洁；评测数据驱动后续决策 |
| 中间 step post_verify | 禁用 | 中间步骤测试可能不全通过 |
| 最后 step post_verify | 启用 | 全量测试验证 |
| 单步 max_turns | 15 | 防止单步失控 |
| Plan Preview | 默认开启 | C老师"沉默时刻"建议；评测模式 auto_approve |
| Clarification | 默认开启 | C老师"问题定义"建议；评测模式跳过 |

---

## 6. CLI 集成

```bash
# 单体模式（默认）
macs run "修复 bug" -w ./workspace

# Planner+Coder 模式
macs run "修复 bug" -w ./workspace --plan

# 只看计划不执行
macs run "修复 bug" -w ./workspace --plan --plan-only

# 搭配 admin 调试
macs run "修复 bug" -w ./workspace --plan --admin acf

# 无参数直接进入 chat
macs
```

---

## 7. 拟真验证场景

不使用人造 benchmark。使用一个真实的、完整的项目场景来验证 M3.3。

### 7.1 场景：开源博客引擎的 API 层重构

**背景**：一个 Python 博客引擎项目，当前所有 API 逻辑写在一个 `app.py` 中（约 500 行），混合了路由定义、请求校验、业务逻辑、数据库操作和错误处理。项目有完整的测试套件。

**任务**：将 `app.py` 拆分为分层架构：
- `routes.py` — 路由定义和请求解析
- `schemas.py` — 请求/响应数据模型和校验
- `services.py` — 业务逻辑（文章 CRUD、评论、标签）
- `repository.py` — 数据访问层
- `errors.py` — 统一错误处理
- `app.py` — 精简为应用入口（< 30 行）

**为什么这个场景有效**：
1. **多文件依赖**：拆分后 6 个文件之间有明确的依赖链（routes → services → repository）
2. **精确复制压力**：业务逻辑中有大量具体的校验规则、错误码、SQL 查询，凭记忆重写必然出错
3. **Planner 价值**：需要先分析依赖关系确定拆分边界，再按依赖顺序逐层创建
4. **symbols_to_extract 价值**：每个新模块需要从 `app.py` 中提取具体的函数/类
5. **测试覆盖**：完整的测试套件确保重构不破坏功能
6. **真实规模**：500 行 + 6 文件 + 完整测试，接近真实项目的小型重构

### 7.2 验证方法

**对比实验**：同一任务分别用单体模式和 `--plan` 模式各跑 2 次。

**观测指标**：

| 指标 | 含义 |
|------|------|
| 成功率 | 测试全部通过 |
| 总轮次 | Agent 的 tool call 总数 |
| 总 token | 输入 + 输出 token 总量 |
| 总成本 | USD |
| 耗时 | 秒 |
| Plan 质量 | `symbols_to_extract` 填充率、`read_files` 覆盖率 |
| Coder 精确复制率 | 是否从源文件复制而非重写 |
| 探索轮次 | Coder 用于 read_file/list_dir 的轮次占比 |

### 7.3 成功标准

| 条件 | 标准 |
|------|------|
| 基本功能 | `--plan` 模式能完整执行，不崩溃 |
| Plan 结构 | Planner 输出包含 `read_files` 且非空 |
| Isolate 验证 | Coder 不看到 Planner 推理过程 |
| Plan Preview | 执行前展示计划，用户可确认/取消 |
| 回归 | 不带 `--plan` 时行为不变 |
| 对比数据 | 有单体 vs Planner+Coder 的完整对比 |

---

## 8. 已实现状态

以下组件已在前序开发中实现并通过测试（170 passed, 0 failures）：

| 组件 | 文件 | 状态 |
|------|------|------|
| PlanStep / TaskPlan 数据模型 | `planner.py` | ✅ 含战术字段 + clarification |
| PlannerRunner（只读 Agent） | `planner.py` | ✅ 5 个只读工具 |
| compile_step_context | `planner.py` | ✅ 含符号/import 注入 |
| run_planned_task 编排循环 | `planner.py` | ✅ 含 Plan Preview + clarification |
| PLANNER_SYSTEM_PROMPT | `prompts.py` | ✅ 含新字段引导 |
| AgentRunner.run(post_verify) | `agent.py` | ✅ |
| CLI --plan / --plan-only | `cli.py` | ✅ |
| 默认入口 chat | `cli.py` | ✅ |
| 单元测试 | `test_planner.py` | ✅ 26 tests |

---

## 9. 待实现

| 项目 | 优先级 | 说明 |
|------|--------|------|
| 拟真验证场景构建 | 高 | 构建博客引擎项目 + 测试套件 |
| 单体 vs --plan 对比实验 | 高 | 各跑 2 次，收集完整指标 |
| Planner 输出质量分析 | 中 | 检查 symbols_to_extract 填充率 |
| clarification 触发验证 | 低 | 需要模糊任务描述来触发 |

---

## 10. 风险与缓解

| 风险 | 缓解 |
|------|------|
| Planner Plan 质量差 | PydanticAI 结构化输出 + 重试；Plan Preview 让用户可审查 |
| qwen3.5-flash 结构化输出不稳定 | output_type 有 schema 约束；已验证基本可用 |
| 两次 LLM 调用总成本高于单体 | 评测对比，Isolate 可能降低 Coder 的 token 消耗 |
| Planner 遗漏关键 read_files | Coder 仍有完整工具集，可自行 read_file 补充 |
| 中间 step 失败连锁后续 step | 继续执行但标记失败，整体结果体现部分完成 |
| Planner thinking mode 冲突 | 已修复：Planner 禁用 thinking mode |
