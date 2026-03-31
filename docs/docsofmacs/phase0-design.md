# Phase 0 设计文档：基建与可观测性

**作者**：TL（开发团队负责人）
**日期**：2026-03-20
**状态**：已批准（C 老师 Review 通过，含 5 处修正）
**前置文档**：`docs/MACS.md` v2.2, `docs/research.md`

---

## 0. 设计总纲

Phase 0 的交付目标是一个**什么都不会干，但一切行为都能被看见**的空壳系统。5 个里程碑按严格顺序推进，每个 Sprint 2-4 天。

### 核心架构约束（来自 v2.2 决策）

1. **所有 State 对象必须是 Pydantic Model**——为 Phase 3 DBOS 持久化预留序列化能力，不含 lambda、file handle 等不可 pickle 成员
2. **流式渲染封装为独立模块**——Phase 0 用 `run_stream()`，Phase 3 切 `event_stream_handler` 时渲染接口不变
3. **纯 Python，不混用 TypeScript**——核心依赖：PydanticAI + Typer + Rich + uv

### 目标目录结构（Phase 0 完成后）

```
MACS/
├── pyproject.toml          # 项目元数据、依赖、CLI 入口、ruff 配置
├── uv.lock                 # uv 锁文件（提交到 Git）
├── .python-version         # Python 版本锁定
├── .env                    # 真实配置（不提交）
├── .env.example            # 配置模板
├── .gitignore
├── src/
│   └── macs/
│       ├── __init__.py     # 版本号
│       ├── __main__.py     # python -m macs 入口
│       ├── cli.py          # Typer CLI 定义
│       ├── config.py       # Pydantic Settings 配置
│       ├── llm.py          # LLM 客户端封装（模型创建、Provider 选择）
│       ├── streaming.py    # 流式渲染模块（独立，为 DBOS 迁移预留）
│       ├── logging.py      # 结构化日志 + Token 成本追踪
│       └── retry.py        # 异常重试与熔断
├── tests/
│   ├── conftest.py
│   ├── test_config.py
│   ├── test_llm_smoke.py   # 真实 API 冒烟测试（标记 @pytest.mark.smoke）
│   ├── test_streaming.py
│   ├── test_logging.py
│   └── test_retry.py
├── scripts/
│   └── smoke_test.py       # 独立冒烟脚本（已有）
├── logs/                   # 运行时日志目录（gitignore）
└── docs/
    ├── MACS.md
    ├── research.md
    ├── opensource.md
    ├── progress.md
    └── phase0-design.md    # 本文档
```

---

## 1. M0.1 项目骨架

### 验收标准

`uv run macs` 能启动，打印版本号，读取 `.env` 配置，优雅退出。

### 技术方案

#### 1.1 项目初始化

使用 `uv init --lib` 创建 src-layout 项目，手动调整为 application 模式：

```toml
# pyproject.toml 核心片段
[project]
name = "macs"
version = "0.1.0"
description = "Multi-Agent Coding System"
requires-python = ">=3.12"
dependencies = [
    "pydantic-ai",
    "pydantic-settings",
    "typer",
    "rich",
    "truststore",
]

[project.scripts]
macs = "macs.cli:app"

[tool.ruff]
line-length = 100
target-version = "py312"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "W", "UP"]

[tool.pytest.ini_options]
markers = ["smoke: real API smoke tests (deselect with '-m not smoke')"]
```

#### 1.2 配置管理

使用 `pydantic-settings` 实现类型安全的配置加载，自动读取 `.env`：

```python
# src/macs/config.py 接口设计
from pydantic_settings import BaseSettings
from pydantic import Field

class MacsConfig(BaseSettings):
    model_config = {"env_prefix": "MACS_", "env_file": ".env"}

    api_key: str = Field(description="LLM API Key")
    model: str = Field(default="qwen3-max")
    base_url: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1")
    provider: str = Field(default="alibaba", description="openai | anthropic | alibaba")
    workspace: str = Field(default="./workspace")
    max_turns: int = Field(default=30)
    allowed_commands: str = Field(default="python,cat,ls,echo,pip,pytest,git")
```

**设计要点**：`MacsConfig` 是 Pydantic Model，满足序列化约束。

#### 1.3 CLI 入口

