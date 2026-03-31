# MACS SDK — Coding Agent 核心执行引擎

> **版本**：0.1.0 | **Python**：≥ 3.12 | **协议**：内部交付

---

## 一、概述

MACS SDK 是从 MACS（Multi-Agent Coding System）项目中提取的**核心编程 Agent 执行引擎**，去除了 CLI/UI 层（typer、rich、prompt-toolkit），以纯 Python 库的形式提供。

**核心能力**：给定一段自然语言任务描述和一个工作目录，Agent 自主完成代码理解、编写、测试、修复的完整闭环，返回结构化结果。

---

## 二、目录结构

```
macs_sdk/
├── pyproject.toml              # 包配置与依赖
├── README.md                   # 本文档
└── src/
    └── macs_sdk/
        ├── __init__.py
        ├── config.py           # 配置管理（MacsConfig）
        ├── llm.py              # LLM 客户端封装
        ├── cost.py             # 成本追踪 + 结构化日志
        ├── prompts.py          # 系统提示词
        ├── compaction.py       # 三层上下文压缩
        ├── agent.py            # 核心：Agent Loop 编排器
        ├── planner.py          # Planner + Coder 双角色编排
        └── tools/
            ├── __init__.py
            ├── base.py         # ToolResult + 路径安全校验
            ├── bash.py         # Shell 命令执行
            ├── read_file.py    # 文件读取（带行号）
            ├── write_file.py   # 文件写入（带备份）
            ├── edit_file.py    # SEARCH/REPLACE 精准编辑
            ├── list_dir.py     # 目录列表
            └── code_intel.py   # tree-sitter 代码理解
```

---

## 三、安装

```bash
# 方式 1：直接安装（推荐）
cd macs_sdk
pip install -e .

# 方式 2：复制 src/macs_sdk 到你的项目中
# 确保安装依赖：
pip install pydantic-ai pydantic-settings truststore tree-sitter tree-sitter-python
```

### 依赖清单

| 包 | 用途 | 必需 |
|----|------|------|
| pydantic-ai | Agent 框架（工具注册、执行循环、结构化输出） | 是 |
| pydantic-settings | 类型安全配置（.env 自动加载） | 是 |
| truststore | SSL 证书（HTTPS 调用 LLM API） | 是 |
| tree-sitter | AST 解析 | 可选* |
| tree-sitter-python | Python 语法支持 | 可选* |

\* 如果不需要 `get_symbols` / `find_references` / `get_dependencies` 工具，可移除 tree-sitter 依赖。代码会自动降级（`CodeIndex.available = False`）。

---

## 四、快速开始

### 4.1 最简示例：单体 Agent 执行任务

```python
import asyncio
from pathlib import Path
from macs_sdk.config import MacsConfig
from macs_sdk.cost import SessionCostTracker
from macs_sdk.agent import AgentRunner

async def main():
    config = MacsConfig(
        api_key="sk-your-api-key",
        llm_model="qwen3.5-flash",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        workspace="./my_project",
        max_turns=30,
        cost_budget_usd=0.10,
    )
    tracker = SessionCostTracker(log_dir=Path("logs"))
    runner = AgentRunner(config, tracker)

    result = await runner.run("修复 app.py 中的 TypeError bug")

    print(f"成功: {not result.abandoned}")
    print(f"输出: {result.output}")
    print(f"轮次: {result.total_requests}")
    print(f"Token: {result.input_tokens} in + {result.output_tokens} out")
    print(f"成本: ${result.estimated_cost_usd:.4f}")
    print(f"耗时: {result.elapsed_ms}ms")
    print(f"工具调用: {len(result.tool_calls)} 次")

asyncio.run(main())
```

### 4.2 Planner + Coder 模式

