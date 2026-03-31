# Phase 1 设计文档：单体 Agent 运行时

**作者**：TL（开发团队负责人）
**日期**：2026-03-20
**状态**：待 Review
**前置文档**：`docs/MACS.md` v2.2, `docs/phase0-design.md`, `docs/research.md`

---

## 0. 设计总纲

Phase 1 的目标是让 MACS 从"能说话的空壳"变成"能读写文件、执行命令、自我纠错的编程助手"。

### 里程碑概览

| 里程碑 | 内容 | 预期工时 |
|--------|------|---------|
| M1.1 | 工具系统（bash + read_file + write_file + list_dir）+ bash-only 基线测试 | 2-3 天 |
| M1.2 | Agent Loop + 自我纠错循环（执行→观察→决策→修复→验证）| 3-4 天 |
| M1.3 | 上下文压缩（基于 M1.2 暴露的实际数据设计） | 2-3 天 |
| M1.4 | 能力基线评测（L1-L5 任务集 + pydantic-evals） | 2-3 天 |

### 核心设计原则

1. **极简工具起步**（mini-swe-agent 哲学）：4 个工具起步，用评测数据决定是否加更多
2. **Protocol 驱动**（mini-swe-agent）：Agent/Tool/Environment 三层解耦
3. **可观测性优先**（Phase 0 遗产）：每次工具调用都有结构化日志
4. **序列化约束**（Phase 3 预留）：所有 State 对象必须是 Pydantic Model

### 目录结构增量（Phase 1 完成后新增）

```
src/macs/
├── tools/
│   ├── __init__.py
│   ├── base.py          # ToolResult Pydantic Model
│   ├── bash.py           # bash 工具
│   ├── read_file.py      # 读文件工具
│   ├── write_file.py     # 写文件工具
│   └── list_dir.py       # 列目录工具
├── agent.py              # Agent Loop 编排
├── compaction.py          # 上下文压缩
└── ...（Phase 0 模块不变）
tests/
├── test_tools.py
├── test_agent_loop.py
├── test_compaction.py
└── evals/
    ├── __init__.py
    ├── tasks/             # L1-L5 评测任务
    │   ├── l1_syntax_fix/
    │   ├── l2_logic_fix/
    │   ├── l3_write_test/
    │   ├── l3_5_cross_file/
    │   ├── l4_refactor/
    │   └── l5_create_cli/
    └── run_evals.py       # pydantic-evals 评测入口
```

---

## 1. M1.1 工具系统

### 验收标准

- 4 个工具（bash / read_file / write_file / list_dir）通过单元测试
- 路径越界被拦截；命令白名单生效；超时进程被强杀
- bash-only 基线测试：Agent 只靠 bash 工具完成简单 Bug 修复
- write_file 日志记录写入模式（全文重写 / 局部修改）

### 技术方案

#### 1.1 工具结果模型

所有工具返回统一的 `ToolResult`，满足序列化约束：

```python
# src/macs/tools/base.py
from pydantic import BaseModel

class ToolResult(BaseModel):
    """工具执行结果（Pydantic Model，可序列化）。"""
    success: bool
    output: str
    error: str | None = None
    metadata: dict = {}
```

`metadata` 用于记录工具特有信息，如 write_file 的写入模式。

#### 1.2 bash 工具

```python
# src/macs/tools/bash.py — 接口设计
import asyncio
import subprocess
from macs.config import MacsConfig

async def bash_tool(command: str, *, config: MacsConfig) -> ToolResult:
    """在 subprocess 中执行 shell 命令。

    安全机制：
    - 命令白名单校验（config.allowed_commands）
    - 超时强杀（默认 30s）
    - 工作目录限制（config.workspace）
    """
```

**白名单机制**：解析命令的第一个 token，与 `config.allowed_commands` 比对。不在白名单内的命令拒绝执行并返回错误。

**超时控制**：`asyncio.wait_for(process.communicate(), timeout=30)`，超时后 `process.kill()`。

#### 1.3 read_file 工具

