# MACS 技术合作回复文档 — 致 EvoCore 架构组

> **文档版本**：v1.0
> **日期**：2026-03-30
> **作者**：MACS 项目组
> **回复对象**：EvoCore 项目技术合作需求文档 v0.1-draft

---

## 一、MACS 系统概述

### 1.1 项目定位

**MACS（Multi-Agent Coding System）** 是一个基于 PydanticAI 框架构建的多智能体编程系统。核心定位：

> 以 LLM 驱动的 Agent 自主完成代码理解、编写、测试、修复的完整闭环。

MACS 当前处于 **Phase 3（多智能体编排）** 开发阶段，已完成从单体 Agent 到 Planner + Coder 双角色架构的演进。

### 1.2 当前能力概览

| 能力维度 | 状态 | 说明 |
|----------|------|------|
| 文件读写 | ✅ 生产就绪 | read_file / write_file / edit_file（SEARCH/REPLACE 三级匹配） |
| Shell 命令执行 | ✅ 生产就绪 | subprocess + 命令白名单 + 危险命令拦截 |
| 代码理解 | ✅ 已验证 | tree-sitter AST 解析 → 符号提取 / 引用搜索 / 依赖分析 |
| 自我纠错循环 | ✅ 已验证 | 修改 → 测试 → 分析错误 → 修复，确定性 Middleware 强制跑测试 |
| 上下文压缩 | ✅ 已验证 | 三层渐进式（prune → LLM 摘要 → 硬截断），Scratchpad 保护 |
| 多 Agent 编排 | ⚠️ Alpha | Planner（只读分析）+ Coder（执行）双角色，结构化 Plan 传递 |
| 成本追踪 | ✅ 生产就绪 | 每次 LLM 调用记录 token/成本/耗时，会话级汇总 |
| LLM 可替换 | ✅ 生产就绪 | 通过 OpenAI 兼容接口支持 Qwen / DeepSeek / Claude 等 |
| Docker 沙盒 | ❌ 未实现 | 当前为 subprocess + 白名单模式，Docker 在技术债清单中 |

### 1.3 开发阶段

| Phase | 内容 | 状态 |
|-------|------|------|
| Phase 0 | 基建与可观测性 | ✅ 已完成 |
| Phase 1 | 单体 Agent 运行时 | ✅ 已完成 |
| Phase 2 | Coding Agent 专业化 | ✅ 已完成 |
| Phase 3 | 多智能体编排 | 🔧 开发中（M3.1-M3.3 已完成，M3.4+ 进行中） |
| Phase 4 | 生产化加固 | 📋 规划中 |

---

## 二、回应评估维度

### 2.1 定位匹配度

**核心定位**：MACS 是一个**进程内的多 Agent 编程执行引擎**，不是独立平台或 Web 服务。

在 EvoCore 提出的光谱上：

```
单 Agent 代码执行器 ←——————●————→ 完整的多 Agent 编排平台
                      ↑ MACS 在这里
```

MACS 已超越单 Agent 执行器（具备 Planner + Coder 双角色），但尚未达到完整编排平台（缺少 Reviewer Agent、pydantic-graph 状态机、HITL 审批节点）。

**关于可嵌入性**：

MACS 当前设计为 **CLI 工具**（通过 `typer` 构建），而非 SDK/库。但其核心执行逻辑封装在两个独立的 Python 类中，具备被提取为 SDK 的结构基础：

| 组件 | 类 | 职责 | 可独立使用 |
|------|-----|------|-----------|
| 单体执行引擎 | `AgentRunner` | 构建 Agent、注册工具、执行任务循环、后置验证 | ✅ 是 |
| 规划引擎 | `PlannerRunner` | 只读分析、生成结构化 TaskPlan | ✅ 是 |
| 编排循环 | `run_planned_task()` | Planner → Coder 逐步执行 | ✅ 是 |
| CLI 层 | `cli.py` | 用户交互、参数解析、展示 | ❌ 不需要引入 |

**最小可用单元**：`AgentRunner` 类（约 800 行，含工具注册和执行循环）。这是 EvoCore 最可能需要的核心组件——给定任务描述和 workspace 路径，Agent 自主执行直到完成或超时。

