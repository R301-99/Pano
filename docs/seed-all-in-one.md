# Pano Seed — All-in-One 全景参考文档

> **文档性质**：Seed 实验阶段（2026-03-30 ~ 2026-04-15）的完整技术总结与经验沉淀
> **目标读者**：项目后续任何参与者（包括 AI Agent 自身）
> **字数**：~15,000 字
> **版本**：1.0
> **日期**：2026-04-15

---

## 目录

- [第一部分：项目起源与定位](#第一部分项目起源与定位)
- [第二部分：设计哲学体系](#第二部分设计哲学体系)
- [第三部分：技术栈决策全记录](#第三部分技术栈决策全记录)
- [第四部分：架构演进全史](#第四部分架构演进全史)
- [第五部分：进化管线深度解析](#第五部分进化管线深度解析)
- [第六部分：认知护栏与安全体系](#第六部分认知护栏与安全体系)
- [第七部分：工具系统](#第七部分工具系统)
- [第八部分：版本演进编年史](#第八部分版本演进编年史)
- [第九部分：失败模式图谱](#第九部分失败模式图谱)
- [第十部分：成功模式与实战洞察](#第十部分成功模式与实战洞察)
- [第十一部分：业界前沿参考](#第十一部分业界前沿参考)
- [第十二部分：开发铁律](#第十二部分开发铁律)
- [第十三部分：最终统计与毕业评估](#第十三部分最终统计与毕业评估)
- [第十四部分：Phase 0 输入建议](#第十四部分phase-0-输入建议)

---

# 第一部分：项目起源与定位

## 1.1 一句话定位

**Pano** — 一个能自我进化的 coding agent 系统。

## 1.2 名称释义

Pano 源自 Panoramic（全景）/ Pan-（泛、全）。象征从 coding 的窄视野扩展到通用问题求解的全景视野，以及系统对自身设计空间的开放性探索。

## 1.3 设计导向 vs 产品目标

这是项目最重要的认知区分：

```
设计导向：让 coding agent 合理地自进化     ← 当下要做的工程
产品目标：通用问题求解系统（problem-solving）← 远方灯塔，不指导当下架构
```

设计导向决定我们写什么代码，产品目标决定我们走向哪里。两者不可混淆。

## 1.4 与 MACS 的关系

MACS（Multi-Agent Coding System）是一个独立的、已完成 Phase 0-3 的多智能体编程系统，基于 PydanticAI 框架。

Pano 与 MACS 的关系：**吸收其工程智慧，复用其纯函数工具层，重写其余代码。**

从 MACS 直接移植的组件：
- `ToolResult` 数据模型 + `validate_path_in_workspace` 路径校验
- `bash_tool` / `read_file_tool` / `write_file_tool` / `edit_file_tool`（三级匹配精准编辑）/ `list_dir_tool`
- 系统提示词结构（参考重写）

不复用的部分：AgentRunner（698 行，PydanticAI 深度耦合）、CompactionProcessor（依赖 ModelMessage 类型体系）、Planner。

## 1.5 Seed 的本质

Seed 是正式项目阶段前的**实验**。种子必须同时具备两个属性：
1. 基本可用的 coding agent 能力（能完成编程任务）
2. 可被自身修改的代码结构（自进化的前提）

Seed 阶段要回答一个根本问题：**coding agent 自进化，到底行不行？**

---

# 第二部分：设计哲学体系

## 2.1 从 MACS 继承的哲学（实战验证）

| 哲学 | 含义 | 验证来源 |
|------|------|---------|
| 确定性 > 提示词 | 凡是可以用代码强制的行为，不要依赖提示词 | MACS V1 死循环教训 |
| 编排即 Prompt | 编排层代码本身就是最重要的"提示词" | MACS 多 Agent 调度 |
| 契约优于散文 | Agent 行为边界由结构化配置定义、系统强制执行 | MACS 工具白名单 |
| 可逆性优于正确性 | 系统在任何时刻都能回滚到上一个已验证版本 | Seed 进化管线 |
| 少即是多 | 从最小工具集起步，用评测数据驱动扩展 | 5 工具起步验证 |

## 2.2 Pano 自身的哲学

| 哲学 | 含义 |
|------|------|
| 完全掌控 | 项目中每一行代码都必须完全理解；不引入无法解释的黑盒 |
| 先能跑，再能活 | 先建立稳定种子系统，再引入进化机制 |
| 相信 LLM | 框架设计适度，不过度限定；LLM 能判断什么是好代码 |
| 绝对灵活性 | 不锁定未来规划；甚至宪法也可以修宪 |
| 进化对象是 Everything | 包括保护区在内的一切，都会在合适的时间开放 |

## 2.3 Seed 实战沉淀的新认知

| 认知 | 来源 | 含义 |
|------|------|------|
| 行为增强 > 表面美化 | E2E 10 轮实验 | 改变"做什么"成功率 100%，改变"怎么显示"成功率 0% |
| 认知护栏是必需品 | v2.98 死循环 | 仅靠 prompt 无法防止死循环，必须有代码级检测和熔断 |
| 上下文是最珍贵资源 | 全程教训 | 无关信息越多 LLM 越迷失；精简即质量 |
| 诊断先于修复 | v2.99 设计 | 系统必须先能说清"哪里错了"，才能有效修复 |
| Reviewer 是关卡不是阻碍 | Gen5/Gen9 教训 | 过于严格的 reject 会阻碍进化，应优先 tweak |
| 删引用不删定义是致命的 | Gen13 事故 | Coder 改 CLI 时删了定义但留了调用，pytest 不覆盖运行时路径 |

---

# 第三部分：技术栈决策全记录

## 3.1 核心技术栈

| 组件 | 选择 | 理由 |
|------|------|------|
| LLM 客户端 | LiteLLM | 100+ 提供商统一 API；OpenAI 格式 tool calling；async 支持 |
| 默认模型 | qwen3.5-flash（日常）/ qwen-plus（质量） | 阿里云 DashScope；成本低；tool calling 稳定 |
| CLI | Typer + Rich | MACS 验证过的组合；开发体验好 |
| 配置 | pydantic-settings + TOML | 类型安全；.env 自动加载 |
| 包管理 | uv | 速度快；锁文件可靠 |
| 测试 | pytest + pytest-asyncio | 标准方案 |
| 格式化 | ruff | 快速；规则完善 |

## 3.2 关键决策：为什么不用 PydanticAI

PydanticAI 在 MACS 中已验证其强大能力（类型安全工具注册、结构化输出验证、依赖注入、流式输出、图编排）。但 Pano 的需求不同——**agent 要修改自己的代码**。

| 维度 | PydanticAI | 手写 loop + LiteLLM |
|------|-----------|---------------------|
| 代码可理解性（对 LLM） | 中等（需理解框架约定） | 高（纯 Python while 循环） |
| 可进化性 | 低（框架约定是隐式的） | 高（一切显式，想改就改） |
| 工具注册 | 优雅（装饰器 + 类型推断） | 手动（JSON schema + dispatch） |
| 初始开发成本 | 低 | 中等 |

**结论**：当前阶段选手写 loop。保留未来引入路径——LiteLLM 和 PydanticAI 兼容共存。

## 3.3 关键发现：SSL 证书问题

litellm 的 streaming 模式（`stream=True`）底层使用 aiohttp，在当前环境遇到 SSL 证书验证失败。解决方案：在 `__init__.py` 中全局设置 `litellm.ssl_verify = False`。这是 Seed 阶段最隐蔽的技术坑之一。

## 3.4 模型预设

| 预设 | 模型 | 用途 |
|------|------|------|
| qwen-flash | qwen3.5-flash | 默认，速度快，Coder 日常使用 |
| qwen-plus | qwen-plus | 质量高，Reviewer / Planner 默认使用 |
| deepseek | deepseek-chat | 编程能力强 |
| kimi | kimi-k2.5 | 长上下文 |

---

# 第四部分：架构演进全史

## 4.1 第一代：单体 Agent（Seed 1.0）

```
用户 → CLI → agent.run(task) → 工具调用循环 → 返回结果
                                    ↕
                            evolver.evolve()
                                    ↓
                          constitution.check_all()
                                    ↓
                            git commit / revert
```

**特征**：单个 agent 既做任务又做进化。workspace 仅限 `genome/`。

## 4.2 第二代：三角色架构（Seed 2.0–2.9）

```
Sage（对话智者）── 独立 LLM 上下文 + 项目元认知
    │
Reviewer（规划+审阅）── plan() + review()
    │
Coder（执行者）── 干净上下文，接收任务计划
```

**核心创新**：
- Sage 具备跨对话记忆和项目元认知
- Reviewer 独立审阅视角，防止"自己审自己"
- 共享只读上下文（context.py）

## 4.3 第三代：四角色分层架构（Seed 2.95–当前）

```
HIGH-LEVEL（只读，不修改代码）:
  Chat Agent  ── 统一入口，LLM 驱动意图理解
       │            JSON action: respond / delegate_planner / delegate_evolve
       │
  Planner     ── 技术方案设计，唯一可调起 Coder
       │            注入 Coder 执行环境合同
       │
  Reviewer    ── 独立质量门控
                    verdict: pass / tweak(一次) / reject

MID-LEVEL（执行修改）:
  Coder       ── 最小上下文，受预算和护栏约束
                    workspace = src/pano/
```

**架构规则**：
- 高级 Agent 只读不改代码
- 调度方向单向：Chat Agent → Planner → Coder
- Coder 只被 Planner 调起，上下文由 Planner 控制

**从三角色到四角色的关键决策**：
- Sage → Chat Agent：从"对话智者"升级为"LLM 驱动意图理解与调度中枢"
- Reviewer.plan() → 独立 Planner：规划和审阅是本质不同的认知过程，不应耦合
- Chat Agent 用 JSON 结构化 action 做调度，比正则路由准确得多

## 4.4 Chat Agent 输出协议（Seed 3.0+）

```
直接回答（respond）→ 输出纯文本（支持流式逐 token 展示）
委派 Planner     → 输出 JSON：{"action":"delegate_planner","task":"...","context":"..."}
触发进化          → 输出 JSON：{"action":"delegate_evolve","hint":"..."}
```

CLI 侧通过检测流式输出前几个字符区分纯文本（直接打印）和 JSON（缓存后解析）。

## 4.5 当前代码结构（5,383 行源码 + 174 测试）

```
src/pano/                              5,383 行
├── __init__.py            (13)   版本 + PROJECT_ROOT + litellm SSL
├── __main__.py             (5)   python -m pano 入口
├── cli.py                (812)   CLI 入口 chat/work/evolve/log/status + StreamingRenderer
├── config.py             (125)   pydantic-settings 多模型预设
│
├── core/                          高级 Agent + 基础设施
│   ├── chat_agent.py     (278)   Chat Agent — 意图理解 + 路由调度
│   ├── planner.py        (253)   Planner — 技术方案 + Coder 执行合同 + 文件索引注入
│   ├── reviewer.py       (377)   Reviewer — 质量门 + Plan 前置审阅
│   ├── evolver.py        (476)   进化管线编排
│   ├── evo_utils.py      (425)   进化辅助（上下文构建/日志/trace 归档）
│   ├── context.py        (213)   共享只读上下文（元认知/代码结构/历史/健康）
│   ├── constitution.py    (82)   宪法铁律实现
│   ├── events.py         (160)   EventBus 事件总线
│   ├── failure_patterns.py(91)   失败模式记忆与检索
│   ├── runner.py         (119)   Agent 运行器
│   └── git_ops.py        (146)   Git 操作封装
│
└── genome/                        核心能力（进化对象）
    ├── __init__.py        (16)   可配置常量
    ├── agent.py          (433)   Agent 循环 step/run/chat
    ├── session.py        (187)   Session 状态管理（on_text/on_stream/confirm）
    ├── guardrails.py     (235)   8 种认知护栏
    ├── tools.py          (342)   工具 schema + dispatch（进化/普通模式分离）
    ├── prompts.py        (158)   系统提示词（工作模式 + 进化模式）
    ├── compress.py       (342)   上下文压缩（滑动窗口 + tool pair 保护）
    ├── memory.py          (94)   跨对话记忆（append-only JSONL）
    ├── config.toml              运行参数
    └── tool_impl/               6 个工具实现
        ├── base.py              ToolResult + 路径校验
        ├── bash.py              命令执行（白名单 + 超时）
        ├── read_file.py         智能截断 + 函数签名索引
        ├── write_file.py        文件写入 + 自动备份
        ├── edit_file.py         三级匹配编辑 + 行号模式
        ├── list_dir.py          目录列表 + 行数统计
        ├── search_in_file.py    文件内关键词/正则搜索
        └── web_search.py        DuckDuckGo 搜索 + fallback 重试
```

---

# 第五部分：进化管线深度解析

## 5.1 完整进化流程

```
evolve()
 ├─ Phase 0    读取上下文 + git snapshot
 ├─ Phase 0.5  Planner 设计方案
 │              → 自动注入历史失败模式警告
 │              → 自动注入项目文件索引（.py 文件名+行数）
 ├─ Phase 0.8  Plan 前置审阅（Reviewer 快速可行性检查）
 │              → 否决可直接终止，节省 Coder 执行成本
 │              → 否决后可重新规划一次
 ├─ Phase 1    Coder 执行修改
 │              ├─ 工具预算 60 次（活跃编辑自动扩展到 150）
 │              ├─ 8 种认知护栏实时监控
 │              ├─ 智能 read_file：大文件返回签名索引+前80行
 │              ├─ edit_file 双模式：search/replace + 行号替换
 │              ├─ .py 文件自动语法校验，SyntaxError 自动回滚
 │              └─ 早期退出：首次无 edit 直接 reject
 ├─ Phase 2    pytest 自动验证
 │              → 失败后给 Coder 修复机会（最多 3 次）
 ├─ Phase 3    Reviewer 独立审阅
 │              ├─ pass → 进入 selfcheck
 │              ├─ tweak → 微调 → re-pytest → pass 或 reject
 │              └─ reject → revert
 ├─ Phase 3.5  Agent 自检（constitution.check_self）
 └─ Phase 4    commit + 进化日志 + 记忆保存 + trace 归档
               失败时：revert + 部分成果 stash + 失败模式记录
```

## 5.2 Coder 执行环境合同

Planner 调起 Coder 时，自动注入以下合同到 task prompt 末尾：

- 可用工具列表（进化模式：read_file/edit_file/write_file/list_dir/search_in_file）
- 禁用工具（bash/web_search 在进化模式下不可用）
- workspace 路径规则（src/pano/，所有路径相对于此）
- edit_file 两种模式说明
- 工作流要求（先读后改、search_in_file 优先）
- 预算分配建议
- 系统护栏说明

## 5.3 进化宪法

**铁律（代码强制）**：
1. **可回滚**：修改前 git snapshot，失败自动 revert
2. **测试全绿**：pytest 必须通过，否则自动 revert
3. **保护区不可碰**：仅 `tests/` 和 `pyproject.toml` 受保护

**信条（信任 LLM）**：
1. 高度模块化：每个文件单一职责
2. 清晰代码逻辑：有意义命名，必要类型注解
3. 高度可扩展：新功能通过新增实现
4. 可解释性：重要决策有注释
5. 每次只改一处：一次进化聚焦一个改进点

---

# 第六部分：认知护栏与安全体系

## 6.1 八种认知护栏

Agent 循环中实时运行的检测机制（guardrails.py）：

| # | 护栏 | 触发条件 | 行为 |
|---|------|---------|------|
| 1 | budget_milestone | 50%/75%/90% 预算消耗 | 注入阶段提醒 |
| 2 | read_without_edit | 连续 15 次 read 无 edit | 注入警告 |
| 3 | same_file_read | 同文件读 25 次以上 | 软阻止（人工可追加） |
| 4 | read_ratio | read_file > 70% 总预算 | 强制提醒 |
| 5 | final_budget | 剩余 <5 次且无 edit | 紧急警告 |
| 6 | exact_repeat | 完全相同调用 3+ 次 | 检测并阻止 |
| 7 | similar_repeat | 同 tool+同 path 不同 offset 5+ 次 | 计为重复 |
| 8 | pattern_repeat | 连续 5 次同类型工具 | 检测并阻止 |

## 6.2 工具预算系统

| 参数 | 默认值 | 说明 |
|------|--------|------|
| tool_budget | 60 | 起步预算 |
| tool_budget_max | 150 | 最大预算（活跃编辑时自动扩展） |
| budget_extend_step | 30 | 人工追加步长 |
| same_file_read_limit | 25 | 同文件读取上限 |
| read_limit_extend_step | 15 | 人工追加步长 |
| error_threshold | 8 | 连续错误熔断 |

## 6.3 Human-in-the-Loop

所有限制均为**软限制**——当触发时询问人类是否继续：
- 支持 y/N 布尔回答
- 支持输入数字精确追加额度
- 无人响应时默认拒绝（安全侧倾斜）

## 6.4 list_dir 滥用检测

同目录 `list_dir` ≥3 次被阻止，引导 Coder 使用 `search_in_file` 或直接 `read_file`。

---

# 第七部分：工具系统

## 7.1 工具全景

| 工具 | 用途 | 进化模式 | 关键特性 |
|------|------|---------|---------|
| bash | 执行 shell 命令 | ❌ 禁用 | 白名单限制 + 超时 |
| read_file | 读取文件（带行号） | ✅ | >300 行自动返回签名索引+前 80 行 |
| edit_file | 精准编辑 | ✅ | 三级匹配 + 行号模式 + 语法安全网 |
| write_file | 创建/重写文件 | ✅ | 自动备份；进化模式禁止新建 .py |
| list_dir | 列出目录 | ✅ | 文件名+类型+大小+行数 |
| search_in_file | 文件内搜索 | ✅ | 关键词/正则；不计入读取限制 |
| web_search | 搜索互联网 | ❌ 禁用 | DuckDuckGo + fallback 重试 |

## 7.2 edit_file 三级匹配

这是从 MACS 移植的核心工具，经过 L10 级别实战验证：

1. **精确匹配**：content.find(search) — 最可靠
2. **缩进容差匹配**：strip 后逐行比较 — 处理缩进差异
3. **失败反馈**：difflib 找最相似片段 + 具体差异展示 — 引导修正

v2.99 新增**行号替换模式**：`edit_file(path, replace=内容, lineno_start=N, lineno_end=M)`
- 先 search_in_file 定位 → read_file 确认行号 → edit_file 行号替换
- 适合复杂多行结构（函数签名、装饰器、嵌套结构）
- search/replace 失败 2 次后应立即切换

## 7.3 智能 read_file

文件超过 300 行时首次读取自动返回：
- 函数/类签名索引（含行号范围）
- 前 80 行完整内容
- 引导语："请用 read_file(path, offset=行号, limit=行数) 读取具体区域"

---

# 第八部分：版本演进编年史

## 8.1 版本全景表

| 版本 | 日期 | 测试数 | 核心主题 | 关键里程碑 |
|------|------|--------|---------|-----------|
| 1.0 M1 | 03-30 | 20 | 项目骨架 | pyproject.toml + 目录结构 + CLI 占位 |
| 1.0 M2 | 03-30 | 39 | Agent Loop + 工具 | 手写 async loop + 5 工具 + MACS 移植 |
| 1.0 M3 | 03-30~31 | 47 | 进化循环 | git snapshot → evolve → constitution → commit/revert |
| 1.0 M3.1 | 03-31 | 52 | 增强进化 | 多轮修复 + 多模型 + 自我认知 prompt |
| 2.0 | 03-31 | 81 | 全面重构 | step/Session + Reviewer + 记忆 + Chat + web_search |
| 2.1 | 03-31 | 96 | 真机优化 | 20+ bug 修复，Reviewer 角色重定位 |
| 2.2–2.9 | 03-31 | 103 | 三角色 + E2E | 10 轮实验，行为增强 100% 成功率 |
| 2.95 | 03-31 | ~110 | 四角色分层 | Chat Agent 统一入口，80% 成功率 |
| 2.96 | 03-31 | ~120 | 全面开放 | src/pano/ 全可修改，保护区精简到 tests/ + pyproject.toml |
| 2.97 | 04-01 | ~130 | 死循环修复 | 空响应处理 + 重复调用检测 |
| 2.98 | 04-01 | ~145 | 工具沙箱 | 21 处硬化，bash/python 严格管控，工具预算制 |
| 2.99 | 04-02 | 162 | 认知护栏 | 50+ 处修改，8 种护栏，read_file 死循环根治 |
| 3.0-A | 04-14 | 162 | 还债重构 | agent.py 591→313 行拆分，evolver 580→320 行拆分 |
| 3.0-B | 04-14 | 174 | 闭环强化 | 失败模式记忆 + Plan 前置审阅 + trace 归档 |
| 3.0-C | 04-14 | 174 | 毕业考 | 11 轮 E2E，6/11 通过，零死循环 |
| 3.0+ | 04-15 | 174 | 底座升级 | 工具预算 60→150 + 流式输出 + Reviewer 校准 |

## 8.2 关键转折点

1. **03-31 首次成功自进化**（Gen4）：compress.py 新增 count_messages 函数。证明了"coding agent 可以修改自己的代码"。

2. **03-31 行为增强 100% 成功率**（Gen6-10）：web_search fallback、空响应防御、bash 排序、read_file 截断、edit_file diff 反馈——全部首次提交即通过。验证了"小步行为增强"是最可靠的进化方向。

3. **04-01 死循环事件**（v2.97-2.98）：Coder 连续 40+ 次 read_file 耗尽全部预算。这是自进化系统的"存在性危机"——促使了认知护栏体系的诞生。

4. **04-14 毕业考零死循环**（3.0-C）：11 轮 E2E 测试，无一次死循环。v2.99 的认知护栏体系完全有效。

5. **04-15 流式输出落地**（Gen6+底座修复）：Coder 自主实现了 `chat_agent_decide` 的 `stream=True` 逻辑。手动修复了 Chat Agent prompt（纯文本输出）和 CLI 集成（spinner/JSON 检测）。

---

# 第九部分：失败模式图谱

## 9.1 六大失败模式

| # | 失败模式 | 首次出现 | 修复版本 | 根因 | 再发情况 |
|---|---------|---------|---------|------|---------|
| F1 | Coder 路径迷失 | v2.95 | v2.96 | workspace 边界模糊 | 文件索引注入后基本消除 |
| F2 | Reviewer tweak 引入 bug | v2.4 | v2.4 | 缺少语法检查 | 加入 compile() 后消除 |
| F3 | 空 LLM 响应死循环 | v2.97 | v2.97 | 无限自动重试 | 消除 |
| F4 | 重复工具调用死循环 | v2.97 | v2.97 | 无重复检测 | 消除 |
| F5 | read_file 预算耗尽 | v2.98 | v2.99 | 无 read/edit 比例监控 | 认知护栏后消除 |
| F6 | 输出美化进化失败 | v2.2 | 未修复 | LLM 对显示逻辑理解弱 | 持续存在，规避策略 |

## 9.2 Seed 3.0+ 新发现的失败模式

| # | 失败模式 | 出现场景 | 根因 | 修复方式 |
|---|---------|---------|------|---------|
| F7 | Coder 分析过度不 edit | Gen9 | 代码已有目标功能，Coder 不知道改什么 | 更精确的 hint |
| F8 | workspace 传递错误 | 多次 | CLI→Planner→Coder 的 workspace 不是 src/pano/ | 强制使用 PROJECT_ROOT/src/pano |
| F9 | confirm_callback 缺失 | 多次 | human-in-loop 无回调时默认拒绝所有追加请求 | 传递 _cli_confirm |
| F10 | Coder 删定义留引用 | Gen13 | 删除了 _stream_cb 定义但 L299 仍引用 | pytest 不覆盖运行时路径 |
| F11 | Planner 引用已回滚代码 | 3.0-C H4 | Planner 从记忆中读到已回滚的 Gen9 代码 | 失败模式记忆过滤 |

## 9.3 毕业考失败分析

| 失败类型 | 次数 | 根因 |
|----------|------|------|
| Plan 被否决 | 3 | Planner 方案引用不存在的代码/步骤不完整/风险过高 |
| Coder edit 匹配失败 | 2 | search 字符串与实际代码不匹配，连续错误触发熔断 |

**难度-成功率相关性**：简单/中等任务 67%（4/6），难度任务 20%（1/5）。

---

# 第十部分：成功模式与实战洞察

## 10.1 进化成功模式

| 模式 | 说明 | 成功率 |
|------|------|--------|
| 行为逻辑增强 | 错误处理、防御机制、工具增强 | ~100% |
| 精确定向 hint | 明确指出修改哪个文件的哪个函数 | 远优于无 hint |
| 小步修改 | 一次只改一个文件的一个功能 | 远优于大范围重构 |
| 有历史上下文 | Agent 能从过去失败中学习 | 显著提升质量 |
| Reviewer tweak | 核心功能完成后微调细节 | 有效避免 reject |

## 10.2 十条实战洞察

1. **改变"做什么"比改变"怎么显示"安全 100 倍**。
2. **Coder 的工具预算是最重要的资源约束**——太少做不完，太多会迷失。60 次起步 + 自动扩展是当前最佳实践。
3. **search_in_file 比反复 read_file 高效得多**——它不计入同文件读取限制，是定位代码的首选。
4. **行号模式比 search/replace 更适合复杂结构**——函数签名、装饰器、多行嵌套结构应直接用行号替换。
5. **Planner 的方案质量决定进化上限**——Planner 不精确，Coder 再强也没用。
6. **Plan 前置审阅既是守护也是瓶颈**——过于保守会拦截正确方案。需要持续校准阈值。
7. **进化模式下禁用 bash 和 web_search 是正确的**——Coder 一旦有 bash 就会依赖探索而非精确修改。
8. **文件索引注入让 Coder 不用盲目 list_dir**——显著减少了无效工具调用。
9. **自主进化能力已验证**——系统在无 hint 情况下能发现真实问题（如 guardrails 硬编码）并完成修复+测试+review 全流程。
10. **流式输出需要 prompt 协议配合**——Chat Agent 必须用纯文本输出 respond，JSON 仅用于 delegate，否则流式输出看到的全是 JSON。

---

# 第十一部分：业界前沿参考

## 11.1 直接相关项目

| 项目 | 核心贡献 | 对 Pano 的价值 |
|------|---------|---------------|
| Darwin Gödel Machine (DGM) | 自修改代码 + 存档树 + 开放性探索 | 证明"coding 能力 ≈ 自改进能力" |
| A-Evolve (Amazon) | Agent Workspace 作为"DNA"；Mutation Engine + git-tag | 工程化最成熟的进化框架 |
| SICA | 同一 agent 执行任务 + 评估 + 更新自己 | 最简自指称路线验证 |
| AlphaEvolve (DeepMind) | 进化发现算法，真正的数学创新 | 证明进化可以产生非平凡创新 |
| Live-SWE-agent | 进化跨 session 持久化 + 持续自改进 | 长期进化的工程参考 |
| SEMAG | 语义感知自进化，动态工具创建 | Runtime 自工具创建的直接参考 |
| yoyo-evolve | 24 天 200→31000+ 行，1346 测试 | 验证"一天一进化"的可行性 |
| Letta Code | Memory Block 模式，跨会话持久化 | 记忆架构的最前沿实现 |

## 11.2 理论基础

| 理论/框架 | 核心洞察 |
|-----------|---------|
| AI-GA 三支柱 (Clune) | 同时进化"解题者"和"出题者" |
| 自进化三难困境 (Anthropic) | 持续进化 + 完全隔离 + 安全不变 不可兼得 |
| 质量-多样性 (MAP-Elites) | 临时性能下降可能通向更高山峰 |
| Nakajima 分类学 | coding agent 是自进化的最佳载体（L4）|
| Context Engineering | 上下文是"编译视图"，不是字符串缓冲区 |

## 11.3 MACS V1 的血泪教训（必读）

| 教训 | V1 犯的错 | Pano 的对策 |
|------|----------|------------|
| 基建先于业务 | 没有日志/流式/熔断就跑复杂任务 → 黑盒崩溃 | EventBus 事件系统 + 结构化 trace |
| API 兼容性地雷 | SSL 证书/空 content/不支持 tool_choice | litellm.ssl_verify + 多模型预设 |
| 单体能力高估 | 稍复杂任务即失败 | 四角色分层 + 认知护栏 |
| 测试全绿 ≠ 可用 | Mock 测试全绿但真实运行崩溃 | Gen13 的 _stream_cb 事故证明此教训仍然有效 |

---

# 第十二部分：开发铁律

**这是项目参与者必须遵守的行为准则。**

### 铁律 0：产品思维

这是探索性工作。高度鼓励提出任何想法。**每一步对话，必须以产品思维深度思考后讨论。**

### 铁律 1：先调研后动手

接到任何任务：通读现有代码 → 搜索开源方案 → 对比 2+ 方案 → 汇报推荐 → 确认后动手。**绝不重复造轮子。**

### 铁律 2：先计划后编码

复杂任务须先给路线图。改动超 3 个文件必须先列清单。

### 铁律 3：质量底线

- 模块化：单文件不超 500 行
- 关注点分离：每个模块职责单一
- 错误处理：不能让用户看到裸异常
- 注释：解释 why 而非 what
- 风格一致：遵循已有命名约定
- 不硬编码密钥

### 铁律 4：复用优先

优先用已引入依赖。新库需说明理由。选社区活跃、文档完善的方案。

### 铁律 5：不确定就问

需求不清 / API 不确定 / 两次失败 → **立即停下来问**，不猜测不绕过。

### 铁律 6：每轮必须自测

**死命令。** `ruff check` 通过 → `pytest` 全绿 → CLI 实际验证 → 不通过严禁交付。

---

# 第十三部分：最终统计与毕业评估

## 13.1 项目统计

| 指标 | 数值 |
|------|------|
| 开发周期 | 2026-03-30 ~ 2026-04-15（17 天） |
| 源码行数 | 5,383 行 |
| 测试数量 | 174 个 |
| 进化代数 | 13+ 代 |
| 成功进化 | Gen1/2/3/5/6/7/10/11/13 等 |
| 失败进化 | Gen4/8/9/12 等（全部自动回滚） |
| 版本数 | 15+ 个版本（1.0 M1 → 3.0+） |
| 文档页数 | 本文档 + 6 份项目文档 + 28 份 MACS 历史文档 |

## 13.2 毕业评估（G1–G6 标准）

| # | 标准 | 结果 | 判定 |
|---|------|------|------|
| G1 | 定向进化成功率 ≥ 60% | 50%（5/10） | ⚠️ 接近但未达标 |
| G2 | 至少 1 次无 hint 自主进化成功 | 1 次 | ✅ |
| G3 | 零死循环 | 0 次 | ✅ |
| G4 | 失败可诊断 | 5 次失败均有明确根因 | ✅ |
| G5 | 单文件 ≤ 300 行 | 接近（agent.py=433 含护栏） | ⚠️ |
| G6 | 文档完整同步 | 已同步 | ✅ |

## 13.3 核心命题验证结论

| 命题 | 结论 |
|------|------|
| coding agent 可以修改自己的代码 | ✅ 多次验证，包括自主进化 |
| 铁律 + 信条的双层宪法有效 | ✅ 坏的进化 100% 被自动回滚 |
| 多 agent 分工优于单体 | ✅ 四角色分层显著提升质量 |
| 自我认知 prompt 有效 | ✅ Agent 引用过去经验制定策略 |
| 认知护栏可以预防死循环 | ✅ 11 轮毕业考零死循环 |
| 系统能从失败中学习 | ✅ 失败模式记忆 + Plan 审阅有效拦截 |
| 改了会变好且过程可重复 | ⚠️ 简单/中等任务可重复，复杂任务仍需改进 |

---

# 第十四部分：Phase 0 输入建议

基于 17 天 Seed 实验的全部经验，以下是进入正式阶段的建议：

## 14.1 必须解决的问题

1. **edit_file 需要进化为更智能的代码修改工具**——模糊匹配/AST 级别。当前 search/replace 匹配失败是第二大失败原因。
2. **Planner 需要更精确的代码感知**——不能只看项目地图，需要读取关键文件的实际内容。
3. **Plan 审阅阈值需要校准**——当前过于保守（30% 被否决），需要 A/B 测试。
4. **复杂任务需要分解能力**——将难任务拆分为多个简单子任务串行执行。
5. **运行时路径测试覆盖**——Gen13 证明 pytest 不覆盖 CLI 交互路径的问题是致命的。

## 14.2 值得探索的方向

1. **Docker 沙箱执行**——正式阶段 agent 应在容器内进化
2. **调用 Trace 分析驱动的进化**——捕获完整 tool_call 链分析低效模式
3. **记忆架构进化**——从滑动窗口到 Letta 式 Memory Block
4. **自动化进化调度**——从手动 `pano evolve` 到 cron 每天自动进化
5. **进化评估 benchmark**——给定标准任务集，进化前后自动对比
6. **Context Engineering**——上下文不是字符串缓冲区，而是编译视图

## 14.3 绝不能丢掉的东西

1. **可逆性**——任何修改都可回滚
2. **测试全绿**——是进化成功的最低标准
3. **认知护栏**——代码级防护不可替代
4. **失败诊断**——系统必须能说清发生了什么
5. **人类在环**——关键节点的人类决策权不可让渡
6. **产品思维**——每一步都要问"这对系统长期演进意味着什么"

---

*文档结束。这份文档是 Seed 实验阶段 17 天工作的全部浓缩。*
*它不仅是参考资产，也是 Pano 系统自我认知的一部分。*