```python
import asyncio
from pathlib import Path
from macs_sdk.config import MacsConfig
from macs_sdk.cost import SessionCostTracker
from macs_sdk.planner import run_planned_task

async def main():
    config = MacsConfig(
        api_key="sk-your-api-key",
        llm_model="qwen3.5-flash",
        workspace="./my_project",
        max_turns=15,
    )
    tracker = SessionCostTracker(log_dir=Path("logs"))

    result = await run_planned_task(
        config, "将 app.py 拆分为 models.py + routes.py + utils.py", tracker,
    )

    print(f"计划步骤: {len(result.plan.steps)}")
    for sr in result.step_results:
        status = "✓" if sr.success else "✗"
        print(f"  {status} Step {sr.step_idx + 1}: {sr.description[:50]}")
    print(f"总成本: ${result.total_cost_usd:.4f}")

asyncio.run(main())
```

### 4.3 交互式对话模式

```python
import asyncio
from pathlib import Path
from macs_sdk.config import MacsConfig
from macs_sdk.cost import SessionCostTracker
from macs_sdk.agent import AgentRunner

async def main():
    config = MacsConfig(
        api_key="sk-your-api-key",
        llm_model="qwen3.5-flash",
        workspace="./my_project",
    )
    tracker = SessionCostTracker(log_dir=Path("logs"))
    runner = AgentRunner(config, tracker)

    history = []
    while True:
        prompt = input("You> ").strip()
        if not prompt or prompt == "/exit":
            break
        output, history, usage = await runner.chat_turn(prompt, history)
        print(f"Agent> {output}")
        print(f"  ({usage.input_tokens} in + {usage.output_tokens} out)")

asyncio.run(main())
```

### 4.4 监听工具调用事件

```python
def on_tool(name: str, args: dict, success: bool):
    status = "OK" if success else "FAIL"
    hint = args.get("path", args.get("command", ""))
    print(f"  [tool] {name} {hint} {status}")

runner = AgentRunner(config, tracker, on_tool_call=on_tool)
```

---

## 五、核心 API 参考

### 5.1 MacsConfig

配置对象，所有字段可通过 `MACS_` 前缀的环境变量或 `.env` 文件加载。

| 字段 | 类型 | 默认值 | 说明 |
|------|------|--------|------|
| `api_key` | str | (必填) | LLM API Key |
| `llm_model` | str | `"qwen3-max"` | 模型名称 |
| `base_url` | str | 阿里云 DashScope | API 端点 |
| `provider` | str | `"alibaba"` | 供应商标识 |
| `workspace` | str | `"./workspace"` | 工作目录路径 |
| `max_turns` | int | `30` | 最大 LLM 调用轮次 |
| `allowed_commands` | str | 见下方 | 逗号分隔的命令白名单 |
| `context_window` | int | `32000` | 模型上下文窗口（tokens） |
| `compaction_threshold` | float | `0.75` | 触发压缩的上下文占比 |
| `pre_edit_read_check` | bool | `True` | 编辑前要求先读取文件 |
| `post_edit_lint_check` | bool | `True` | 编辑后自动 lint |
| `cost_budget_usd` | float | `0.10` | 单任务成本上限 |

**默认白名单**：`python,cat,ls,echo,pip,pytest,git,grep,head,tail,wc,find,sort,diff,rm,mkdir,cp,mv,touch,chmod,sed,awk,tee,xargs`

### 5.2 AgentRunner

核心执行引擎。

```python
class AgentRunner:
    def __init__(
        self,
        config: MacsConfig,
        tracker: SessionCostTracker,
        *,
        on_tool_call: Callable[[str, dict, bool], None] | None = None,
    ) -> None: ...

    async def run(
        self,
        task: str,
        *,
        message_history: list | None = None,
        post_verify: bool = True,
    ) -> AgentRunResult: ...

    async def chat_turn(
        self, prompt: str, message_history: list,
    ) -> tuple[str, list, RunUsage]: ...

    def get_message_history(self) -> list: ...
    def get_scratchpad(self, messages: list) -> str: ...
```

### 5.3 AgentRunResult

运行结果（Pydantic Model，可 `.model_dump_json()` 序列化）。