### 2.2 架构侵入性

逐项回应 EvoCore 的控制权需求：

#### 启停控制

**当前状态**：支持。

```python
from macs.agent import AgentRunner, AgentRunResult
from macs.config import MacsConfig
from macs.cost import SessionCostTracker

config = MacsConfig(
    api_key="sk-xxx",
    llm_model="qwen3.5-flash",
    workspace="/path/to/workspace",
    max_turns=30,               # 最大轮次（超时自动放弃）
    cost_budget_usd=0.10,       # 成本预算（超限自动熔断）
)
tracker = SessionCostTracker(log_dir=Path("logs"))
runner = AgentRunner(config, tracker)

# 异步执行
result: AgentRunResult = await runner.run("修复 app.py 中的 bug")

# result 是 Pydantic Model，包含：
# - output: str           最终输出文本
# - total_requests: int   LLM 调用轮次
# - input_tokens: int     输入 token 总量
# - output_tokens: int    输出 token 总量
# - estimated_cost_usd: float  估算成本
# - elapsed_ms: int       耗时
# - tool_calls: list      工具调用 Trace
# - abandoned: bool       是否因超限放弃
# - gate_events: list     门控事件记录
```

**需要适配的部分**：

- 当前 `AgentRunner.run()` 是 `async` 函数，EvoCore 需要在 `asyncio` 事件循环中调用。
- 强制终止（kill）需要通过 `asyncio.Task.cancel()` 实现，当前未封装为独立方法。如果 EvoCore 需要此能力，我们可以增加 `runner.cancel()` 接口。

#### 输入输出契约

**当前状态**：部分满足。

输入：`str`（任务描述自然语言）
输出：`AgentRunResult`（Pydantic Model，结构化，可序列化为 JSON）

`AgentRunResult` 的完整字段定义：

```python
class AgentRunResult(BaseModel):
    output: str                          # Agent 最终输出
    total_requests: int = 0              # LLM 调用轮次
    input_tokens: int = 0
    output_tokens: int = 0
    estimated_cost_usd: float = 0.0
    elapsed_ms: int = 0
    tool_calls: list[ToolCallRecord] = []  # 每次工具调用的名称、参数、结果
    abandoned: bool = False              # 是否因超限放弃
    skipped_tests_count: int = 0         # 跳过测试的次数
    compaction: CompactionSummary = ...  # 压缩事件统计
    gate_events: list[GateEvent] = []    # 门控事件（拦截/通过）
    code_intel_calls: int = 0            # 代码理解工具调用次数
```

**需要适配的部分**：

- EvoCore 可能需要获取 Agent 产出的**具体文件变更列表**（哪些文件被创建/修改/删除）。当前 `tool_calls` 中包含此信息（通过 `write_file` / `edit_file` 的 `args.path`），但未提取为独立字段。我们可以增加 `changed_files: list[str]` 字段。
- EvoCore 的 Meta-Agent 分析日志时，可能需要**完整的消息历史**（包括 Agent 的推理过程）。当前 `AgentRunner` 内部保存了 `_last_messages`，但未暴露为公开接口。可以增加 `get_message_history()` 方法。

#### 沙盒集成

**当前状态**：不满足。

MACS 当前的代码执行通过 `subprocess` + 命令白名单实现，**不支持 Docker 容器隔离**。这是我们的已知技术债（B-016），计划在 Phase 3 后期或 Phase 4 实现。

**对 EvoCore 的影响**：

这是合作中**最大的 gap**。EvoCore 的架构要求所有代码执行在指定的 Docker 容器内进行。解决方案有两种：

1. **EvoCore 侧适配**：EvoCore 的 Sandbox 模块负责启动 Docker 容器，将 MACS 的 workspace 挂载到容器内。MACS 的 `bash_tool` 改为向容器内执行命令（通过 `docker exec`）。
2. **MACS 侧适配**：我们实现一个 `SandboxBackend` 抽象接口，允许 EvoCore 注入自己的沙盒实现。

我们倾向于**方案 2**，因为它符合 EvoCore 的"调用方指定执行环境"需求，且对 MACS 自身的 Docker 沙盒技术债也是一次偿还。

具体设计：