```python
# src/macs/cli.py 接口设计
import typer
from rich.console import Console

app = typer.Typer(name="macs", help="Multi-Agent Coding System")
console = Console()

@app.callback(invoke_without_command=True)
def main(version: bool = typer.Option(False, "--version", "-v")):
    if version:
        from macs import __version__
        console.print(f"MACS v{__version__}")
        raise typer.Exit()

# Phase 0: chat 子命令（单轮对话）
# Phase 1 预留: run 子命令（持续运行模式）、chat 交互式 REPL 模式
```

#### 1.4 测试策略

- `test_config.py`：验证 `.env` 加载、默认值、类型校验
- 手动验证：`uv run macs --version` 输出版本号

---

## 2. M0.2 LLM 连通性

### 验收标准

E2E 冒烟测试：发送"回复 OK"，收到"OK"，打印 Token 用量。必须在真实网络下通过，禁止 Mock。对主力和备选各跑一次。

### 技术方案

#### 2.1 LLM 客户端封装

封装一个工厂函数，根据配置创建 PydanticAI Agent 使用的 Model 对象：

```python
# src/macs/llm.py 接口设计
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from macs.config import MacsConfig

def create_model(config: MacsConfig) -> OpenAIChatModel:
    """根据配置创建 PydanticAI 兼容的模型对象。
    
    当前所有供应商（Qwen/DeepSeek/Claude）均走 OpenAI 兼容接口。
    Anthropic 原生 Provider 在确认 Claude Sonnet 4 API Key 后可追加。
    """
    provider = OpenAIProvider(base_url=config.base_url, api_key=config.api_key)
    return OpenAIChatModel(config.model, provider=provider)
```

**设计决策**：
- 目前 `.env` 配置的是阿里云 DashScope（Qwen3-Max），走 OpenAI 兼容接口
- DeepSeek 官方 API 也走 OpenAI 兼容接口
- Claude Sonnet 4 需要 Anthropic 原生 Provider，待 API Key 到位后追加
- 后续可引入 PydanticAI 的 `FallbackModel` 实现自动降级

#### 2.2 冒烟测试

```python
# tests/test_llm_smoke.py 接口设计——参数化覆盖多模型
import os, pytest
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

MODELS = [
    ("qwen3-max", "MACS_API_KEY", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    ("deepseek-chat", "DEEPSEEK_API_KEY", "https://api.deepseek.com/v1"),
]

@pytest.mark.smoke
@pytest.mark.parametrize("model_name,key_env,base_url", MODELS)
async def test_llm_returns_ok(model_name, key_env, base_url):
    api_key = os.environ.get(key_env)
    if not api_key:
        pytest.skip(f"{key_env} not set")
    provider = OpenAIProvider(base_url=base_url, api_key=api_key)
    model = OpenAIChatModel(model_name, provider=provider)
    agent = Agent(model, instructions="用户说什么你就回复OK。")
    result = await agent.run("回复OK")
    assert "OK" in str(result.output).upper()
    assert result.usage().requests > 0
```

标记为 `@pytest.mark.smoke`，日常开发用 `pytest -m "not smoke"` 跳过。缺少 API Key 时 `pytest.skip()` 优雅跳过。

---

## 3. M0.3 流式输出

### 验收标准

发送一段长文本生成请求，终端必须逐字/逐句滚动打印，而非一次性蹦出。

### 技术方案

#### 3.1 流式渲染模块（核心：为 DBOS 迁移预留）

这是 Phase 0 最重要的架构设计之一。流式渲染必须封装为独立模块，定义清晰的接口：

```python
# src/macs/streaming.py 接口设计
from collections.abc import AsyncIterator
from rich.console import Console

class StreamRenderer:
    """流式渲染器——只负责"接收文本增量流并显示"。
    
    Agent 调用留在编排层（cli.py / llm.py），渲染器不关心流从哪来。
    Phase 3 切 event_stream_handler 时，只需换"谁提供流"，渲染器零改动。
    """
    def __init__(self, console: Console):
        self.console = console
    
    async def render_stream(self, chunks: AsyncIterator[str]) -> str:
        """消费文本增量流，逐块打印到终端，返回完整文本。"""
        collected = []
        async for delta in chunks:
            self.console.print(delta, end="")
            collected.append(delta)
        self.console.print()
        return "".join(collected)
```