| 字段 | 类型 | 说明 |
|------|------|------|
| `output` | str | Agent 最终输出文本 |
| `total_requests` | int | LLM 调用轮次 |
| `input_tokens` | int | 输入 token 总量 |
| `output_tokens` | int | 输出 token 总量 |
| `estimated_cost_usd` | float | 估算成本（USD） |
| `elapsed_ms` | int | 总耗时（毫秒） |
| `tool_calls` | list[ToolCallRecord] | 工具调用 Trace |
| `abandoned` | bool | 是否因超限放弃 |
| `skipped_tests_count` | int | 跳过测试次数 |
| `compaction` | CompactionSummary | 压缩事件统计 |
| `gate_events` | list[GateEvent] | 门控事件记录 |
| `code_intel_calls` | int | 代码理解工具调用次数 |

### 5.4 Planner API

```python
class PlannerRunner:
    def __init__(self, config: MacsConfig, tracker: SessionCostTracker) -> None: ...
    async def plan(self, task: str) -> tuple[TaskPlan, int, int]: ...

async def run_planned_task(
    config: MacsConfig,
    task: str,
    tracker: SessionCostTracker,
    *,
    auto_approve: bool = True,
    on_step_complete: Callable[[StepResult], None] | None = None,
) -> PlannedRunResult: ...
```

### 5.5 TaskPlan / PlanStep

```python
class TaskPlan(BaseModel):
    clarification_needed: list[str] | None  # 需用户澄清的问题
    analysis: str                           # 任务分析
    steps: list[PlanStep]                   # 执行步骤
    estimated_complexity: "low"|"medium"|"high"

class PlanStep(BaseModel):
    description: str              # 步骤描述
    target_files: list[str]       # 需创建/修改的文件
    read_files: list[str]         # Coder 需预读的文件
    action_type: str              # create/modify/delete/test
    verify_command: str | None    # 验证命令
    symbols_to_extract: list[str] # 需提取的符号名
    import_hints: list[str]       # import 提示
```

---

## 六、架构说明

### 6.1 模块依赖图

```
config.py ←── llm.py ←── agent.py ←── planner.py
                ↑              ↑
              cost.py     compaction.py ←── prompts.py
                              ↑
                         tools/*.py ←── tools/base.py
```

### 6.2 执行流程

**单体模式**（`AgentRunner.run()`）：

```
用户任务 → Agent Loop → [工具调用 ↔ LLM] × N轮 → 后置 pytest 验证 → AgentRunResult
                ↑
          history_processor（压缩）
```

**Planner+Coder 模式**（`run_planned_task()`）：

```
用户任务 → Planner Agent（只读工具）→ TaskPlan
                                        ↓
              ┌─────────────────────────────────────┐
              │  for step in plan.steps:            │
              │    compile_step_context(step)        │
              │    → Coder Agent.run(step_prompt)   │
              │    → StepResult                     │
              └─────────────────────────────────────┘
                                        ↓
                                  PlannedRunResult
```

### 6.3 安全机制

| 机制 | 模块 | 说明 |
|------|------|------|
| 路径校验 | `tools/base.py` | 所有文件操作限制在 workspace 内 |
| 命令白名单 | `tools/bash.py` | 只允许白名单内的命令 |
| 危险命令拦截 | `agent.py` | `rm -rf /` 等模式匹配拦截 |
| 编辑前读取检查 | `agent.py` | edit_file 前必须先 read_file |
| 编辑后 lint | `agent.py` | 写入 .py 文件后自动 ruff check |
| 成本预算熔断 | `agent.py` | 累计成本超限自动终止 |
| 后置测试验证 | `agent.py` | Agent 完成后自动运行 pytest |
| 上下文压缩 | `compaction.py` | 三层渐进式防止上下文溢出 |

### 6.4 上下文压缩三层策略