```python
# 抽象接口（MACS 提供）
class SandboxBackend(ABC):
    @abstractmethod
    async def execute(self, command: str, cwd: str, timeout: int) -> tuple[str, str, int]:
        """执行命令，返回 (stdout, stderr, return_code)"""
        ...

# 默认实现（当前行为）
class SubprocessBackend(SandboxBackend):
    async def execute(self, command, cwd, timeout):
        proc = await asyncio.create_subprocess_shell(...)
        ...

# EvoCore 注入自己的实现
class DockerBackend(SandboxBackend):
    def __init__(self, container_id: str):
        self.container_id = container_id

    async def execute(self, command, cwd, timeout):
        full_cmd = f"docker exec -w {cwd} {self.container_id} sh -c '{command}'"
        ...
```

#### LLM 可替换性

**当前状态**：完全满足。

MACS 通过 `MacsConfig` 配置 LLM：

```python
config = MacsConfig(
    api_key="sk-xxx",
    llm_model="qwen3.5-flash",      # 模型名称
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",  # API 端点
    provider="alibaba",              # 供应商标识
)
```

底层使用 PydanticAI 的 `OpenAIProvider`，兼容所有 OpenAI 格式的 API（包括 Qwen、DeepSeek、Claude via proxy、本地 Ollama 等）。EvoCore 可以在进化测试中使用便宜模型（如 `qwen3.5-flash`），在生产中切换到强模型（如 `qwen3-coder-next`），只需修改 `config` 即可。

**已验证的模型**：

| 模型 | 供应商 | 验证状态 |
|------|--------|---------|
| qwen3.5-flash | 阿里云 | ✅ 170 个测试通过，7 级评测 100% |
| qwen3-max | 阿里云 | ✅ 冒烟测试通过 |
| qwen3.5-plus | 阿里云 | ✅ 可用 |
| qwen3-coder-next | 阿里云 | ✅ 可用 |
| deepseek-chat | DeepSeek | ⚠️ 冒烟测试框架就绪，API Key 未配置 |

### 2.3 依赖与精简性

#### 第三方依赖清单

```toml
# pyproject.toml — dependencies
[project]
dependencies = [
    "pydantic-ai",           # LLM Agent 框架（核心）
    "pydantic-settings",     # 类型安全配置管理
    "typer",                 # CLI 框架（SDK 模式可不引入）
    "rich",                  # 终端美化（SDK 模式可不引入）
    "truststore",            # SSL 证书管理
    "prompt-toolkit>=3.0.52",# 交互式输入（SDK 模式可不引入）
    "tree-sitter>=0.25",     # AST 解析（代码理解）
    "tree-sitter-python>=0.23", # Python 语法支持
]
```

**依赖分析**：

| 依赖 | 是否为 SDK 核心所需 | 说明 |
|------|-------------------|------|
| pydantic-ai | ✅ 必需 | Agent 构建、工具注册、执行循环的基础 |
| pydantic-settings | ✅ 必需 | 配置管理 |
| truststore | ✅ 必需 | HTTPS 调用 LLM API |
| tree-sitter | ⚠️ 可选 | 代码理解工具依赖。如果 EvoCore 不需要 get_symbols 等工具，可移除 |
| typer / rich / prompt-toolkit | ❌ 不需要 | 纯 CLI/UI 层，SDK 模式不引入 |

**SDK 最小依赖**：3 个（pydantic-ai, pydantic-settings, truststore）。

注意：`pydantic-ai` 自身依赖 `pydantic`、`httpx`、`openai` 等。完整传递依赖树约 15-20 个包。

**与 EvoCore 技术栈的兼容性**：

| EvoCore 约束 | MACS 状态 | 兼容性 |
|-------------|----------|--------|
| Python 3.11+ | MACS 要求 3.12+ | ⚠️ 需协商（MACS 使用了 3.12 的 type alias 语法） |
| ≤ 5 个第三方包 | SDK 核心 3 个 + 传递依赖 ~15 个 | ⚠️ 直接依赖满足，传递依赖超标 |
| 排除 LangChain/LlamaIndex | ✅ 不使用 | 完全兼容 |
| 排除 Web 框架/ORM | ✅ 不使用 | 完全兼容 |
| 排除向量数据库 | ✅ 不使用 | 完全兼容 |
| LLM 调用层 | MACS 用 pydantic-ai（底层 httpx + openai） | ⚠️ EvoCore 倾向 litellm 或 httpx 薄封装 |

