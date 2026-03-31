# Pano 项目进展文档（Living Document）

**项目**：Pano — 自进化 coding agent 系统
**唯一真相来源**：本文档
**维护规则**：每进入一个新里程碑时追加章节，验收通过后才能进入下一个 Sprint

---

## 阶段零：项目规划与设计

### M0.0 项目讨论与规划

**Sprint 状态**：✅ 完成

| 日期 | 事项 | 成果 |
|------|------|------|
| 2026-03-30 | 项目定位讨论 | 设计导向=自进化coding agent，产品目标=通用问题求解 |
| 2026-03-30 | 项目命名 | Pano (Panoramic/Pan-) |
| 2026-03-30 | 项目管理系统落地 | 分层文档 + Cursor Rules + ADR |
| 2026-03-30 | 认知修正 | 专注播种，不锁定远期规划；相信LLM，框架适度 |
| 2026-03-30 | 种子设计方案 | seed-design.md 讨论稿完成 |
| 2026-03-30 | MACS 代码审阅 | 读完全部核心代码，确定复用工具层、手写 loop 的方案 |
| 2026-03-30 | Seed 设计修订（v2） | 新增 MACS 工具移植、进化日志、跨版本记忆 |
| 2026-03-30 | PydanticAI 调研 | 确认当前不引入，保留未来引入路径 |
| 2026-03-30 | 正式技术设计方案 | seed-design.md v1.0，Dx 批准 |
| 2026-03-30 | 模型与 API 决策 | 阿里云 Qwen 系列 + DashScope |

---

## 实验阶段：Seed

### M1：项目骨架

**Sprint 状态**：✅ 完成

**验收**：`uv run pano --version` → `pano 0.1.0` ✓ | `uv run pytest` → 20 passed ✓

---

### M2：Agent Loop + 工具

**Sprint 状态**：✅ 完成

**目标**：能完成编程任务的 coding agent

| 项目 | 状态 | 说明 |
|------|------|------|
| MACS 工具移植 | ✅ | bash, read_file, write_file, edit_file (三级匹配), list_dir |
| tools.py | ✅ | 5 工具 OpenAI 格式 schema + dispatch |
| prompts.py | ✅ | 工作模式 + 进化模式系统提示词 |
| agent.py | ✅ | async agent loop (~120 行) |
| runner.py | ✅ | 配置加载 + workspace 准备 + 运行日志 |
| cli.py | ✅ | work 命令接通真实 agent |
| compress.py | ✅ | 滑动窗口上下文压缩（M1 已完成） |
| 成本追踪 | ✅ | logs/runs/ JSONL 自动记录 |
| LiteLLM 配置 | ✅ | openai/qwen-plus + DashScope api_base |

**验收**：
- `pano work "创建fibonacci.py + 测试"` → 5 轮完成，agent 创建代码 + 7 个测试全绿 ✓
- `uv run pytest` → 39 passed ✓
- `uv run ruff check` → 0 errors ✓

---

### M3：Evolution Loop

**Sprint 状态**：✅ 完成

**目标**：agent 能自我进化 genome/ 代码，受铁律保护

| 项目 | 状态 | 说明 |
|------|------|------|
| git_ops.py | ✅ | snapshot / commit / revert / diff / changed_files |
| constitution.py | ✅ | 4 条铁律：可回滚、pytest 全绿、agent 自检、保护区不可触碰 |
| evolver.py | ✅ | 完整进化循环：读 genome 源码 → git snapshot → 构造进化 prompt → 运行 agent → 宪法检查 → commit 或 revert |
| cli.py evolve | ✅ | evolve 命令接通真实进化引擎 |
| evolution.jsonl | ✅ | 进化日志自动追加 |
| 进化提示词 | ✅ | 包含 genome 源码、历史进化日志、工作日志、人类 hint |
| ./pano 便捷入口 | ✅ | 项目根 shell wrapper，无需 uv run |

