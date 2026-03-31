# MACS — Multi-Agent Coding System

轻量可控的多智能体编程系统。

## 快速开始

### 环境要求

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) 包管理器

### 安装

```bash
# 克隆项目
git clone <repo-url>
cd MACS

# 配置 API Key
cp .env.example .env
# 编辑 .env，填入你的 API Key

# 安装依赖（uv 自动处理）
uv sync
```

### 配置

在项目根目录的 `.env` 文件中配置：

```env
# 必填：LLM API Key
MACS_API_KEY=your-api-key-here

# 可选：模型名称（默认 qwen3-max）
MACS_LLM_MODEL=qwen3-coder-next

# 可选：API 地址（默认阿里云 DashScope）
MACS_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

### 使用

**交互式 Agent 对话（推荐）：**

```bash
# 进入交互模式 — Agent 可以读写文件、执行命令、精准编辑代码
uv run macs chat

# 指定工作目录
uv run macs chat -w ./my_project

# 单轮指令
uv run macs chat "在当前目录创建一个 hello.py 并运行它"
```

**执行编程任务（自主模式）：**

```bash
# Agent 自主修复 bug，自动循环纠错，完成后自动验证测试
uv run macs run "修复 counter.py 中的 bug，使所有测试通过"

# 指定工作目录和模型
uv run macs run "重构代码" -w ./my_project -m qwen3-coder-next

# 查看详细工具调用 Trace
uv run macs run "修复 bug" --verbose
```

### Agent 能力

| 工具 | 功能 | 说明 |
|------|------|------|
| **bash** | 执行 shell 命令 | pytest、pip、git 等白名单内命令 |
| **read_file** | 读取文件 | 带行号输出，支持偏移和限制 |
| **edit_file** | 精准编辑 | SEARCH/REPLACE 模式，只改目标行 |
| **write_file** | 创建新文件 | 自动备份，仅用于新建文件 |
| **list_dir** | 列目录 | 排除隐藏文件 |

### 交互模式命令

在 `macs chat` 交互模式中：

| 命令 | 功能 |
|------|------|
| `/help` | 显示帮助 |
| `/clear` | 清空对话历史 |
| `/tokens` | 查看 Token 用量和成本 |
| `/status` | 查看 Agent 工作记忆（Scratchpad） |
| `/diff` | 查看本次会话中所有文件变更 |
| `/model` | 查看当前模型 |
| `/exit` | 退出 |

### 项目规范注入（MACS.md）

在工作目录下放一个 `MACS.md` 文件，Agent 会自动读取并遵循其中的规范：

```markdown
# 项目规范
- 使用 snake_case 命名
- 所有函数必须有 docstring
- 使用 pytest 测试
```

### 确定性测试验证

`macs run` 执行完毕后，系统会**自动检测**工作目录中的测试文件并运行 pytest。
如果测试不通过，Agent 会自动修复（最多重试 2 次）。这是硬编码强制的，不依赖 Agent 自觉。

## 项目结构

```
src/macs/
├── cli.py          # CLI 入口（Typer + Rich + prompt_toolkit）
├── agent.py        # Agent Loop 编排器 + 确定性 Middleware
├── compaction.py   # 上下文压缩（prune → LLM 摘要 → truncate）
├── config.py       # 配置管理（pydantic-settings）
├── cost.py         # Token 成本追踪 + 结构化日志
├── llm.py          # LLM 客户端封装
├── prompts.py      # 系统提示词 + Scratchpad 定义
├── retry.py        # 网络重试机制
├── streaming.py    # 流式渲染
└── tools/          # Agent 工具集
    ├── bash.py
    ├── read_file.py
    ├── write_file.py
    ├── edit_file.py  # SEARCH/REPLACE 精准编辑
    └── list_dir.py
```

## 开发

```bash
# 运行测试（100 个，约 6 秒）
uv run pytest tests/ -m "not smoke"

# 代码检查
uv run ruff check src/ tests/

# 冒烟测试（需要真实 API）
uv run pytest -m smoke

# Phase 2 能力展示
uv run python scripts/demo_phase2.py

# 运行评测（需要真实 API，消耗额度）
uv run python tests/evals/run_evals.py --runs 2 --levels L1,L2,L6,L7
```

## 技术栈

- **PydanticAI** — Agent 框架
- **Typer + Rich** — CLI
- **prompt_toolkit** — 交互式 REPL
- **pydantic-settings** — 配置管理
- **uv** — 包管理
