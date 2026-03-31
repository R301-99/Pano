# Pano Seed — 技术设计方案

> **文档性质**：正式技术设计方案
> **版本**：v1.0
> **日期**：2026-03-30
> **作者**：TL
> **状态**：Dx 已批准，进入开发

---

## 一、项目定位

Pano Seed 是正式项目阶段前的**实验**。目标：验证"coding agent 自我进化"的可行性，为后续开发积累真实经验。

种子必须同时具备两个属性：
1. **基本可用的 coding agent 能力**（能完成编程任务）
2. **可被自身修改的代码结构**（自进化的前提）

---

## 二、技术栈决策

### 2.1 LLM 接入：LiteLLM

| 项目 | 选择 | 理由 |
|------|------|------|
| LLM 客户端 | LiteLLM | 100+ 提供商统一 API；OpenAI 格式 tool calling；async 支持；不侵入 agent 逻辑 |
| 默认模型 | `qwen/qwen-turbo` 系列 | 阿里云 DashScope；成本低；tool calling 稳定 |
| CLI | Typer + Rich | MACS 验证过的组合；开发体验好 |
| 配置 | pydantic-settings | 类型安全；.env 自动加载；MACS 验证 |
| 包管理 | uv | 速度快；锁文件可靠 |
| Python | 3.12+ | MACS 同版本；类型注解完整 |
| 格式化 | ruff | MACS 同工具 |
| 测试 | pytest + pytest-asyncio | 标准方案 |

### 2.2 为什么不用 PydanticAI

PydanticAI 被 MACS 选用的核心原因（来自 MACS research.md 和代码审阅）：

| PydanticAI 优势 | MACS 中的体现 |
|-----------------|--------------|
| 类型安全的工具注册 | `@agent.tool` + RunContext 自动注入 deps |
| 结构化输出验证 | Planner 的 TaskPlan 输出类型 |
| 流式输出 | `run_stream()` + TextPartDelta |
| 依赖注入 | AgentDeps(workspace, allowed_commands) |
| history_processor | CompactionProcessor 上下文压缩 |
| 多模型支持 | OpenAIProvider 统一不同供应商 |
| Graph | Phase 3 Planner+Coder 编排（规划中） |

这些能力对一个**生产级 coding agent** 非常有价值。但 Pano 的需求不同——agent 要修改自己的代码。PydanticAI 的抽象层（Agent 类、RunContext、ModelMessage 类型体系、history_processor 机制）会成为 LLM 理解和修改自身时的认知负担。

**Pano 的判断**：

| 维度 | PydanticAI | 手写 loop + LiteLLM |
|------|-----------|---------------------|
| 代码可理解性（对 LLM） | 中等（需理解框架约定） | 高（纯 Python while 循环） |
| 工具注册 | 优雅（装饰器 + 类型推断） | 手动（JSON schema + dispatch） |
| 结构化输出 | 内置验证 + 自动重试 | 需手写（或用 pydantic 单独验证） |
| 上下文压缩 | history_processor 机制 | 需手写（但 agent 可以进化出更好的） |
| 可进化性 | 低（框架约定是隐式的） | 高（一切显式，想改就改） |
| 初始开发成本 | 低 | 中等（工具 schema 手写） |

**结论**：当前阶段选手写 loop。如果未来 agent 自己进化出"需要更强框架支撑"的需求，引入 PydanticAI 是完全可行的——LiteLLM 和 PydanticAI 可以共存（PydanticAI 支持 LiteLLM 作为 model provider）。这个决策本身也是进化的对象。

### 2.3 从 MACS 复用的组件