```python
# src/macs/tools/read_file.py — 接口设计
async def read_file_tool(
    path: str,
    *,
    offset: int | None = None,
    limit: int | None = None,
    workspace: str,
) -> ToolResult:
    """读取文件内容。

    安全机制：
    - 路径必须在 workspace 内（防止路径遍历）
    - 二进制文件检测并拒绝
    - 大文件截断（默认 10000 行）+ 提示 Agent 用 offset/limit
    """
```

输出格式：带行号的文本，便于 Agent 定位修改位置。

#### 1.4 write_file 工具

```python
# src/macs/tools/write_file.py — 接口设计
async def write_file_tool(
    path: str,
    content: str,
    *,
    workspace: str,
) -> ToolResult:
    """写入文件内容（全文重写模式）。

    安全机制：
    - 路径必须在 workspace 内
    - 写入前备份原文件（.bak）
    - 日志记录写入模式和变更统计

    metadata 记录：
    - write_mode: "create" | "overwrite"
    - original_lines: int（原文件行数，0 表示新建）
    - new_lines: int（新文件行数）
    - changed_ratio: float（变更比例，用于评测分析）
    """
```

**B-004 落地**：write_file 的 metadata 中记录 `write_mode` 和 `changed_ratio`。M1.1 评测时分析这些数据，判断 Agent 是否倾向全文重写。Phase 2 M2.1 精准编辑将引入 search_replace 工具解决此问题。

#### 1.5 list_dir 工具

```python
# src/macs/tools/list_dir.py — 接口设计
async def list_dir_tool(
    path: str = ".",
    *,
    workspace: str,
) -> ToolResult:
    """列出目录内容。

    输出：结构化的文件/目录列表，含类型和大小。
    安全机制：路径必须在 workspace 内。
    """
```

#### 1.6 工具注册到 PydanticAI Agent

使用 `@agent.tool` 装饰器注册，通过 `RunContext[AgentDeps].deps` 注入配置：

```python
# src/macs/agent.py 中的工具注册示意
from pydantic import BaseModel

class AgentDeps(BaseModel):
    """Agent 依赖（Pydantic Model，可序列化）。"""
    workspace: str
    allowed_commands: list[str]
    max_command_timeout: int = 30

@agent.tool
async def bash(ctx: RunContext[AgentDeps], command: str) -> str:
    result = await bash_tool(command, config=...)
    # 记录到 cost tracker
    return result.output if result.success else f"ERROR: {result.error}"
```

#### 1.7 测试策略

- `test_tools.py`：每个工具的正常路径 + 安全拦截（路径越界、白名单、超时）
- bash-only 基线测试：给 Agent 只注册 bash 工具，让它修复一个简单 bug

---

## 2. M1.2 Agent Loop + 自我纠错循环

### 验收标准

- Agent 能通过工具与本地文件系统交互（读文件、写文件、执行命令）
- 自我纠错：给定故意写错的 `math_utils.py`，Agent 全自动修复并跑通 pytest
- 连续 5 次运行成功率 ≥ 80%
- 10 轮以上纠错循环不因上下文超限崩溃
- 日志中清晰可见"读取→分析→修改→测试→判断"的循环过程

### 技术方案

#### 2.1 Agent Loop 架构

参考 mini-swe-agent 的线性循环 + OpenCode 的 Plan/Build 角色思想：