**关于 LLM 调用层的差异**：EvoCore 倾向 litellm 或 httpx 薄封装，MACS 使用 pydantic-ai。这是一个需要讨论的点。pydantic-ai 提供了 Agent 抽象、工具注册、结构化输出、usage tracking 等能力，这些是 MACS 的核心价值。如果 EvoCore 要求替换为 litellm，等于要求重写 MACS 的 Agent 层，这不现实。

**我们的建议**：将 pydantic-ai 视为 MACS SDK 的"内部实现细节"，EvoCore 不直接与 pydantic-ai 交互，只通过 MACS 暴露的 `AgentRunner` / `run_planned_task` 接口调用。

#### 核心代码量级

| 模块 | 文件数 | 行数 | 说明 |
|------|--------|------|------|
| 源代码 (`src/macs/`) | 20 | ~4,340 | 含 CLI 层约 1,044 行 |
| 测试代码 (`tests/`) | ~20 | ~2,539 | 不含评测任务文件 |
| **SDK 核心**（去除 CLI/UI） | ~15 | **~3,300** | Agent + 工具 + 压缩 + 规划 |

### 2.4 稳定性与可靠性

#### 开发阶段

**Alpha — 接近 Beta**。

核心执行引擎（单体 Agent）经过 Phase 1-2 的完整验证，170 个自动化测试零失败。多 Agent 编排（Planner + Coder）处于 Alpha 阶段，框架已实现但评测数据尚在积累中。

#### 测试覆盖

| 类别 | 数量 | 说明 |
|------|------|------|
| 单元测试 | ~100 | 覆盖工具、压缩、配置、成本追踪等 |
| 集成测试 | ~40 | Agent Loop、门控、Planner 数据模型 |
| 冒烟测试 | ~4 | 真实 API 调用（需 API Key） |
| 评测任务 | 11 级 | L1-L11，从语法修复到 700 行系统重构 |
| **总计** | **170 passed** | `pytest` 全绿 |

#### 评测体系

MACS 建立了 L1-L11 的分级评测体系，每级任务附带自动化验证脚本：

| 级别 | 任务 | 复杂度 | 单体 Agent 成功率 |
|------|------|--------|------------------|
| L1 | 修复语法错误 | 极低 | 100% (5/5) |
| L2 | 修复逻辑错误 | 低 | 100% (5/5) |
| L3 | 补写单元测试 | 中 | 100% (5/5) |
| L3.5 | 修复多文件 bug | 中 | 100% (5/5) |
| L4 | 模块重构 | 中高 | 100% (5/5) |
| L5 | 从零创建 CLI 工具 | 高 | 100% (5/5) |
| L6 | 1300 行文件精准编辑 | 高 | 100% (2/2) |
| L7 | 长任务（触发压缩） | 高 | 100% (2/2) |
| L8-L10 | 多文件系统级任务 | 极高 | 评测进行中 |
| L11 | 762 行 API 重构 | 极高 | 评测进行中 |

#### 已知关键限制

| 限制 | 影响 | 缓解/计划 |
|------|------|----------|
| 无 Docker 沙盒 | 代码执行安全依赖白名单 | 计划 Phase 3-4 实现 |
| 无 MCP 工具协议 | 工具扩展需手写注册 | 计划 Phase 3 实现 |
| Python 3.12+ 要求 | 排除 3.11 环境 | 可协商降级 |
| 多 Agent 编排为 Alpha | Planner 质量依赖模型能力 | 持续评测优化中 |
| 无持久化会话 | 会话间状态不保留 | 计划 Phase 4 实现 |

#### 文档现状

| 文档类型 | 状态 |
|----------|------|
| 架构设计文档 | ✅ 每个 Phase 有独立设计文档 |
| API 接口文档 | ⚠️ 代码内 docstring 完整，独立文档待补 |
| 使用示例 | ⚠️ CLI 使用有文档，SDK 调用示例待补 |
| 遗留问题清单 | ✅ `docs/backlog.md` 持续维护（47 条） |
| 评测报告 | ✅ JSONL 格式持久化 |

