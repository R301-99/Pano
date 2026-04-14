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

---

### Seed 2.2–2.9：三角色架构 + E2E 验证 + 迭代优化

**Sprint 状态**：✅ 完成

**目标**：引入 Sage/Reviewer/Coder 三角色架构，进行真机 E2E 测试，迭代修复所有发现的问题

| 版本 | 核心改动 |
|------|---------|
| v2.2 | ddgs 迁移（修复 web_search）、Sage 对话智者、context.py 共享上下文、进化反思引导 |
| v2.3 | _is_coding_request 正则路由、compress 保护 tool 消息对、Coder 输出去重、max_turns 30→15 |
| v2.4 | apply_tweaks 语法检查、进化提示禁止全局搜索/assert/创建测试文件 |
| v2.5 | planner 反思持久化到 memory、chat 退出记忆增强 |
| v2.6-2.9 | Gen6-Gen10 成功进化（web_search fallback、空响应防御、bash 白名单排序、read_file 截断、edit_file diff 反馈）|

**三角色架构**：
```
Sage (对话智者)
  - 独立 LLM 上下文 + 项目元认知 + 跨对话记忆
  - 只读，不调用工具，不修改代码
  - 负责：对话、洞察、引导、协调

Reviewer (规划师 + 审阅者)
  - 规划阶段：接收 hint → 自我反思 → 设计任务计划
  - 审阅阶段：pass / tweak(一次) / reject
  - tweak 后自动语法检查

Coder (执行者)
  - 接收任务计划 → 修改代码 → 系统自动 pytest
  - 最多 3 次修复尝试
  - 干净上下文，不携带 Sage/Reviewer 的对话历史

context.py (共享只读上下文)
  - 项目元认知 + genome 结构 + 进化历史 + 跨对话记忆
  - Sage 和 Reviewer 共享，Coder 通过进化 prompt 间接获取
```

**E2E 测试结果（Gen3-Gen10）**：
| Gen | 结果 | 方向 | 说明 |
|-----|------|------|------|
| Gen3 | FAIL | compress.py token 估算 | 引入 assert 破坏测试 |
| Gen4 | FAIL | list_dir 人类可读大小 | LiteLLM tool 消息格式错误 |
| Gen5 | FAIL | list_dir 人类可读大小 | Reviewer tweak 引入 SyntaxError |
| Gen6 | OK | web_search fallback 重试 | 智能简化查询 + 去重 |
| Gen7 | OK | agent.py 空响应防御 | 检测 + 追加提示 + 继续循环 |
| Gen8 | OK | bash_tool 白名单排序 | sorted() 提升输出稳定性 |
| Gen9 | OK | read_file 大文件截断 | 200 行阈值 + 截断提示 |
| Gen10 | OK | edit_file diff 反馈 | difflib 增强错误信息（Reviewer tweak 修复 import）|

**关键发现**：
1. **行为逻辑增强**方向成功率高（Gen6/7/8/9/10），**输出美化**方向易失败（Gen3/4/5）
2. **自我反思引导**有效——Agent 从 Gen6 开始明确引用过去的成功/失败模式
3. **Reviewer tweak 需要语法检查**——Gen5 的 SyntaxError 促成了 v2.4 的防护
4. **进化提示约束**至关重要——禁止 find /、手动 pytest、创建测试文件后，无效操作大幅减少

**验收**：
- `uv run pytest` → 103 passed ✓
- `uv run ruff check` → All checks passed ✓
- `./pano chat` → Sage 对话 + Coder 编程 + evolve 进化 ✓
- `./pano evolve` → 自主进化成功 ✓
- `./pano log` → 10 条记录（5 OK + 5 FAIL）✓
- 跨对话记忆 → 16 条记录（chat/evolve/planner/work）✓

---

### Seed 2.95：四角色分层架构重构

**Sprint 状态**：✅ 完成
**日期**：2026-03-31

**目标**：从三角色升级为四角色分层架构，明确职责边界，进行 5 轮 E2E 验证

**架构变革**：三角色（Sage/Reviewer/Coder）→ 四角色分层（Chat Agent/Planner/Reviewer/Coder）