```python
# src/macs/agent.py — 核心编排
from pydantic_ai import Agent
from macs.config import MacsConfig
from macs.llm import create_model
from macs.cost import SessionCostTracker, LLMCallLog, estimate_cost
from macs.retry import RetryConfig, with_retry

SYSTEM_PROMPT = """你是 MACS，一个编程助手。你可以：
1. 用 bash 执行命令
2. 用 read_file 读取文件
3. 用 write_file 写入文件
4. 用 list_dir 查看目录

工作流程：
- 先理解任务，用 list_dir 和 read_file 了解项目结构
- 制定修改计划
- 用 write_file 修改代码
- 用 bash 运行测试验证
- 如果测试失败，分析错误并重试
- 测试全部通过后，报告完成

重要规则：
- 每次修改后必须运行测试
- 如果连续 3 次修改同一个文件但测试仍失败，重新审视你的方案
- 不要执行危险命令
"""

class AgentRunner:
    """Agent Loop 编排器。"""

    def __init__(self, config: MacsConfig, tracker: SessionCostTracker):
        self.config = config
        self.model = create_model(config)
        self.tracker = tracker
        self.agent = self._build_agent()

    def _build_agent(self) -> Agent:
        agent = Agent(
            self.model,
            instructions=SYSTEM_PROMPT,
            deps_type=AgentDeps,
        )
        # 注册 4 个工具
        self._register_tools(agent)
        return agent

    async def run(self, task: str) -> AgentRunResult:
        """执行任务，返回结构化结果。"""
        deps = AgentDeps(
            workspace=self.config.workspace,
            allowed_commands=self.config.allowed_commands.split(","),
        )
        result = await with_retry(
            lambda: self.agent.run(task, deps=deps),
            RetryConfig(),
            console,
        )
        # 记录日志和成本
        self._log_run(result)
        return AgentRunResult(
            output=str(result.output),
            usage=result.usage(),
            tool_calls=...,  # 从 result 中提取
        )
```

#### 2.2 CLI 集成：run 子命令

```python
# cli.py 新增 run 子命令
@app.command()
def run(task: str = typer.Argument(..., help="要执行的编程任务")) -> None:
    """执行编程任务（Agent Loop + 自我纠错）。"""
    async def _run():
        config = MacsConfig()
        tracker = SessionCostTracker(LOG_DIR)
        setup_framework_logging(LOG_DIR)
        runner = AgentRunner(config, tracker)
        result = await runner.run(task)
        # 打印结果和成本汇总
    asyncio.run(_run())
```

#### 2.3 最大轮次控制

PydanticAI 的 `Agent.run()` 支持 `max_result_retries` 参数控制工具调用轮次。结合 `config.max_turns`：

```python
result = await self.agent.run(
    task,
    deps=deps,
    usage_limits=UsageLimits(request_limit=self.config.max_turns),
)
```

当达到 `max_turns` 时，PydanticAI 抛出 `UsageLimitExceeded`，我们捕获并记录为"放弃"。

#### 2.4 纠错循环的关键：系统提示设计

调研发现，纠错能力 80% 取决于系统提示的质量，20% 取决于工具设计。关键要素：

1. **强制测试**：系统提示中明确要求"每次修改后必须运行测试"
2. **失败分析**：要求 Agent 在重试前分析错误原因，而非盲目修改
3. **退出条件**：测试全部通过 → 报告完成；达到最大轮次 → 报告放弃

Phase 2 的确定性 Middleware（M2.5）会将"修改后跑测试"从提示词建议升级为硬编码强制。

#### 2.5 测试策略

- `test_agent_loop.py`：
  - 工具调用集成测试（mock LLM，验证工具调用链路）
  - 最大轮次控制测试
- 手动验证：
  - `uv run macs run "修复 math_utils.py 中的 bug"` — 观察纠错循环
  - 连续跑 5 次，记录成功率

---

## 3. M1.3 上下文压缩

### 验收标准

- 10 轮以上纠错循环后，上下文 token 数不超过模型窗口的 80%
- 压缩后的后续轮次推理质量不明显下降（通过评测验证）
- 压缩过程对用户透明（日志中可见压缩事件）

### 调研基础

| 项目 | 策略 | 优点 | 缺点 |
|------|------|------|------|
| OpenCode | `compaction agent`（用 LLM 摘要）+ `prune`（修剪旧工具输出）| 双机制互补 | 社区反馈不稳定 |
| Aider | `--max-chat-history-tokens` + weak model 摘要 | 简单可控 | 只是软限制 |
| mini-swe-agent | 无 | 零复杂度 | 长任务必爆 |
| Open SWE | 文件外置 + 子 Agent 隔离 | 从源头减少上下文 | 架构复杂度高 |

### 技术方案：三层压缩策略

综合调研结果，采用**渐进式三层压缩**，从低成本到高成本依次触发：