| 层 | 触发条件 | 操作 | 成本 |
|----|---------|------|------|
| **Layer 1: Prune** | 上下文 > 75% 窗口 | 截断旧工具输出为前 5 行 | 零 |
| **Layer 2: Compact** | prune 后仍 > 90% | LLM 摘要早期历史 | 1 次 LLM 调用 |
| **Layer 3: Truncate** | compact 后仍 > 95% | 保留首条+尾部+Scratchpad，丢弃中间 | 零 |

Scratchpad（`[WORKING MEMORY]` 标记的消息）在所有层中受保护，不会被压缩。

---

## 七、工具系统详解

### 7.1 bash

执行 shell 命令。安全机制：白名单 + 超时强杀 + 危险命令拦截。

```python
result = await bash_tool("python -m pytest -v", allowed_commands=[...], workspace="/path", timeout=30)
# result.success: bool, result.output: str, result.error: str | None
```

### 7.2 read_file

读取文件，返回带行号的文本。支持 offset/limit 分页。

### 7.3 write_file

写入文件（全文重写）。自动备份原文件为 `.bak`。metadata 记录 write_mode、changed_ratio。

### 7.4 edit_file（精准编辑）

SEARCH/REPLACE 三级匹配：

1. **精确匹配**：逐字符匹配 search 块
2. **缩进容差**：忽略前导空白差异（LLM 常丢失缩进）
3. **失败反馈**：返回最相似片段帮助 Agent 修正

空 search = 追加到文件末尾。多处匹配 = 拒绝执行。

### 7.5 list_dir

列出目录内容，含类型和人类可读大小。

### 7.6 get_symbols / find_references / get_dependencies

基于 tree-sitter 的代码理解工具。解析 Python AST，提取函数/类/方法签名、符号引用、import 依赖。

---

## 八、已验证的模型

| 模型 | 供应商 | base_url |
|------|--------|----------|
| qwen3.5-flash | 阿里云 | `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| qwen3-max | 阿里云 | 同上 |
| qwen3.5-plus | 阿里云 | 同上 |
| qwen3-coder-next | 阿里云 | 同上 |
| deepseek-chat | DeepSeek | `https://api.deepseek.com/v1` |

任何 OpenAI 兼容接口的模型均可使用，只需配置 `base_url` 和 `api_key`。

---

## 九、.env 配置示例

```env
MACS_API_KEY=sk-your-api-key
MACS_LLM_MODEL=qwen3.5-flash
MACS_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
MACS_WORKSPACE=./workspace
MACS_MAX_TURNS=30
MACS_COST_BUDGET_USD=0.10
MACS_CONTEXT_WINDOW=32000
```

---

## 十、已知限制

1. **无 Docker 沙盒**：代码执行通过 subprocess + 白名单，无物理隔离。
2. **Python 3.12+**：使用了 3.12 语法特性。
3. **无会话间记忆**：每次 `run()` 从零开始（除非传入 `message_history`）。
4. **Planner 无 replan**：Coder 步骤失败不回 Planner 重新规划。
5. **tree-sitter 仅支持 Python**：其他语言文件无符号解析。

---

## 十一、从 MACS 主项目的变更说明

本 SDK 从 MACS 主项目提取时做了以下解耦修改：

| 变更 | 说明 |
|------|------|
| 移除 `rich.Console` 硬依赖 | 工具调用日志改为 `logging` + 可选回调 `on_tool_call` |
| 移除 `typer` / `prompt-toolkit` | 纯库形态，无 CLI |
| 移除 `truststore` 自动注入 | `__init__.py` 不再自动调用 `truststore.inject_into_ssl()`，调用方自行决定 |
| 移除上下文日志（admin h） | CLI 专属的实时日志文件功能，SDK 不需要 |
| 移除思考流式输出 | CLI 专属的 `show_thinking` 功能，SDK 通过回调暴露 |
| import 路径 | `from macs.xxx` → `from macs_sdk.xxx` |
| `run_planned_task` 默认 `auto_approve=True` | SDK 模式跳过交互式确认 |

---

*MACS 项目组 — 交付给 Pano 团队*