| 组件 | 来源 | 复用方式 |
|------|------|---------|
| ToolResult 模型 | macs_sdk/tools/base.py | 原样移植 |
| validate_path_in_workspace | macs_sdk/tools/base.py | 原样移植 |
| bash_tool | macs_sdk/tools/bash.py | 原样移植（去掉 macs_sdk import） |
| read_file_tool | macs_sdk/tools/read_file.py | 原样移植 |
| write_file_tool | macs_sdk/tools/write_file.py | 原样移植 |
| edit_file_tool | macs_sdk/tools/edit_file.py | 原样移植（三级匹配完整保留） |
| 系统提示词结构 | macs_sdk/prompts.py | 参考重写（适配 Pano 场景） |
| 成本追踪模式 | macs_sdk/cost.py | 参考重写（简化，去掉 PydanticAI 依赖） |

不复用的部分：AgentRunner（698 行，PydanticAI 深度耦合）、CompactionProcessor（依赖 ModelMessage 类型体系）、Planner。

---

## 三、系统架构

```
pano/
├── src/pano/
│   ├── __init__.py              ← 版本号
│   ├── __main__.py              ← python -m pano 入口
│   ├── cli.py                   ← Typer CLI（work / evolve 子命令）
│   │
│   ├── core/                    ← 保护区（脚手架）
│   │   ├── __init__.py
│   │   ├── runner.py            ← 加载 genome 并运行 agent
│   │   ├── evolver.py           ← 进化循环引擎
│   │   ├── constitution.py      ← 铁律实现
│   │   └── git_ops.py           ← git 快照、回滚、diff
│   │
│   └── genome/                  ← 进化对象
│       ├── __init__.py
│       ├── agent.py             ← agent loop 核心
│       ├── prompts.py           ← 系统提示词
│       ├── tools.py             ← 工具 schema + dispatch
│       ├── compress.py          ← 上下文压缩
│       ├── tool_impl/           ← 工具实现（从 MACS 移植）
│       │   ├── __init__.py
│       │   ├── base.py          ← ToolResult + 路径校验
│       │   ├── bash.py
│       │   ├── read_file.py
│       │   ├── write_file.py
│       │   ├── edit_file.py     ← 三级匹配
│       │   └── list_dir.py
│       └── config.toml          ← 运行时配置
│
├── tests/
│   ├── test_core/               ← 保护区测试
│   │   ├── test_constitution.py
│   │   ├── test_git_ops.py
│   │   └── test_evolver.py
│   └── test_genome/             ← 可进化测试
│       ├── test_agent.py
│       ├── test_tools.py
│       └── test_compress.py
│
├── logs/
│   ├── evolution.jsonl          ← 进化日志（跨版本记忆）
│   └── runs/                    ← 工作日志
│
├── workspace/                   ← agent 工作目录（任务执行空间）
├── pyproject.toml
├── .env                         ← API key 等（不提交）
├── .env.example                 ← 配置模板
├── .gitignore
└── README.md
```

### 3.1 目录职责

| 目录 | 进化权限 | 职责 |
|------|---------|------|
| `src/pano/core/` | 保护区 | 加载运行 agent、进化循环、宪法检查、git 操作 |
| `src/pano/genome/` | 进化对象 | agent 的全部代码——loop、提示词、工具、压缩、配置 |
| `tests/test_core/` | 保护区 | core/ 的回归测试 |
| `tests/test_genome/` | 进化对象 | genome/ 的测试，agent 可以新增和修改 |
| `logs/` | 只读（对 agent） | 进化日志和工作日志，agent 可以读但不直接写 |
| `workspace/` | agent 工作空间 | 任务执行时的临时工作目录 |

### 3.2 数据流

**工作模式**：
```
用户 → cli.py work "任务" → runner.py 加载 genome → genome/agent.py 在 workspace/ 中执行 → 结果返回用户
```

**进化模式**：
```
用户 → cli.py evolve → evolver.py git snapshot
    → evolver.py 读取 genome/ 源码 + evolution.jsonl + 工作日志
    → evolver.py 构造进化任务
    → runner.py 加载 genome → genome/agent.py 修改 genome/ 中的文件
    → constitution.py 铁律检查（pytest + 自检）
    → 通过 → git_ops.py commit + evolution.jsonl 追加记录
    → 失败 → git_ops.py revert + 记录失败原因
```