### 2.5 可替代性评估

坦诚回答 EvoCore 的问题。

#### 如果 EvoCore 自行实现 500-1000 行的最简执行循环，会损失什么？

**会损失的关键能力**：

1. **精准编辑（edit_file）**：MACS 的 SEARCH/REPLACE 三级匹配（精确 → 模糊 → 行号）是经过 L6 级评测验证的。自行实现只有 `write_file` 全文重写，Agent 修改 1 行代码会重写整个文件，在大文件场景下 token 浪费严重且容易引入错误。

2. **三层上下文压缩**：长任务（>15 轮）必然遇到上下文窗口溢出。MACS 的 prune → LLM 摘要 → 硬截断三层流水线 + Scratchpad 不可压缩保护，是经过 L7 级评测验证的。自行实现至少需要 200-300 行专门代码，且 tool_call/tool_return 配对断裂问题（B-038）极易踩坑。

3. **确定性 Middleware**：Agent 声称"已完成"后，系统自动检测 workspace 测试文件并强制运行 pytest。Phase 1 数据显示 Agent 有 30-40% 概率跳过测试直接声称完成。这个机制将跳过率降为 0%。

4. **代码理解工具链**：tree-sitter AST 解析 → 符号提取 / 引用搜索 / 依赖分析。Agent 不需要 `read_file` 整个文件就能了解 API 表面，大幅节省 token。

5. **结构化成本追踪与预算熔断**：每次 LLM 调用自动记录 token/成本/耗时，累计成本超限自动终止。对 EvoCore 的进化测试（可能需要大量 Agent 调用）尤为重要。

6. **门控系统**：pre_edit_read_check（编辑前必须先读）、post_edit_lint_check（编辑后自动 lint）、dangerous_command_check（危险命令拦截）、cost_budget（成本熔断）。这些是从实际评测中总结的"Agent 常犯错误"的硬性防护。

#### MACS 在多 Agent 协作方面已验证的工程优化

1. **Isolate 策略**：Planner 和 Coder 使用完全独立的上下文。Coder 不看到 Planner 的推理过程，只收到编译后的 step 级任务 + 预读文件内容。这避免了上下文污染。

2. **结构化 Plan 传递**：Planner 输出 `TaskPlan`（Pydantic Model），包含步骤列表、每步的目标文件、预读文件、需提取的符号、import 提示。这不是自然语言的"计划"，而是可程序化处理的契约。

3. **Plan Preview + Clarification**：Planner 可以在任务歧义时主动追问用户，执行前展示计划供用户确认。这对 EvoCore 的 Meta-Agent 同样有价值——Meta-Agent 可以审查 Plan 后再决定是否执行。

---

## 三、合作模式建议

基于以上分析，我们建议采用 **模式 B（轻量级组件引入）+ 联合开发** 的混合模式。

### 3.1 为什么不是模式 A

MACS 整体引入存在两个障碍：
1. **Docker 沙盒未实现**：EvoCore 的核心需求，MACS 当前不满足。
2. **CLI 耦合**：MACS 的 CLI 层（typer + rich + prompt-toolkit）对 EvoCore 无价值，但当前与核心逻辑有一定耦合。

### 3.2 建议的合作方案

#### 第一阶段：核心模块提取（1-2 周）

MACS 团队将以下核心模块提取为独立可调用的 SDK 接口：

| 模块 | 接口 | 说明 |
|------|------|------|
| `AgentRunner` | `async run(task, workspace, config) -> AgentRunResult` | 单体执行引擎 |
| `run_planned_task` | `async run_planned_task(task, config, ...) -> PlannedRunResult` | Planner + Coder 编排 |
| `SandboxBackend` | 抽象接口 | 允许 EvoCore 注入 Docker 执行后端 |

具体工作：
- 将 `AgentRunner` 的构造函数改为接受可选的 `SandboxBackend` 参数
- 暴露 `get_message_history()` 和 `changed_files` 接口
- 增加 `runner.cancel()` 强制终止方法
- 编写独立的 SDK 调用示例

#### 第二阶段：沙盒对接（1 周）

