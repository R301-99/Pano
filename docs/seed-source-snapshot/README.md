# Seed Source Snapshot

Pano Seed 阶段源代码的干净快照（2026-04-15）。

- **来源**：`src/pano/` 全量复制，保持原始目录结构
- **文件数**：36（35 个 .py + 1 个 .toml）
- **总行数**：5,383 行（.py）+ 配置
- **用途**：与 `seed-all-in-one.md` 文档集配套的代码参考

## 目录结构

```
seed-source-snapshot/
├── __init__.py              版本 + PROJECT_ROOT + litellm SSL
├── __main__.py              python -m pano 入口
├── cli.py                   CLI 入口 (chat/work/evolve/log/status)
├── config.py                pydantic-settings 多模型预设
├── core/                    高级 Agent + 基础设施（保护层）
│   ├── chat_agent.py        Chat Agent — 意图理解 + 路由
│   ├── planner.py           Planner — 技术方案 + Coder 合同
│   ├── reviewer.py          Reviewer — 质量门 + Plan 前置审阅
│   ├── evolver.py           进化管线编排
│   ├── evo_utils.py         进化辅助（上下文/日志/trace）
│   ├── context.py           共享只读上下文
│   ├── constitution.py      宪法铁律实现
│   ├── events.py            EventBus 事件总线
│   ├── failure_patterns.py  失败模式记忆
│   ├── runner.py            Agent 运行器
│   └── git_ops.py           Git 操作封装
├── genome/                  核心能力（进化对象）
│   ├── agent.py             Agent 循环 (step/run/chat)
│   ├── session.py           Session 状态管理
│   ├── guardrails.py        8 种认知护栏
│   ├── tools.py             工具 schema + dispatch
│   ├── prompts.py           系统提示词
│   ├── compress.py          上下文压缩
│   ├── memory.py            跨对话记忆
│   ├── config.toml          运行参数
│   └── tool_impl/           工具实现
│       ├── base.py          ToolResult + 路径校验
│       ├── bash.py          命令执行
│       ├── read_file.py     智能截断 + 签名索引
│       ├── write_file.py    文件写入
│       ├── edit_file.py     三级匹配 + 行号模式
│       ├── list_dir.py      目录列表
│       ├── search_in_file.py 文件内搜索
│       └── web_search.py    DuckDuckGo 搜索
└── ui/                      Web UI（实验性）
    └── server.py
```