#### 第一层：工具输出修剪（prune）— 零 LLM 调用成本

参考 OpenCode 的 `prune: true` 机制。工具输出是上下文膨胀的最大来源（一次 `read_file` 可能返回数百行）。

```python
# src/macs/compaction.py

class CompactionConfig(BaseModel):
    """压缩配置（Pydantic Model，可序列化）。"""
    context_threshold: float = 0.75  # 触发压缩的上下文占比
    prune_tool_output_to: int = 50   # 旧工具输出截断到 N 行
    max_history_tokens: int = 24000  # Qwen3-Max 32K 窗口的 75%
    summary_model: str | None = None # 摘要用的模型（None = 用当前模型）

def prune_tool_outputs(messages: list[dict], keep_last_n: int = 3) -> list[dict]:
    """修剪旧的工具输出，只保留最近 N 轮的完整输出。

    更早的工具输出截断为前 5 行 + "...(已截断，共 X 行)"。
    系统提示和用户消息不动。
    """
```

**触发条件**：每轮工具调用后检查总 token 数，超过 `context_threshold` 时触发。

#### 第二层：历史摘要（compaction）— 1 次 LLM 调用

参考 OpenCode 的 compaction agent 和 Aider 的 weak model 摘要。当 prune 后仍超限时，用 LLM 将早期对话历史压缩为一段摘要。

```python
async def compact_history(
    messages: list[dict],
    model,
    keep_last_n: int = 4,
) -> list[dict]:
    """将早期对话历史压缩为摘要。

    保留：系统提示 + 最近 N 轮完整对话。
    压缩：更早的对话用 LLM 生成一段结构化摘要，替换原始消息。

    摘要格式：
    - 已完成的操作列表
    - 当前文件状态
    - 遇到的错误和已尝试的修复
    - 下一步计划
    """
```

**摘要提示词设计**（关键）：

```
请将以下对话历史压缩为结构化摘要，保留所有关键信息：
1. 已完成的操作（文件读写、命令执行）
2. 当前项目/文件状态
3. 遇到的错误及已尝试的修复方案
4. 尚未解决的问题
不要遗漏任何文件路径、错误信息或测试结果。
```

#### 第三层：token 预算硬限制 — 最后防线

参考 Aider 的 `--max-chat-history-tokens`。如果前两层都无法将上下文压到窗口内，强制截断最早的消息（保留系统提示和最近 2 轮）。

```python
def enforce_token_limit(messages: list[dict], max_tokens: int) -> list[dict]:
    """硬限制：强制截断到 max_tokens 以内。

    保留：系统提示（第一条）+ 最近 2 轮对话。
    中间的全部丢弃，插入一条 "[上下文已截断]" 提示。
    """
```

#### 压缩流程

```
每轮工具调用后：
  1. 估算当前 token 数
  2. 如果 < 75% 窗口 → 不压缩
  3. 如果 75%-90% → 触发第一层（prune 旧工具输出）
  4. 如果仍 > 90% → 触发第二层（LLM 摘要早期历史）
  5. 如果仍 > 95% → 触发第三层（硬截断）
  6. 记录压缩事件到日志（压缩前后 token 数、压缩层级）
```

#### 测试策略

- `test_compaction.py`：
  - prune 修剪正确性（保留最近 N 轮，截断更早的）
  - token 估算准确性
  - 硬限制截断行为
- M1.2 的 10 轮长任务测试中验证压缩效果

---

## 4. M1.4 能力基线评测

### 验收标准

- 6 级难度任务集（L1-L5 + L3.5），每级 5 次运行
- 记录：成功率 / 平均轮次 / Token 成本 / 放弃率
- 使用 pydantic-evals 框架
- 每个任务附带自动化验证脚本

### 评测任务集设计

