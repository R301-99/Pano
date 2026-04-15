# Pano — 自进化 Coding Agent 系统

## 项目定位

Pano 是一个**自进化的 coding agent 系统**，产品目标是**问题解决（problem-solving）**。
核心理念：agent 能修改自己的代码，通过测试验证，由独立审阅者把关质量，最终自主提交或回滚。
这是一个**探索性项目**——我们鼓励大胆提出任何想法，但每一步都必须以产品思维深度思考。

当前处于 **Seed 3.0** 实验阶段，已历经 13+ 代进化迭代。

## 铁律（所有开发必须遵守）

### 0. 产品思维

这是探索性工作。高度鼓励提出任何想法。
**每一步对话，必须以产品思维深度思考后讨论。**
不是写完能跑就行——要思考：这个改动对系统的长期演进意味着什么？

### 1. 先调研后动手

接到任何任务：
1. **通读**项目现有代码和架构
2. **搜索**有无成熟开源库/框架可直接复用
3. **对比**至少 2 个方案
4. **汇报**调研结论和推荐方案
5. **确认**后才动手写代码

**绝不重复造轮子。**

### 2. 先计划后编码

复杂任务须先给出路线图。
简单任务至少在心里有清晰的步骤分解。
改动超过 3 个文件的任务，必须先列出改动清单。

### 3. 质量底线

- **模块化**：单文件不超 500 行
- **关注点分离**：每个模块职责单一
- **错误处理**：不能让用户看到裸异常
- **注释**：解释 why 而非 what
- **风格一致**：遵循项目已有命名约定和代码风格
- **不硬编码密钥**：所有敏感信息走环境变量

### 4. 复用优先

- 优先使用项目**已引入的依赖**
- 引入新库前**说明理由**
- 选社区活跃、文档完善的方案

项目当前核心依赖：
- LLM 调用：`litellm`
- CLI：`typer` + `rich`
- 配置：`pydantic-settings` + TOML
- 测试：`pytest`
- 检查：`ruff`

### 5. 不确定就问

遇到以下情况**立即停下来问**，不要猜测或用破坏性方式绕过：
- 需求不清晰
- API 行为不确定
- 两次尝试失败
- 改动可能影响其他模块

### 6. 每轮开发必须自测

**这是死命令。**
每一轮修改完成后：
1. `ruff check src/pano/` 必须通过
2. `pytest tests/` 全绿（174+ tests）
3. 如果改了 CLI 交互，必须用 `pano chat` 实际验证
4. 不能自测通过就**严禁交付**

## 四角色架构

```
HIGH-LEVEL（只读）:
  Chat Agent  → 意图理解 + 路由调度（统一入口）
  Planner     → 技术方案设计（唯一能调起 Coder 的角色）
  Reviewer    → 独立质量门控（pass / tweak / reject）

MID-LEVEL（执行）:
  Coder       → 最小上下文 + 工具预算约束 + 语法安全网
```

## 进化管线

```
Planner 规划 → Pre-review 审查 → Coder 编码
  → pytest 验证 → Reviewer 审阅 → commit / revert
```

关键约束：
- Coder 的 workspace 是 `src/pano/`，所有路径相对于此
- `tests/` 和 `pyproject.toml` 受保护，不可被 Coder 修改
- 每次进化前 Git snapshot，失败自动 revert
- Reviewer 是质量关卡，不是阻碍者——核心功能已实现时优先 tweak 而非 reject

## 项目结构

```
Pano/
├── src/pano/           # 核心代码（Coder 的 workspace）
│   ├── __init__.py     # 版本 + PROJECT_ROOT + litellm SSL 配置
│   ├── cli.py          # CLI 入口（chat/work/evolve/log/status）
│   ├── config.py       # 配置管理（多模型预设）
│   ├── core/           # 高级 Agent + 基础设施
│   │   ├── chat_agent.py   # 对话调度中枢（respond/delegate 路由）
│   │   ├── planner.py      # 技术方案 + Coder 执行环境合同
│   │   ├── reviewer.py     # 独立审阅（pass/tweak/reject）
│   │   ├── evolver.py      # 进化管线编排
│   │   ├── context.py      # 共享只读上下文（元认知/代码结构/历史）
│   │   ├── constitution.py # 宪法铁律（测试全绿/保护文件/自检）
│   │   └── git_ops.py      # Git 操作封装
│   └── genome/         # 可进化核心能力
│       ├── agent.py        # Agent 循环（step/run/chat）
│       ├── session.py      # Session 状态（on_text/on_stream/confirm）
│       ├── guardrails.py   # 8 种认知护栏
│       ├── tools.py        # 工具 schema + dispatch
│       ├── prompts.py      # 系统提示词
│       ├── compress.py     # 上下文压缩
│       ├── memory.py       # 跨对话记忆
│       ├── config.toml     # 运行参数
│       └── tool_impl/      # 工具实现
├── tests/              # 测试用例（受保护）
├── logs/               # 运行日志 + 进化记录 + 记忆
└── docs/               # 项目文档
```

## 关键技术细节

### LLM 调用

- 统一通过 `litellm.acompletion()` 调用
- 支持 `stream=True` 实现流式输出
- **重要**：litellm streaming 走 aiohttp，当前环境有 SSL 证书问题，
  必须在 `__init__.py` 中设置 `litellm.ssl_verify = False`

### Chat Agent 的输出协议

- **直接回答（respond）**：输出纯文本，支持流式逐 token 展示
- **委派（delegate_planner/delegate_evolve）**：输出 JSON
- CLI 侧通过检测前几个字符区分纯文本和 JSON

### Coder 的工具预算

| 参数 | 默认值 | 说明 |
|------|--------|------|
| tool_budget | 60 | 起步预算（活跃编辑时自动扩展到 150）|
| same_file_read_limit | 25 | 同文件读取上限（软限制，可人工追加）|
| error_threshold | 8 | 连续错误熔断 |

### 已知失败模式

从 13 代进化中沉淀的教训：
- Coder 容易在"分析"中耗尽预算而不执行 edit_file
- search/replace 对复杂多行结构匹配困难，应及时切换行号模式
- Coder 修改 CLI 后容易引入未定义变量（如删除定义但保留引用）
- Reviewer 过于严格会阻碍进化（应 tweak 而非 reject 可修复的问题）

## 开发命令

```bash
uv sync                  # 安装依赖
uv run pytest            # 跑测试
uv run ruff check src/   # 代码检查
./pano chat -m qwen-plus # 交互式对话
./pano evolve --hint "..." # 触发进化
./pano log               # 查看进化历史
./pano status            # 系统概览
```