EvoCore 团队实现 `DockerBackend(SandboxBackend)`，MACS 团队提供对接支持。

#### 第三阶段：联合验证（1 周）

使用 EvoCore 提出的三个验证场景 + MACS 的 L1-L7 评测任务，在 Docker 沙盒环境下完整验证。

### 3.3 双向收益

| MACS 获得 | EvoCore 获得 |
|-----------|-------------|
| Docker 沙盒实现（偿还技术债 B-016） | 经过 170 个测试验证的执行引擎 |
| 外部使用场景驱动的 SDK 化 | 精准编辑 + 三层压缩 + 门控系统 |
| EvoCore 的自进化机制反馈 | 结构化成本追踪与预算熔断 |
| 更广泛的模型验证数据 | 多 Agent 编排能力（Planner + Coder） |

---

## 四、最小可运行示例

以下是 EvoCore 可以直接调用 MACS 核心能力的最简示例：

```python
"""EvoCore 调用 MACS 执行引擎的最小示例。"""

import asyncio
from pathlib import Path

from macs.agent import AgentRunner
from macs.config import MacsConfig
from macs.cost import SessionCostTracker


async def execute_task(task: str, workspace: str) -> dict:
    """给定任务描述和工作目录，Agent 自主执行并返回结构化结果。"""

    config = MacsConfig(
        api_key="sk-your-api-key",
        llm_model="qwen3.5-flash",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        workspace=workspace,
        max_turns=30,
        cost_budget_usd=0.05,
    )

    tracker = SessionCostTracker(log_dir=Path("logs"))
    runner = AgentRunner(config, tracker)

    result = await runner.run(task)

    return {
        "success": not result.abandoned,
        "output": result.output,
        "turns": result.total_requests,
        "tokens": result.input_tokens + result.output_tokens,
        "cost_usd": result.estimated_cost_usd,
        "elapsed_ms": result.elapsed_ms,
        "tool_calls": [
            {"name": tc.tool_name, "args": tc.args, "ok": tc.success}
            for tc in result.tool_calls
        ],
        "gate_events": [
            {"gate": ge.gate_name, "blocked": ge.blocked, "msg": ge.message}
            for ge in result.gate_events
        ],
    }


# 验证场景 1：修复编码错误
result = asyncio.run(execute_task(
    task="读取 data.csv，修复编码错误和缺失字段，输出清洗后的文件到 clean_data.csv",
    workspace="/tmp/evocore-test",
))
print(f"成功: {result['success']}, 轮次: {result['turns']}, 成本: ${result['cost_usd']:.4f}")

# 验证场景 2：迭代修正
result = asyncio.run(execute_task(
    task="解析 input.json（非标准 JSON，包含注释和尾逗号），输出标准 JSON 到 output.json",
    workspace="/tmp/evocore-test",
))

# 验证场景 3：可控性演示
config = MacsConfig(
    api_key="sk-xxx",
    llm_model="qwen3.5-flash",   # 可替换为任意 OpenAI 兼容模型
    workspace="/tmp/test",
    max_turns=10,                 # 外部控制超时
    cost_budget_usd=0.02,         # 外部控制预算
)
# tracker.summary() 返回结构化日志
```

---

## 五、已知限制清单（完整版）

以下是 MACS 当前版本的所有已知限制，按影响程度排序：

### 对 EvoCore 集成有直接影响的限制

| # | 限制 | 影响 | 状态 |
|---|------|------|------|
| 1 | **无 Docker 沙盒** | 代码执行安全依赖白名单，不满足 EvoCore 隔离需求 | 计划合作解决 |
| 2 | **非 SDK 形态** | 当前为 CLI 工具，嵌入式调用需要直接 import 内部类 | 计划 SDK 化 |
| 3 | **Python 3.12+** | 使用了 3.12 语法特性（type alias），3.11 不兼容 | 可协商降级 |
| 4 | **pydantic-ai 依赖** | 传递依赖约 15-20 个包，超出 EvoCore 的 ≤5 包目标 | 需讨论 |
| 5 | **无外部取消接口** | `runner.cancel()` 未实现 | 可快速补充 |

### 系统自身的已知限制

