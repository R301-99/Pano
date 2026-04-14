# Pano

A self-evolving coding agent system.

**Status**: Seed 3.0 Complete — Final experiment phase finished (174 tests, 18 generations)

## Quick Start

```bash
# 1. 安装依赖
uv sync

# 2. 配置 API Key（创建 .env 文件）
echo 'PANO_API_KEY=sk-your-dashscope-key' > .env

# 3. 验证安装
./pano --version
./pano status
```

> `./pano` 是项目根目录下的启动脚本，会自动使用项目虚拟环境。
> 也可以用 `uv run pano` 代替，效果相同。

## Commands

### `./pano chat` — 交互式对话（主入口）

```bash
./pano chat                      # 默认模型（qwen-flash）
./pano chat -m qwen-plus         # 使用 qwen-plus 模型
./pano chat -w /path/to/project  # 指定工作目录
```

进入对话后：
- 自然语言提问 → Sage（Chat Agent）直接回答
- 编程相关请求 → 自动调度 Planner → Coder 执行
- 说"进化"/"evolve" → 触发自我进化流程
- 退出：`quit` / `q` / `退出` / `再见` / `Ctrl+C`

### `./pano work` — 执行编程任务

```bash
./pano work "创建一个 Python 计算器模块"
./pano work --file task.txt          # 从文件读取任务
./pano work "修复 bug" -w ./project  # 指定工作目录
./pano work "重构代码" -m deepseek   # 使用 deepseek 模型
```

### `./pano evolve` — 自我进化

Planner 设计方案 → Coder 执行 → pytest 验证 → Reviewer 审阅 → Git 提交/回滚。

```bash
./pano evolve                                      # 自主进化
./pano evolve --hint "优化 read_file 的错误提示"   # 定向进化
./pano evolve --dry-run --hint "测试方向"           # 仅规划，不执行
```

**前提**：需要已初始化 Git 仓库（进化依赖 Git 快照与回滚）。

### `./pano log` — 进化日志

```bash
./pano log           # 最近 10 条
./pano log -n 20     # 最近 20 条
```

状态含义：OK = 成功 / FAIL = 失败已回滚 / SKIP = Plan 被拒

### `./pano status` — 系统概览

```bash
./pano status
```

输出：版本、进化统计（OK/FAIL/SKIP）、记忆条数、Trace 归档数、Git HEAD。

## Model Presets

所有命令通过 `-m` 切换模型：

| 预设 | 模型 | 说明 |
|------|------|------|
| `qwen-flash` | qwen3.5-flash | 默认，速度快 |
| `qwen-plus` | qwen-plus | 质量高，Reviewer 默认用 |
| `deepseek` | deepseek-chat | 编程能力强 |
| `kimi` | kimi-k2.5 | 长上下文 |

使用非默认模型需要在 `.env` 中配置对应 Key：

```bash
PANO_API_KEY=sk-xxx         # dashscope（qwen-flash / qwen-plus）
PANO_DEEPSEEK_KEY=sk-xxx    # deepseek
PANO_MOONSHOT_KEY=sk-xxx    # kimi
```

## Architecture

```
Four-Role Layered Agent System
══════════════════════════════════════
 HIGH-LEVEL (read-only):
   Chat Agent  → intent understanding, dispatch
   Planner     → technical design, invokes Coder
   Reviewer    → independent quality gate

 MID-LEVEL (executor):
   Coder       → minimal context, tool-budget-constrained
══════════════════════════════════════

Evolution Pipeline:
  Planner → [Pre-review] → Coder → pytest → Reviewer → commit/revert
```

## Project Structure

```
Pano/
├── pano                # 启动脚本（./pano chat / work / evolve / log / status）
├── src/pano/           # 核心代码
│   ├── cli.py          # CLI 入口
│   ├── config.py       # 配置管理（pydantic-settings + TOML）
│   ├── core/           # 高级 Agent + 基础设施
│   │   ├── chat_agent  # 对话与调度中枢
│   │   ├── planner     # 技术方案设计
│   │   ├── reviewer    # 独立质量门控
│   │   ├── evolver     # 进化流水线
│   │   ├── evo_utils   # 进化工具（失败模式、Trace）
│   │   ├── context     # 共享只读上下文
│   │   ├── constitution# 宪法铁律
│   │   └── git_ops     # Git 操作
│   └── genome/         # 可进化核心能力
│       ├── agent       # Agent 循环 + 认知护栏
│       ├── guardrails  # 8 种循环检测机制
│       ├── compress    # 上下文压缩
│       ├── memory      # 跨对话记忆
│       └── tool_impl/  # 工具实现（read/edit/bash/search）
├── tests/              # 174 个测试用例
├── logs/               # 运行日志
│   ├── evolution.jsonl # 进化日志
│   ├── memory.jsonl    # 跨对话记忆
│   └── traces/         # 进化 Trace 归档
├── docs/               # 项目文档
├── pyproject.toml      # 项目配置
└── .env                # 环境变量（API Keys，需自行创建）
```

## Development

```bash
uv run pytest          # 运行测试（174 tests）
uv run ruff check src/ # 代码检查
uv run ruff format src/# 代码格式化
```

## Documentation

- `docs/pano.md` — 项目知识中枢
- `docs/progress.md` — 进度追踪（含 Seed 3.0 毕业考结果）
- `docs/seed-design.md` — Seed 技术设计文档
- `docs/backlog.md` — 技术债务与待办