**验收**：
- `./pano --version` → `pano 0.1.0` ✓
- `./pano work "1+1=?"` → 1 轮完成 ✓
- `./pano evolve --hint "添加 count_messages 函数"` → gen4 成功，compress.py 新增函数 ✓
- 铁律验证：gen1~gen3 因 pytest 失败自动回滚 ✓
- `./pano log` → 显示 4 条进化记录 (3✗ 1✓) ✓
- `uv run pytest` → 47 passed ✓
- `uv run ruff check` → 0 errors ✓

---

### M3.1：增强进化机制 + 多模型支持

**Sprint 状态**：✅ 完成

**目标**：提升进化成功率，降低成本，增强 LLM 自我认知

| 项目 | 状态 | 说明 |
|------|------|------|
| 多轮进化 | ✅ | 失败后不立即回滚，给 agent 最多 3 次修复机会 |
| 错误反馈 | ✅ | 将 pytest 错误和违规信息反馈给 agent 用于修复 |
| 多模型支持 | ✅ | qwen-flash/qwen-plus/deepseek/kimi 四种预设 |
| 默认模型切换 | ✅ | qwen-plus → qwen3.5-flash（成本降低 80%+） |
| 自我认知 prompt | ✅ | 完整告知 LLM：你是谁、你在做什么、你的宪法、你的代码结构 |
| CLI --model | ✅ | work 和 evolve 命令均支持 --model 切换 |
| constitution 拆分 | ✅ | check_quick（快速：pytest+保护区）+ check_self（慢：自检） |

**验收**：
- `./pano work "greet函数" --model qwen-flash` → 正常完成 ✓
- `./pano evolve --hint "添加日志功能"` → gen5 成功（qwen3.5-flash）✓
- `./pano log` → 5 条记录（3✗ 2✓），attempt 信息正确 ✓
- `uv run pytest` → 52 passed ✓
- `uv run ruff check` → 0 errors ✓

---

## Seed 实验总结

**状态**：✅ 完成（M1 + M2 + M3 + M3.1）

### 实验结论

1. **手写 async loop + LiteLLM + MACS 工具层**的技术路线完全可行
2. **4 条铁律宪法**有效保护了系统稳定性——坏的进化被自动回滚
3. **自我认知 prompt**显著提升进化质量——LLM 知道自己在改自己的代码
4. **多轮修复**比单次回滚更实用——允许 agent 从错误中学习
5. **低成本模型**（qwen3.5-flash）在进化任务上表现足够好

### 如何查看产品效果

```bash
./pano --version           # 版本确认
./pano work "任意任务"     # 执行编程任务
./pano evolve              # 触发一次无提示自主进化
./pano evolve --hint "..."  # 带提示的定向进化
./pano log                  # 查看进化历史
git log --oneline           # 查看完整 commit 历史（含进化 commit）
cat logs/evolution.jsonl    # 详细进化记录
ls logs/runs/               # 工作日志
```

### 后续方向

见 `ideas.md` — "Phase 0 设计预想"

---

## 实验阶段：Seed 2.0

### Seed 2.0：全面重构

**Sprint 状态**：✅ 完成

**目标**：在 Seed 1.0 经验基础上，重构核心架构，新增 reviewer/memory/web_search/chat，为 Phase 0 积累关键实验数据

**分支**：`seed-2.0`（main 保留 Seed 1.0 参考）

| 项目 | 状态 | 说明 |
|------|------|------|
| 分支重置 | ✅ | seed-2.0 分支，genome/ 回到 M2 baseline，清理进化产物 |
| step/Session 架构 | ✅ | agent.py 重写：StepResult enum + Session dataclass + step() 原子操作 |
| run() 重构 | ✅ | Session → loop step() → result，支持 system_prompt 参数 |
| chat() 多轮对话 | ✅ | Session 跨轮次持久化，检测 evolve trigger 触发进化 |
| CLI chat 命令 | ✅ | `pano chat` 交互式对话，支持 --model |
| web_search 工具 | ✅ | duckduckgo-search 集成，tool_impl + schema + dispatch |
| 跨对话记忆 | ✅ | memory.py (load_recent/save)，logs/memory.jsonl |
| 记忆集成 | ✅ | Session 自动加载记忆到 system prompt，runner/evolver 自动保存 |
| Reviewer agent | ✅ | 独立 LLM 上下文，JSON 结构化决策，两轮 review 协议 |
| Reviewer 微调 | ✅ | pass+tweaks → apply_tweaks 用 edit_file → re-pytest |
| Evolver v2 | ✅ | 4 阶段：agent fix → reviewer → self-check → commit |
| 进化 prompt 分离 | ✅ | system_prompt + user_task 分开传入，不再混在 user message |
| git_ops 扩展 | ✅ | 新增 diff_from(ref) 获取完整 diff（reviewer 使用） |
| config 扩展 | ✅ | config.toml + load_genome_config 增加 [reviewer] 配置段 |
| 测试覆盖 | ✅ | 81 tests passed（新增 memory/web_search/reviewer/evolver/cli 测试） |
| ruff clean | ✅ | 0 errors |