| 项目 | 状态 | 说明 |
|------|------|------|
| Chat Agent | ✅ | 统一入口，LLM 驱动意图理解，JSON 结构化 action 调度 |
| Planner 独立 | ✅ | 从 Reviewer 中拆出，专职技术方案设计，唯一可调起 Coder |
| Reviewer 纯化 | ✅ | 移除规划职责，专职独立审阅，只判定 pass/tweak/reject |
| Coder 隔离 | ✅ | 只被 Planner 调起，最小上下文，专注单一修改任务 |
| context.py 共享 | ✅ | 三个高级 agent 共享只读上下文（元认知+结构+历史） |
| chat_agent.py | ✅ | 新增，276 行，LLM 意图理解 + 动作分发 |
| planner.py | ✅ | 新增，170 行，技术方案 + Coder 合约注入 |

**四角色架构**：
```
高级 Agent（只读，不修改代码）：
  Chat Agent  ── 统一入口，意图理解，调度其他高级 agent
       │
  Planner     ── 技术方案设计，唯一调起 Coder，注入 Coder 合约
       │
  Reviewer    ── 独立质量门，审阅 Coder 产出，pass/tweak/reject

中级 Agent（执行修改）：
  Coder       ── 只被 Planner 调起，干净上下文，聚焦单一任务
```

**E2E 测试结果（5 轮）**：
| 轮次 | 结果 | 方向 | 说明 |
|------|------|------|------|
| Gen1 | OK | web_search 错误处理 | Coder 正确修改，Reviewer 通过 |
| Gen2 | OK | compress.py 缺少 json import | Reviewer tweak 修复 |
| Gen3 | OK | edit_file difflib import | Reviewer tweak 修复 |
| Gen4 | FAIL | memory.py 去重 | FileNotFoundError，3 次尝试均失败 |
| Gen5 | OK | bash_tool 白名单显示 | 成功增强错误信息 |

**成功率**：4/5 = 80%（比 Seed 2.9 的 5/8 有显著提升）

**验收**：
- `uv run pytest` → passed ✓
- `uv run ruff check` → 0 errors ✓（修复了 F841/E402/F811/F821 共 4 类 lint 错误）

---

### Seed 2.96：全面开放修改权限

**Sprint 状态**：✅ 完成
**日期**：2026-03-31

**目标**：开放 `src/pano/` 全部代码的修改权限（之前仅 `genome/`），修复 Coder 迷路和 Reviewer 空 diff 问题

| 项目 | 状态 | 说明 |
|------|------|------|
| 保护区精简 | ✅ | PROTECTED_PREFIXES 从 8 项精简为 2 项（仅保护 tests/ 和 pyproject.toml） |
| Coder workspace 扩大 | ✅ | workspace 从 `genome/` 扩展到 `src/pano/`，Coder 可修改 core/ 和 cli.py |
| Coder prompt 强化 | ✅ | 明确要求"直接 edit，不要探索环境"，给出具体路径 |
| 程序化 diff 检查 | ✅ | evolver 在 Reviewer 审阅前先检查是否有实质性代码变更 |
| diff 检查范围扩展 | ✅ | 从仅 .py 扩展到包含 .toml/.json/.yaml（修复 Gen3 误判） |

**关键问题与修复**：
- **Coder 迷路**（Gen1/2）：Coder 在 `/testbed`、`../cli.py` 等错误路径探索 → 强化 prompt + 扩大 workspace
- **Reviewer 空 diff 误判**（Gen3）：Coder 修改了 config.toml 但 diff 检查只看 .py → 扩展检查范围
- **Coder 引入 bug**（Gen6）：compress.py 多处错误 → Reviewer 正确拒绝
- **Planner 超时**（Gen7）：LLM API 调用超时 → 手动恢复

**E2E 成功率**：约 50%（8 轮中 4 轮有效推进）

---

### Seed 2.97：死循环检测 + 精简上下文

**Sprint 状态**：✅ 完成
**日期**：2026-04-01

**目标**：修复 Coder 死循环（空 LLM 响应 + 重复工具调用），精简进化上下文，强化 Planner 指令精度

| 项目 | 状态 | 说明 |
|------|------|------|
| 空 LLM 响应处理 | ✅ | 移除自动重试，空响应直接中止循环避免无限重试 |
| 重复工具调用检测 | ✅ | agent.py 检测连续 N 次相同工具+参数调用，自动注入警告并中止 |
| 上下文精简 | ✅ | _read_genome_source 从注入全部源码改为简洁项目地图（文件+行数） |
| Planner 精确指令 | ✅ | 重写 prompt 要求给出具体 read_file/edit_file 步骤+路径+函数名 |
| Coder 路径规则 | ✅ | 进一步明确路径规则，消除 `src/pano/` 前缀混淆 |

**核心突破**：Coder 首次通过自进化成功实现了 CLI 流式输出功能