**DBOS 迁移路径**：Phase 3 切换时，编排层从 `run_stream().stream_text(delta=True)` 改为 `event_stream_handler` 产出的文本增量流，渲染器本身完全不用动。

#### 3.2 CLI 集成

```python
# cli.py 中的 chat 子命令（编排层负责 Agent 调用，渲染器只管显示）
@app.command()
def chat(prompt: str = typer.Argument(..., help="发送给 Agent 的提示")):
    """与 LLM 进行单轮对话（流式输出）"""
    import asyncio
    
    async def _chat():
        config = MacsConfig()
        model = create_model(config)
        agent = Agent(model)
        renderer = StreamRenderer(console)
        async with agent.run_stream(prompt) as response:
            await renderer.render_stream(response.stream_text(delta=True))
    
    asyncio.run(_chat())

# Phase 1 预留（暂未实现）
# @app.command()
# def run(task: str): ...
```

#### 3.3 测试策略

手动验证：`uv run macs chat "请用200字介绍Python的历史"` — 终端逐句滚动输出。

---

## 4. M0.4 结构化日志

### 验收标准

检查日志文件，每条记录必须包含：时间戳、角色、动作类型、耗时、Token 消耗。Token 成本追踪与汇总输出。

### 技术方案

#### 4.1 日志数据模型

```python
# src/macs/logging.py 接口设计
import json, time
from pathlib import Path
from pydantic import BaseModel
from datetime import datetime

class LLMCallLog(BaseModel):
    """单次 LLM 调用日志（Pydantic Model，可序列化）"""
    timestamp: datetime
    role: str              # "user" | "agent" | "system"
    action: str            # "llm_call" | "tool_call" | "error" | ...
    model: str
    elapsed_ms: int
    input_tokens: int
    output_tokens: int
    estimated_cost_usd: float

class SessionCostTracker:
    """会话级成本追踪器"""
    
    def __init__(self, log_dir: Path):
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.calls: list[LLMCallLog] = []
    
    def record(self, log: LLMCallLog):
        self.calls.append(log)
        self._append_to_file(log)
    
    def summary(self) -> dict:
        total_input = sum(c.input_tokens for c in self.calls)
        total_output = sum(c.output_tokens for c in self.calls)
        total_cost = sum(c.estimated_cost_usd for c in self.calls)
        return {
            "total_calls": len(self.calls),
            "total_input_tokens": total_input,
            "total_output_tokens": total_output,
            "total_estimated_cost_usd": round(total_cost, 6),
        }
    
    def _append_to_file(self, log: LLMCallLog):
        log_file = self.log_dir / f"{datetime.now():%Y-%m-%d}.jsonl"
        with open(log_file, "a") as f:
            f.write(log.model_dump_json() + "\n")
```

#### 4.2 成本估算模型

不同模型的定价需要维护一个简单映射表：

```python
# 每 1M token 的 USD 价格（输入/输出）
PRICING = {
    "qwen3-max":       {"input": 0.40, "output": 1.20},
    "deepseek-chat":   {"input": 0.27, "output": 1.10},
    "claude-sonnet-4": {"input": 3.00, "output": 15.00},
}

def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    prices = PRICING.get(model, {"input": 1.0, "output": 3.0})
    return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000
```

#### 4.3 CLI 集成

每次 `macs chat` 结束后，自动打印本次会话成本汇总：

```
[成本汇总] 调用 3 次 | 输入 1,234 tokens | 输出 567 tokens | 估算 $0.0023
```

#### 4.4 日志双轨制（C 老师建议）

自建 JSONL 日志保留（LLM 调用级别、结构化、可分析），同时配置 Python 标准 `logging` 到同一日志目录，捕获 PydanticAI 框架内部日志（重试、连接池等底层事件）。两套日志共存，互不干扰：

```python
# src/macs/logging.py 中初始化标准 logging
import logging

def setup_framework_logging(log_dir: Path):
    """配置 Python 标准 logging，捕获 PydanticAI 框架日志。"""
    logging.basicConfig(
        filename=str(log_dir / "framework.log"),
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
```

#### 4.5 测试策略