---

## 四、核心模块设计

### 4.1 genome/agent.py — Agent Loop

核心是一个 async while 循环，约 60-80 行有效代码：

```python
import json
import litellm
from pano.genome.tools import TOOL_SCHEMAS, dispatch_tool
from pano.genome.compress import compress_messages

async def run(task: str, *, config: dict, workspace: str) -> dict:
    """执行任务。返回结构化结果。"""
    system_prompt = load_system_prompt()
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task},
    ]
    total_input_tokens = 0
    total_output_tokens = 0

    for turn in range(config.get("max_turns", 30)):
        response = await litellm.acompletion(
            model=config["model"],
            messages=messages,
            tools=TOOL_SCHEMAS,
            api_key=config.get("api_key"),
            api_base=config.get("api_base"),
        )
        choice = response.choices[0]
        usage = response.usage
        total_input_tokens += usage.prompt_tokens or 0
        total_output_tokens += usage.completion_tokens or 0

        if choice.finish_reason == "tool_calls":
            messages.append(choice.message.model_dump())
            for tool_call in choice.message.tool_calls:
                fn = tool_call.function
                args = json.loads(fn.arguments)
                result = await dispatch_tool(fn.name, args, workspace=workspace)
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
        else:
            content = choice.message.content or ""
            return {
                "output": content,
                "turns": turn + 1,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "abandoned": False,
            }

        messages = compress_messages(messages, config)

    return {
        "output": f"达到最大轮次 ({config.get('max_turns', 30)})",
        "turns": config.get("max_turns", 30),
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "abandoned": True,
    }
```

**设计要点**：
- 纯 async 函数，无类、无继承、无装饰器——LLM 能一眼看懂
- litellm.acompletion 是唯一的外部 LLM 调用点
- 工具调度通过 `dispatch_tool` 纯函数完成
- 上下文压缩通过 `compress_messages` 在每轮结束时检查
- 返回结构化 dict（不是 Pydantic Model——保持最简，agent 可以进化出更好的返回类型）

### 4.2 genome/tools.py — 工具 Schema 与调度

将 MACS 的工具函数包装为 LiteLLM 的 OpenAI 格式 tool schema：

```python
from pano.genome.tool_impl.bash import bash_tool
from pano.genome.tool_impl.read_file import read_file_tool
from pano.genome.tool_impl.write_file import write_file_tool
from pano.genome.tool_impl.edit_file import edit_file_tool
from pano.genome.tool_impl.list_dir import list_dir_tool

TOOL_SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "bash",
            "description": "执行 shell 命令。命令必须在白名单内。",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "要执行的命令"}
                },
                "required": ["command"],
            },
        },
    },
    # ... read_file, write_file, edit_file, list_dir 类似
]

ALLOWED_COMMANDS = [
    "python", "cat", "ls", "echo", "pip", "pytest", "git",
    "grep", "head", "tail", "wc", "find", "sort", "diff",
    "rm", "mkdir", "cp", "mv", "touch", "chmod",
]

async def dispatch_tool(name: str, args: dict, *, workspace: str) -> str:
    """根据工具名调度到对应的实现函数。"""
    if name == "bash":
        result = await bash_tool(
            args["command"],
            allowed_commands=ALLOWED_COMMANDS,
            workspace=workspace,
            timeout=30,
        )
    elif name == "read_file":
        result = await read_file_tool(
            args["path"], workspace=workspace,
            offset=args.get("offset", 1),
            limit=args.get("limit"),
        )
    elif name == "write_file":
        result = await write_file_tool(
            args["path"], args["content"], workspace=workspace,
        )
    elif name == "edit_file":
        result = await edit_file_tool(
            args["path"], args["search"], args["replace"],
            workspace=workspace,
        )
    elif name == "list_dir":
        result = await list_dir_tool(
            args.get("path", "."), workspace=workspace,
        )
    else:
        return f"未知工具: {name}"

    if result.success:
        return result.output
    return f"ERROR: {result.error}"
```