**验收**：
- `./pano --version` → `pano 0.1.0` ✓
- `./pano --help` → 4 commands: work, chat, evolve, log ✓
- `./pano chat --help` → 显示 workspace 和 model 选项 ✓
- `uv run pytest` → 81 passed ✓
- `uv run ruff check` → All checks passed ✓

**新架构**：
```
genome/agent.py
  StepResult  — 枚举：TOOL_CALLS / RESPONSE / ERROR
  Session     — 状态容器：messages, config, token counters
  step()      — 原子操作：一次 LLM 调用 → 处理 tool_calls 或返回文本
  run()       — 单任务循环：Session + 循环 step() 直到 RESPONSE
  chat()      — 对话循环：Session 持久化 + 循环 (输入 → step → 输出)

core/reviewer.py
  ReviewResult — verdict (pass/tweak/reject)
  plan()      — 进化规划：接收 hint → 设计任务计划 → 交给 coder
  review()    — 独立 LLM 审阅，精细上下文，JSON 解析
  apply_tweaks() — 使用 edit_file 工具应用微调（路径自动归一化）

core/evolver.py (v2.1)
  Phase 0: Reviewer 规划（如有 hint）
  Phase 1: Coder 按计划修改代码 + pytest fix loop (max 3 attempts)
  Phase 2: Reviewer 审阅（单轮：pass / tweak 一次 / reject）
  Phase 3: Agent self-check
  Phase 4: Commit + log + memory
```

---

### Seed 2.1：大规模优化

**Sprint 状态**：✅ 完成

**目标**：基于 Seed 2.0 真机使用发现的 20+ 问题进行系统性修复和优化

| 项目 | 状态 | 说明 |
|------|------|------|
| bash_tool crash fix | ✅ | shlex.split ValueError 捕获，不再因引号不闭合而崩溃 |
| Reviewer 重设计 | ✅ | 双角色：plan()规划 + review()审阅，移除 rework，仅 pass/tweak/reject |
| Reviewer tweak 路径修复 | ✅ | _normalize_genome_path 自动剥离 src/pano/genome/ 前缀 |
| duckduckgo warning 抑制 | ✅ | warnings.catch_warnings 过滤 RuntimeWarning |
| web_search 简化输出 | ✅ | 移除 emoji 和 markdown 过度装饰，返回简洁列表 |
| Evolver v2.1 流程 | ✅ | planner → coder → pytest → reviewer review → commit |
| Chat UX 升级 | ✅ | 美化头部、Pano: 前缀、工具调用 dim 化、错误恢复 |
| evolve trigger 精确化 | ✅ | _parse_evolve_trigger 替代 _is_evolve_trigger，不再误触发 |
| evolve hint 传递 | ✅ | "进化 优化压缩" → hint="优化压缩" 传入 evolver |
| Chat 错误恢复 | ✅ | try/except 包裹 step 和 on_evolve，不再崩溃退出 |
| Evolution prompt 改进 | ✅ | 明确相对路径规范、禁止手动 pytest、bash 引号警告 |
| 测试覆盖 | ✅ | 96 tests passed（新增 agent trigger/path normalization/bash edge case） |
| ruff clean | ✅ | 0 errors |

**验收**：
- `uv run pytest` → 96 passed ✓
- `uv run ruff check` → All checks passed ✓
- `./pano chat` → 美化头部 + 正常退出 ✓
- `./pano --help` → 4 commands ✓
- `./pano log` → 正常显示 ✓