| # | 限制 | 影响 | 状态 |
|---|------|------|------|
| 6 | Planner 结构化输出稳定性 | 依赖模型的 JSON 生成能力 | 评测验证中 |
| 7 | 无 replan 能力 | Coder 步骤失败不回 Planner 重新规划 | 评测数据驱动 |
| 8 | 无会话间记忆 | 每次任务从零开始 | Phase 4 规划 |
| 9 | tree-sitter 对 3.12+ 新语法兼容性 | 部分文件可能解析失败 | 退化处理 |
| 10 | Agent "凭记忆重写"倾向 | 重构任务中可能引入细微错误 | 提示词缓解 |

---

## 六、关键设计取舍分享

无论最终是否引入 MACS，以下是我们在开发过程中积累的经验，供 EvoCore 参考：

### 6.1 工具设计：少即是多

Phase 1 我们从 4 个工具（bash + read_file + write_file + list_dir）起步，用评测数据驱动扩展。关键发现：

- **bash 是万能工具但 token 昂贵**。Agent 用 bash 做 grep 搜索时，输出可能有几百行，全部进入上下文。专用的 `find_references` 工具返回结构化结果，token 消耗降低 10 倍。
- **edit_file 是精准编辑的关键**。没有它，Agent 修改 1 行代码会 `write_file` 重写整个 500 行文件。L6 评测证明 edit_file 将 token 消耗降低 60-80%。
- **代码理解工具（get_symbols 等）需要提示词强引导**。Agent 天然倾向 `read_file` 整个文件，不会主动用 `get_symbols`。必须在系统提示词中明确推荐。

### 6.2 上下文压缩：tool_call/tool_return 配对是地雷

三层压缩策略本身不难，但有一个极其隐蔽的 bug：当压缩/截断切分消息列表时，如果切分点恰好在 `tool_call` 和 `tool_return` 之间，API 会收到孤立的 `tool_return` 并返回 400 错误。

我们的解决方案：`_safe_split_index()` 函数在切分前向前扫描，确保 tail 的第一条消息不是 `ToolReturnPart`。

### 6.3 确定性 > 提示词

Phase 1 我们用提示词要求 Agent "每次修改后跑测试"。实测跳过率 30-40%。Phase 2 改为确定性 Middleware（Agent 声称完成后系统自动跑 pytest），跳过率降为 0%。

**教训**：凡是可以用代码强制的行为，不要依赖提示词。提示词是"建议"，代码是"法律"。

### 6.4 Agent 的常见失败模式

从 L1-L11 的评测中，我们总结了 Agent 最常犯的错误：

1. **凭记忆重写代码**（而非从源文件复制）→ 枚举值、常量、API 签名出错
2. **不读文件就编辑** → 编辑失败（search 不匹配）
3. **不跑测试就声称完成** → 实际有 bug
4. **用 `cd` 命令** → 被拒绝后浪费轮次
5. **探测环境**（`which python3`、`apt-get`）→ 浪费 5-8 轮次

每个失败模式都有对应的防护机制（门控 / 提示词 / Middleware）。

---

## 七、时间线回应

| EvoCore 节点 | MACS 回应 |
|-------------|----------|
| 材料接收（期望 1 周内） | ✅ 本文档即为回复材料，当日提交 |
| 评估完成（收到后 3-5 天） | 等待 EvoCore 评估结果 |
| 对接启动（评估后 1 周） | MACS 可在 1 周内完成 SDK 化 + SandboxBackend 接口 |

---

## 八、总结

MACS 与 EvoCore 的需求存在**高度匹配**：

- EvoCore 需要"调度 Agent 执行任务并获取结构化结果"→ MACS 的 `AgentRunner` 直接提供
- EvoCore 需要 LLM 可替换 → MACS 通过配置切换，已验证多个模型
- EvoCore 需要成本控制 → MACS 内置 token 追踪 + 预算熔断
- EvoCore 需要迭代修正 → MACS 的自我纠错循环 + 确定性 Middleware

**主要 gap** 在 Docker 沙盒和 SDK 形态，这两项可通过合作在 2-3 周内解决，且对双方都有价值。

我们对合作持开放和积极态度。如果 EvoCore 团队在评估后有任何疑问或需要进一步的技术细节，随时联系。

---

*MACS 项目组*
*文档结束*