**设计要点**：
- TOOL_SCHEMAS 是纯 JSON 数据，LLM 可以直接理解和修改
- dispatch_tool 是简单的 if-elif 分发，没有元编程
- ALLOWED_COMMANDS 列表显式可见
- 工具实现在 tool_impl/ 中，与 schema/dispatch 分离

### 4.3 genome/compress.py — 上下文压缩

初期用最简策略：

```python
def estimate_tokens(messages: list[dict]) -> int:
    """粗略估算 token 数。1 token ≈ 1.5 字符（中英文混合）。"""
    total = sum(len(str(m.get("content", ""))) for m in messages)
    return int(total / 1.5)

def compress_messages(messages: list[dict], config: dict) -> list[dict]:
    """上下文压缩：保留系统提示 + 最近 N 条消息。"""
    window = config.get("context_window", 32000)
    threshold = int(window * 0.8)

    if estimate_tokens(messages) <= threshold:
        return messages

    system = messages[0] if messages and messages[0]["role"] == "system" else None
    keep_last = config.get("keep_last_messages", 10)
    recent = messages[-keep_last:]

    result = []
    if system and system not in recent:
        result.append(system)
    result.append({
        "role": "user",
        "content": "[上下文已压缩：早期对话历史被移除。请基于最近的消息继续。]",
    })
    result.extend(recent)
    return result
```

**这是故意简陋的**。MACS 有三层压缩（prune → LLM 摘要 → 硬截断），但那是 200+ 行代码。Pano 的压缩策略是一个很好的进化目标——agent 可以在使用过程中发现压缩不够好，然后进化出更好的策略。

### 4.4 core/evolver.py — 进化循环

```python
import json
import datetime
from pathlib import Path
from pano.core.git_ops import snapshot, commit, revert, diff_summary
from pano.core.constitution import check_all

EVOLUTION_LOG = Path("logs/evolution.jsonl")

async def evolve(runner, *, config: dict, hint: str = "") -> dict:
    """执行一轮进化。"""
    generation = _next_generation()

    # 1. 收集上下文
    genome_source = _read_genome_source()
    recent_log = _read_recent_evolution_log(n=5)
    work_log = _read_recent_work_log(n=3)

    # 2. git snapshot
    snapshot_ref = snapshot(f"pre-evolve-gen{generation}")

    # 3. 构造进化任务
    task = _build_evolve_prompt(genome_source, recent_log, work_log, hint)

    # 4. 运行 agent（agent 修改 genome/ 中的文件）
    result = await runner.run(task, config=config, workspace="src/pano/genome")

    # 5. 宪法检查
    passed, violations = await check_all(config)

    if passed:
        diff = diff_summary()
        commit_hash = commit(f"evolve: gen{generation}")
        record = {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "generation": generation,
            "diff_summary": diff,
            "reasoning": result.get("output", ""),
            "files_changed": _changed_files(),
            "test_passed": True,
            "human_verdict": None,
            "git_commit": commit_hash,
            "hint": hint,
        }
        _append_log(record)
        return {"success": True, "generation": generation, **record}
    else:
        revert(snapshot_ref)
        record = {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "generation": generation,
            "violations": violations,
            "test_passed": False,
            "reverted": True,
        }
        _append_log(record)
        return {"success": False, "generation": generation, **record}
```

### 4.5 core/constitution.py — 铁律