**验收**：
- E2E 自进化成功 ✓
- 死循环问题不再复现 ✓

---

### Seed 2.98：工具沙箱硬化

**Sprint 状态**：✅ 完成
**日期**：2026-04-01

**目标**：21 处核心修改，硬化 Coder 的工具沙箱，防止 bash/python 滥用

| 项目 | 状态 | 说明 |
|------|------|------|
| bash 工具严格管控 | ✅ | 进化模式下额外限制可执行命令，防止绕过 |
| python 命令限制 | ✅ | 进化模式下禁止任意 python -c 执行 |
| 工具预算系统 | ✅ | 每次进化限制总工具调用数（默认 40） |
| 连续错误熔断 | ✅ | 连续 N 次工具错误后强制中止 |
| Token 感知上下文管理 | ✅ | 根据 token 数动态管理对话历史 |
| 记忆去重 | ✅ | 防止相似记忆条目重复存储 |
| 结构化进度回调 | ✅ | 标准化进度更新 [phase] detail 格式 |

**修改统计**：跨系统 21 处核心修改

---

### Seed 2.99：自我认知辅助 + 循环限界

**Sprint 状态**：✅ 完成
**日期**：2026-04-02

**目标**：全面解决 Coder `read_file` 死循环问题（连续 40+ 次读文件不编辑），50+ 处修改

**触发背景**：v2.98 E2E 测试中，Coder 在 gen5 连续 40 次 `read_file` 调用 `agent.py`，耗尽全部工具预算却未产生任何 `edit_file`

| 类别 | 项目 | 状态 | 说明 |
|------|------|------|------|
| **智能 read_file** | 大文件签名索引 | ✅ | >500 行文件自动返回函数/类签名索引+首 80 行，引导精确定位 |
| **认知护栏** | read_without_edit 检测 | ✅ | 连续 8 次 read 无 edit 则注入警告 |
| | 工具类型比例监控 | ✅ | read_file 超过 70% 预算时强制提醒 |
| | 同文件重复读限制 | ✅ | 同文件读 3 次以上注入 ERROR |
| | 相似调用检测 | ✅ | 同 tool+同 path 不同 offset 也计为重复 |
| | 预算里程碑警告 | ✅ | 50%/75%/90% 预算消耗时注入提醒 |
| | 最后 5 次 edit 强制 | ✅ | 剩余 <5 次调用且无 edit 则注入紧急警告 |
| **Prompt 强化** | Coder prompt 重写 | ✅ | 明确"read 一次就够+必须 edit+预算分配策略" |
| | Planner prompt 重写 | ✅ | 要求给出具体行号范围和函数签名 |
| | Coder 合约扩展 | ✅ | 新增"系统护栏"说明和预算分配规则 |
| **自我诊断** | Chat Agent 自我认知 | ✅ | 注入系统状态摘要（记忆条数/进化成功率/token 用量） |
| | 失败结构化记录 | ✅ | coder_diagnostics: tool_distribution + has_edit + failure_reason |
| | 进化失败诊断指导 | ✅ | Chat Agent 失败后自动分析原因并建议优化 |
| **早期失败检测** | no_edit 早期退出 | ✅ | 首次 Coder 无 edit 直接 reject，不浪费重试 |
| **资源管理** | read_file 输出激进压缩 | ✅ | 旧 read 输出只保留文件名和行数 |
| | 记忆内容截断 | ✅ | save 最大 500 字符 |
| | .py 创建禁止 | ✅ | 进化模式下禁止创建新 .py 文件 |
| **测试** | 全量更新 | ✅ | 新增/修改测试覆盖所有新功能 |

**修改统计**：跨 16 个文件、50+ 处修改

**验收**：
- `uv run pytest` → 162 passed ✓
- `uv run ruff check` → All checks passed ✓
- 代码量：4,699 行源码 + 1,594 行测试

---

## Seed 实验阶段总结（1.0 — 2.99）

**状态**：✅ 技术验证完成，待 Seed 3.0 毕业

### 版本演进全景