| 级别 | 任务 | 文件数 | 预期轮次 | 验证方式 |
|------|------|--------|---------|---------|
| L1 | 修复语法错误（缺少冒号） | 1 | 1-2 | pytest |
| L2 | 修复逻辑错误（加法写成减法） | 1 | 2-3 | pytest |
| L3 | 为已有函数补写单元测试 | 1 | 3-5 | pytest（测试覆盖率 ≥ 80%） |
| L3.5 | 修复跨文件 import 错误 | 2 | 3-5 | pytest |
| L4 | 重构模块（函数式→类） | 1-2 | 5-8 | pytest + ruff check |
| L5 | 从零创建 CLI 计算器工具 | 3+ | 8-15 | pytest + 功能验证 |

#### 任务目录结构

每个任务是一个独立目录，包含：

```
tests/evals/tasks/l2_logic_fix/
├── setup/                # 初始状态（故意写错的代码）
│   ├── math_utils.py
│   └── test_math.py
├── task.md               # 任务描述（给 Agent 的 prompt）
├── verify.sh             # 自动化验证脚本
└── expected/             # 预期结果（可选，用于对比）
```

#### pydantic-evals 集成

```python
# tests/evals/run_evals.py
from pydantic_evals import Dataset, Case

dataset = Dataset(
    cases=[
        Case(
            name="L1-syntax-fix",
            inputs={"task": "修复 math_utils.py 中的语法错误，使 pytest 通过"},
            expected_output={"test_passed": True},
            metadata={"level": "L1", "files": 1},
        ),
        # ... 更多 cases
    ]
)
```

#### 评测指标

每次运行记录：

```python
class EvalResult(BaseModel):
    """单次评测结果。"""
    task_level: str
    task_name: str
    success: bool
    rounds: int           # Agent 循环轮次
    total_tokens: int
    estimated_cost_usd: float
    elapsed_s: float
    abandoned: bool       # 是否因达到 max_turns 放弃
    write_mode_stats: dict  # write_file 写入模式统计
    error: str | None = None
```

5 次运行后汇总为能力雷达：

```
=== MACS 能力基线报告 ===
| 级别 | 成功率 | 平均轮次 | 平均成本 | 放弃率 |
|------|--------|---------|---------|--------|
| L1   | 100%   | 1.4     | $0.001  | 0%     |
| L2   | 80%    | 2.8     | $0.003  | 0%     |
| ...  |        |         |         |        |
```

---

## 5. 依赖清单增量

Phase 1 不新增外部依赖。所有工具用 Python 标准库实现（subprocess、pathlib、os）。pydantic-evals 已随 pydantic-ai 安装。

---

## 6. 风险与缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| Agent 倾向全文重写而非局部修改 | 大文件场景下引入意外变更 | write_file 记录 changed_ratio，评测中监控；Phase 2 引入 search_replace |
| 纠错循环陷入死循环 | Token 浪费，任务超时 | max_turns 硬限制 + "连续 3 次同文件修改失败则重新审视" 提示 |
| 上下文压缩丢失关键信息 | 后续轮次推理质量下降 | 结构化摘要保留文件路径/错误信息/测试结果；评测中对比压缩前后成功率 |
| Qwen3-Max 的 tool calling 不稳定 | 工具调用格式错误 | PydanticAI 内置重试（ModelRetry）；系统提示中给出工具调用示例 |
| 评测任务设计偏差 | 基线数据不可靠 | 每个任务先人工验证可解性；L1-L2 必须 100% 可解 |

---

## 7. Sprint 计划

| Sprint | 里程碑 | 预期工时 | 交付物 |
|--------|--------|---------|--------|
| Sprint 5 | M1.1 工具系统 | 2-3 天 | tools/ 4 个工具 + test_tools.py + bash-only 基线 |
| Sprint 6 | M1.2 Agent Loop + 纠错 | 3-4 天 | agent.py + run 命令 + 5 次纠错成功率 ≥ 80% |
| Sprint 7 | M1.3 上下文压缩 | 2-3 天 | compaction.py + 10 轮长任务验证 |
| Sprint 8 | M1.4 能力评测 | 2-3 天 | evals/ 任务集 + 基线报告 |

**总计**：10-13 天完成 Phase 1 全部 4 个里程碑。

---

*设计文档结束。待 Dx 和 C 老师 Review 后启动 M1.1。*