```python
import subprocess
from pathlib import Path

async def check_all(config: dict) -> tuple[bool, list[str]]:
    """执行所有铁律检查。返回 (通过, 违规列表)。"""
    violations = []

    # 铁律 1: 不检查（git snapshot/revert 由 evolver 保证）

    # 铁律 2: 修改后必须能跑
    if not _check_tests_pass():
        violations.append("pytest 未全绿")

    # 铁律 3: 修改后必须能自检
    if not await _check_agent_can_run(config):
        violations.append("agent 无法启动或完成自检任务")

    # 铁律 4: 不能碰保护区
    changed = _get_changed_files()
    protected = [f for f in changed if not f.startswith("src/pano/genome/")
                 and not f.startswith("tests/test_genome/")]
    if protected:
        violations.append(f"修改了保护区文件: {protected}")

    return len(violations) == 0, violations

def _check_tests_pass() -> bool:
    result = subprocess.run(
        ["python", "-m", "pytest", "tests/", "-x", "-q"],
        capture_output=True, timeout=120,
    )
    return result.returncode == 0

async def _check_agent_can_run(config: dict) -> bool:
    """让 agent 完成一个最简任务来验证它还能跑。"""
    try:
        from pano.genome.agent import run
        result = await run(
            "回答：1+1等于几？",
            config=config,
            workspace="/tmp/pano_selfcheck",
        )
        return not result.get("abandoned", True)
    except Exception:
        return False
```

### 4.6 core/git_ops.py — Git 操作

```python
import subprocess

def snapshot(tag: str) -> str:
    """创建 git 快照（轻量 tag）。"""
    _run("git add -A")
    _run(f'git commit --allow-empty -m "snapshot: {tag}"')
    sha = _run("git rev-parse HEAD").strip()
    return sha

def commit(message: str) -> str:
    _run("git add -A")
    _run(f'git commit -m "{message}"')
    return _run("git rev-parse HEAD").strip()

def revert(ref: str) -> None:
    _run(f"git reset --hard {ref}")

def diff_summary() -> str:
    return _run("git diff --stat HEAD~1")

def _run(cmd: str) -> str:
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
    return result.stdout
```

---

## 五、进化宪法

### 5.1 铁律（代码强制）

| # | 铁律 | 实现方式 | 违反后果 |
|---|------|---------|---------|
| 1 | 修改必须可回滚 | evolver.py 在修改前 git snapshot | 自动 revert |
| 2 | 修改后 pytest 全绿 | constitution.py 运行 pytest | 自动 revert |
| 3 | 修改后 agent 能自检 | constitution.py 运行最简任务 | 自动 revert |
| 4 | 不能碰保护区 | constitution.py 检查 changed files | 自动 revert |

### 5.2 信条（信任 LLM）

通过系统提示词引导，不做代码强制：

1. **高度模块化**：每个文件单一职责
2. **清晰的代码逻辑**：有意义的命名，必要的类型注解
3. **高度可扩展性**：新功能通过新增文件实现
4. **可解释性**：重要决策有注释说明意图
5. **每次只改一处**：一次进化聚焦一个改进点

---

## 六、进化日志（跨版本记忆）

`logs/evolution.jsonl`：append-only，每次进化追加一条。

字段：

| 字段 | 类型 | 说明 |
|------|------|------|
| timestamp | str | ISO 时间戳 |
| generation | int | 代数 |
| diff_summary | str | git diff --stat |
| reasoning | str | agent 的改进推理 |
| files_changed | list[str] | 修改的文件列表 |
| test_passed | bool | 铁律检查结果 |
| human_verdict | str\|null | 人类评价（事后填写） |
| git_commit | str | commit hash |
| hint | str | 人类给的进化提示 |

进化模式下，最近 N 条日志被注入到 agent 上下文中，形成跨版本记忆。

---

## 七、CLI 设计

```bash
# 工作模式：执行编程任务
pano work "写一个计算斐波那契数列的函数并写测试"
pano work --file task.md          # 从文件读取任务

# 进化模式：触发一轮自我改进
pano evolve                       # agent 自主寻找改进点
pano evolve --hint "压缩策略太简单了"  # 人类给出改进方向

# 工具
pano --version                    # 版本号
pano log                          # 查看进化日志
pano log --last 5                 # 最近 5 条
```