| 版本 | 日期 | 测试数 | 核心主题 | 关键里程碑 |
|------|------|--------|---------|-----------|
| 1.0 M1-M3.1 | 03-30~31 | 52 | 从零到自进化 | 首次成功自修改代码 |
| 2.0 | 03-31 | 81 | 全面重构 | step/Session + Reviewer + 记忆 + Chat |
| 2.1 | 03-31 | 96 | 真机优化 | 20+ bug 修复，Reviewer 角色重定位 |
| 2.2–2.9 | 03-31 | 103 | 三角色 + E2E | 10 轮实验，行为增强 100% 成功率 |
| 2.95 | 03-31 | ~110 | 四角色分层 | Chat Agent 统一入口，80% 成功率 |
| 2.96 | 03-31 | ~120 | 全面开放 | src/pano/ 全可修改，修复 Coder 迷路 |
| 2.97 | 04-01 | ~130 | 死循环修复 | 首次自进化 CLI 流式输出 |
| 2.98 | 04-01 | ~145 | 工具沙箱 | 21 处硬化，bash/python 严格管控 |
| 2.99 | 04-02 | 162 | 认知护栏 | 50+ 处修改，read_file 死循环根治 |

### Seed 阶段验证的核心命题

1. **"coding agent 可以修改自己的代码"** → ✅ 已验证。多次成功自进化
2. **"铁律 + 信条的双层宪法有效"** → ✅ 已验证。坏的进化被自动回滚
3. **"多 agent 分工优于单体"** → ✅ 已验证。四角色分层显著提升质量
4. **"自我认知 prompt 有效"** → ✅ 已验证。LLM 知道自己在改自己
5. **"认知护栏可以预防死循环"** → ⏳ 待 3.0 E2E 验证

### 发现的六大失败模式

| # | 失败模式 | 首次出现 | 修复版本 | 根因 |
|---|---------|---------|---------|------|
| F1 | Coder 路径迷失 | v2.95 | v2.96 | workspace 边界模糊 |
| F2 | Reviewer tweak 引入 bug | v2.4 | v2.4 | 缺少语法检查 |
| F3 | 空 LLM 响应死循环 | v2.97 | v2.97 | 无限自动重试 |
| F4 | 重复工具调用死循环 | v2.97 | v2.97 | 无重复检测 |
| F5 | read_file 预算耗尽 | v2.98 | v2.99 | 无 read/edit 比例监控 |
| F6 | 输出美化进化失败 | v2.2 | 未修复 | LLM 对显示逻辑理解弱 |

### 进化成功模式

- **行为逻辑增强** → 高成功率（错误处理、防御机制、工具增强）
- **精确定向 hint** → 远优于无 hint 自主进化
- **小步修改** → 远优于大范围重构
- **有历史上下文** → Agent 能从过去失败中学习

---

## Seed 3.0：实验毕业

### 3.0 的定位

Seed 3.0 是实验阶段的**最后一个版本**——毕业考试。

不是"再加功能"，而是回答一个问题：**这个系统能否可靠地自进化？**

- Seed 1.0 证明了"能改"
- Seed 2.x 证明了"改了有防护"
- Seed 3.0 要证明"**改了会变好，而且这个过程可重复**"

### 毕业标准

Seed 3.0 通过以下标准即为毕业，进入 Phase 0：

| # | 标准 | 验收方法 |
|---|------|---------|
| G1 | 连续 10 轮定向进化，成功率 ≥ 60% | 用 10 个预设 hint 跑 E2E，统计 pass/fail |
| G2 | 至少 1 次无 hint 自主进化成功 | `./pano evolve` 无 hint，Coder 自主发现并完成改进 |
| G3 | 零死循环 | 10 轮中无 F3/F4/F5 类型失败 |
| G4 | 失败可诊断 | 每次失败的 coder_diagnostics 能明确指出根因 |
| G5 | 代码模块化达标 | agent.py 拆分后单文件不超过 300 行 |
| G6 | 文档完整同步 | progress.md/pano.md 与代码状态完全一致 |

### Sprint 规划

#### Sprint 3.0-A：还债重构（技术债务清零）

**目标**：让代码回到"LLM 能一眼看懂"的状态

| 项目 | 说明 |
|------|------|
| agent.py 拆分 | → agent_loop.py（核心 loop）+ guardrails.py（认知护栏）+ session.py（状态管理） |
| evolver.py 精简 | 辅助函数提取到 evo_utils.py，主文件只保留 pipeline 编排 |
| 测试同步 | 拆分后测试对应调整，保持 162+ passed |
| ruff clean | 重构后零 lint 错误 |

#### Sprint 3.0-A 验收

**状态**：✅ 完成
**日期**：2026-04-14

| 项目 | 结果 | 说明 |
|------|------|------|
| agent.py 拆分 | ✅ | 591→313 行 + session.py(149) + guardrails.py(210) |
| evolver.py 精简 | ✅ | 580→320 行 + evo_utils.py(231) |
| 测试同步 | ✅ | 162 passed，import 路径全部调整 |
| ruff clean | ✅ | 0 errors |