- `test_logging.py`：验证 JSONL 文件写入格式、成本计算正确性
- 手动验证：运行 `macs chat`，检查 `logs/` 目录下的 JSONL 文件和 `framework.log`

---

## 5. M0.5 异常生存

### 验收标准

手动断网后恢复，系统记录重试日志并继续运行，而非抛出未捕获异常。

### 技术方案

#### 5.1 重试模块

```python
# src/macs/retry.py 接口设计
import asyncio
from pydantic_ai.exceptions import ModelAPIError

class RetryConfig(BaseModel):
    """重试配置（Pydantic Model，可序列化）"""
    max_retries: int = 3
    base_delay_s: float = 1.0
    max_delay_s: float = 30.0
    backoff_factor: float = 2.0

async def with_retry(coro_factory, config: RetryConfig, logger):
    """带指数退避的异步重试包装器。
    
    coro_factory: 无参可调用对象，每次调用返回新的协程
    """
    for attempt in range(config.max_retries + 1):
        try:
            return await coro_factory()
        except (ModelAPIError, ConnectionError, TimeoutError) as e:
            if attempt == config.max_retries:
                logger.record_error(f"max retries exceeded: {e}")
                raise
            delay = min(
                config.base_delay_s * (config.backoff_factor ** attempt),
                config.max_delay_s,
            )
            logger.record_retry(attempt + 1, delay, str(e))
            await asyncio.sleep(delay)
```

#### 5.2 与 LLM 客户端集成

在 `llm.py` 中包装 Agent 调用：

```python
async def safe_run(agent, prompt, retry_config, logger, **kwargs):
    return await with_retry(
        lambda: agent.run(prompt, **kwargs),
        retry_config,
        logger,
    )
```

#### 5.3 测试策略

- `test_retry.py`：用 mock 模拟网络异常，验证重试次数、指数退避、最终失败
- 手动验证：运行 `macs chat`，中途断开 WiFi 再恢复，观察终端输出重试日志

---

## 6. 依赖清单

| 包 | 用途 | Phase |
|----|------|-------|
| `pydantic-ai` | Agent 核心框架 | 0+ |
| `pydantic-settings` | 类型安全的 .env 配置加载 | 0+ |
| `typer` | CLI 框架 | 0+ |
| `rich` | 终端美化、流式渲染 | 0+ |
| `truststore` | macOS SSL 证书修复 | 0+ |
| `pytest` | 测试框架 | dev |
| `pytest-asyncio` | 异步测试支持 | dev |
| `ruff` | 代码格式化 + lint | dev |

---

## 7. 风险与缓解

| 风险 | 影响 | 缓解 |
|------|------|------|
| macOS SSL 证书不可用 | M0.2 冒烟测试失败 | 已验证：`truststore` 库注入系统证书链可解决 |
| 阿里云 DashScope API 不稳定 | 开发被阻塞 | 冒烟测试已通过；保留 DeepSeek 备选 |
| PydanticAI API 变更 | 代码需适配 | 锁定 v1.70.0；uv.lock 保证可复现 |
| `run_stream()` 行为差异 | 流式输出在不同模型上表现不一致 | 渲染模块封装 delta 消费逻辑，屏蔽差异 |

---

## 8. Sprint 计划

| Sprint | 里程碑 | 预期工时 | 交付物 |
|--------|--------|---------|--------|
| Sprint 0 | M0.1 项目骨架 | 1 天 | pyproject.toml + CLI + Config + 版本输出 |
| Sprint 1 | M0.2 LLM 连通性 | 1 天 | llm.py + 冒烟测试通过 |
| Sprint 2 | M0.3 流式输出 | 1-2 天 | streaming.py + chat 命令 + 打字机效果 |
| Sprint 3 | M0.4 结构化日志 | 1-2 天 | logging.py + JSONL 落盘 + 成本汇总 |
| Sprint 4 | M0.5 异常生存 | 1 天 | retry.py + 断网恢复验证 |

**总计**：5-7 天完成 Phase 0 全部 5 个里程碑。

---

*设计文档结束。已通过 C 老师 Review，含 5 处修正：删除 python-dotenv 显式依赖、StreamRenderer 职责分离、冒烟测试参数化、日志双轨制、CLI 预留 run 命令。*