---

## 八、开发里程碑

每个里程碑必须产出**可运行的产品**。严格纪律：设计审阅 → 开发 → 自测 → 验收。

### M1：项目骨架

**交付物**：可安装、可运行的空项目框架。

| 项目 | 内容 |
|------|------|
| pyproject.toml | src-layout, uv, 依赖声明 |
| 目录结构 | core/, genome/, tests/, logs/ |
| CLI | `pano --version` → 版本号；`pano work` / `pano evolve` 子命令占位 |
| 配置 | pydantic-settings, .env, config.toml |
| Git | .gitignore, 初始化仓库 |

**验收**：`uv run pano --version` 输出版本号。`uv run pytest` 全绿。

### M2：Agent Loop + 工具

**交付物**：能完成编程任务的 coding agent。

| 项目 | 内容 |
|------|------|
| genome/agent.py | 手写 async agent loop |
| genome/tools.py | 5 个工具的 schema + dispatch |
| genome/tool_impl/ | 从 MACS 移植的工具实现 |
| genome/prompts.py | 系统提示词 |
| genome/compress.py | 简单上下文压缩 |
| core/runner.py | 加载 genome 并运行 |
| 成本追踪 | JSONL 日志 |

**验收**：`pano work "写一个斐波那契函数并测试"` 成功完成。`pano work "修复这个 bug: ..."` 能读文件、定位问题、edit_file 修复、跑测试。

### M3：进化循环

**交付物**：能执行自我修改的进化系统。

| 项目 | 内容 |
|------|------|
| core/evolver.py | 进化循环 + 进化日志 |
| core/constitution.py | 4 条铁律实现 |
| core/git_ops.py | snapshot / commit / revert |
| logs/evolution.jsonl | 进化日志落地 |

**验收**：`pano evolve` 触发一次进化。agent 修改了 genome/ 中的文件。pytest 通过。git commit 成功。进化日志有记录。

### M4：自我验证

**交付物**：至少一次有意义的自我改进。

**验收**：`pano evolve` 产生的改进，Dx 看了觉得好。这是 seed 实验的最终目标。

---

## 九、配置

### .env.example

```bash
PANO_API_KEY=sk-your-key-here
PANO_MODEL=qwen/qwen-turbo
PANO_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1
```

### genome/config.toml

```toml
[agent]
max_turns = 30
context_window = 32000
keep_last_messages = 10

[tools]
allowed_commands = [
    "python", "cat", "ls", "echo", "pip", "pytest", "git",
    "grep", "head", "tail", "wc", "find", "sort", "diff",
    "rm", "mkdir", "cp", "mv", "touch", "chmod",
]
command_timeout = 30

[evolution]
recent_log_count = 5
recent_work_log_count = 3
```

---

## 十、自审视

写完这个设计方案后，我对自己的设计做一次审视：

**可能的弱点**：
1. **compress.py 太简陋**——但这是故意的，它是进化目标
2. **没有流式输出**——M2 先不做，用户体验略差但功能完整
3. **git_ops.py 用 shell=True**——安全性不理想，但 seed 阶段可接受
4. **没有 list_dir 的 TOOL_SCHEMA**——M2 开发时补全
5. **进化时 agent 的 workspace 指向 genome/**——需要确保 agent 不会把 genome/ 当成普通项目去"帮忙写代码"，而是理解"这是我自己的源码"。这靠 evolver.py 构造的进化提示词来解决

**满意的点**：
1. agent.py 的核心逻辑确实简单到 LLM 能完全理解
2. MACS 工具层的复用让初始能力不弱
3. 进化日志作为跨版本记忆，极简但有效
4. 铁律极少但关键
5. 从 seed/ 到 core/ 的边界清晰

---

*设计完成。进入 M1 开发。*