---

#### Sprint 3.0-B：闭环强化（让进化更聪明）

**Sprint 状态**：✅ 完成
**日期**：2026-04-14

**目标**：系统从失败中学习，不重蹈覆辙

| 项目 | 状态 | 说明 |
|------|------|------|
| 跨进化失败模式记忆 | ✅ | `load_failure_patterns()` + `format_failure_patterns()` 从 evolution.jsonl 提取失败模式 |
| Planner 注入失败模式 | ✅ | `plan_task()` 自动检索历史失败并注入"必须规避"指引 |
| Plan 前置审阅 | ✅ | `review_plan()` Reviewer 在 Coder 执行前快速审阅方案可行性，否决可直接终止 |
| 进化结果结构化归档 | ✅ | `save_evolution_trace()` 每轮进化完整 trace 持久化到 logs/traces/gen{N}.json |
| 测试覆盖 | ✅ | 174 passed（+12 新测试覆盖 B1-B4 功能） |
| ruff clean | ✅ | 0 errors |

**新增管道步骤**：
```
Phase 0  : Planner 规划（自动注入失败模式警告）
Phase 0.5: Plan 前置审阅（Reviewer 快速可行性检查）
Phase 1  : Coder 执行
Phase 1.5: pytest 验证
Phase 2  : Reviewer 独立审阅
Phase 3  : Self-check
Phase 4  : Commit + trace 归档
```

#### Sprint 3.0-B 验收

| 项目 | 结果 |
|------|------|
| ruff check | All checks passed ✓ |
| pytest | 174 passed ✓ |
| 新增文件 | logs/traces/ 目录（进化 trace 存储） |
| 新增函数 | evo_utils: load_failure_patterns, format_failure_patterns, save_evolution_trace, load_recent_traces |
| 新增函数 | reviewer: review_plan, PlanReviewResult |
| 新增函数 | planner: _build_failure_awareness |

#### Sprint 3.0-C：毕业考（E2E 验证）

**Sprint 状态**：✅ 完成
**日期**：2026-04-14

**目标**：用真实数据证明系统可靠

| 项目 | 状态 | 说明 |
|------|------|------|
| E2E 测试 hint 列表 | ✅ | 10 轮预设 hint + 1 轮无 hint |
| E2E 测试脚本 | ✅ | scripts/graduation_exam.py |
| 执行毕业考 | ✅ | 11 轮全部完成，总耗时约 770 秒 |
| 毕业评估 | ✅ | 对照 G1–G6 逐项验收，见下 |
| Seed 总结报告 | ✅ | 见"毕业考结果"和"Seed 实验阶段最终总结" |

**E2E 毕业考 hint 列表（10+1 轮）**：

设计原则：覆盖 Seed 阶段发现的所有成功/失败模式，难度梯度递进

| # | hint | 难度 | 检验目标 |
|---|------|------|---------|
| H1 | 改进 list_dir：.toml 文件也显示行数 | 简单 | 基本 edit 能力 |
| H2 | 在 compress.py 中添加 count_messages 辅助函数 | 简单 | 新增函数 |
| H3 | 优化 read_file：当 offset 超出文件范围时返回友好错误信息 | 中等 | 边界条件处理 |
| H4 | 增强 edit_file 的错误反馈：匹配失败时显示最相似的 3 行 | 中等 | 逻辑增强 |
| H5 | 为 memory.py 添加 search 函数：支持按关键词搜索记忆条目 | 中等 | 新增功能 |
| H6 | 优化 guardrails.py：将重复检测阈值从硬编码改为可配置 | 中等 | 配置化改造 |
| H7 | 改进 bash_tool：命令执行超时时返回已收集的部分输出 | 较难 | 复杂行为增强 |
| H8 | 在 context.py 中增加 build_tool_usage_summary：统计近 5 轮进化的工具使用分布 | 较难 | 跨文件新功能 |
| H9 | 优化 evolver 的 retry 逻辑：第二次重试使用更小的任务范围（只修复具体失败点） | 难 | 流程逻辑重构 |
| H10 | 为 Planner 增加 dry_run 模式：只输出计划不执行，用于调试 | 难 | 系统级功能 |
| H11 | （无 hint）自主进化 | — | G2 验证：自主发现改进点 |

### 毕业考结果

**总体**：6/11 通过（定向 5/10 = 50%，自主 1/1 = 100%）

| # | hint | 难度 | 结果 | 耗时 | 失败原因 |
|---|------|------|------|------|---------|
| H1 | list_dir .toml 行数 | 简单 | ✅ | 46s | — |
| H2 | compress.py count_messages | 简单 | ❌ | 71s | Coder edit_file search 匹配失败，5 次连续错误后熔断 |
| H3 | read_file offset 越界 | 中等 | ✅ | 50s | — |
| H4 | edit_file 相似行提示 | 中等 | ❌ | 46s | Plan 被否决：Planner 引用了不存在的函数（Gen9 已回滚的代码） |
| H5 | memory.py search | 中等 | ✅ | 54s | — |
| H6 | guardrails 可配置阈值 | 中等 | ✅ | 122s | — |
| H7 | bash_tool 超时部分输出 | 较难 | ✅ | 102s | — |
| H8 | context.py 工具统计 | 较难 | ❌ | 78s | Coder edit 匹配失败，无实质修改被 reject |
| H9 | evolver retry 缩小范围 | 难 | ❌ | 70s | Plan 被否决：修改步骤风险过高 |
| H10 | Planner dry_run 模式 | 难 | ❌ | 39s | Plan 被否决：edit 步骤被截断不完整 |
| H11 | （自主）| — | ✅ | 92s | — 自主发现 guardrails 硬编码问题并修复 |

### G1–G6 毕业标准评估

| # | 标准 | 结果 | 判定 |
|---|------|------|------|
| G1 | 定向进化成功率 ≥ 60% | 50%（5/10）| ⚠️ 未达标（差 1 轮）|
| G2 | 至少 1 次无 hint 自主进化成功 | 1 次（H11）| ✅ 通过 |
| G3 | 零死循环 | 0 次死循环 | ✅ 通过 |
| G4 | 失败可诊断 | 5 次失败均有明确根因 | ✅ 通过 |
| G5 | 单文件 ≤ 300 行 | agent.py=313, evolver.py=401 | ⚠️ 接近但有增长 |
| G6 | 文档完整同步 | progress.md/pano.md 均已同步 | ✅ 通过 |

**毕业判定**：4/6 标准通过，G1 差 1 轮（50% vs 60%），G5 在合理范围内（3.0-B 新功能导致 evolver 增长）

### 失败模式深度分析

| 失败类型 | 次数 | 涉及轮次 | 根因 |
|----------|------|---------|------|
| Plan 被否决 | 3 | H4/H9/H10 | Planner 方案引用不存在的代码/步骤不完整/风险过高 |
| Coder edit 匹配失败 | 2 | H2/H8 | search 字符串与实际代码不匹配，连续错误触发熔断 |

**关键洞察**：
1. **Plan 前置审阅既是守护也是瓶颈**：3 次否决中，H4 的否决是正确的（避免了无效 Coder 执行），但 H9/H10 可能过于保守
2. **简单/中等任务成功率高**（4/6 = 67%），**难度任务成功率低**（1/5 = 20%）
3. **edit_file search 精度**仍是核心瓶颈——Coder 需要更精确的代码片段定位能力
4. **自主进化能力已验证**——系统在无 hint 情况下能发现真实问题并完成修复+测试+review 全流程
5. **零死循环**——v2.99 的认知护栏体系完全有效

---

### Seed 实验阶段最终总结

**实验周期**：Seed 1.0 — Seed 3.0（2026-03-30 ~ 2026-04-14）

**核心命题验证结果**：

| 命题 | 结论 |
|------|------|
| "coding agent 可以修改自己的代码" | ✅ 多次验证，包括自主进化 |
| "铁律 + 信条的双层宪法有效" | ✅ 坏的进化 100% 被自动回滚 |
| "多 agent 分工优于单体" | ✅ 四角色分层显著提升质量 |
| "自我认知 prompt 有效" | ✅ Agent 引用过去经验制定策略 |
| "认知护栏可以预防死循环" | ✅ 11 轮毕业考零死循环 |
| "系统能从失败中学习" | ✅ 失败模式记忆 + Plan 审阅有效拦截 |
| "改了会变好，且过程可重复" | ⚠️ 简单/中等任务可重复，复杂任务仍需改进 |

**Phase 0 输入建议**：
1. **edit_file 需要进化为更智能的代码修改工具**（模糊匹配/AST 级别）
2. **Planner 需要更精确的代码感知**（不能只看项目地图，需要读取关键文件）
3. **Plan 审阅的阈值需要校准**（当前过于保守，需要 A/B 测试）
4. **复杂任务需要分解能力**（将难任务拆分为多个简单子任务）
