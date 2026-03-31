
# EvoCore 项目全景文档

> **文档性质**：项目完整上下文移交文档
> **目的**：将所有架构讨论、设计决策、技术选型、风险评估完整传递给新的开发环境
> **日期**：2026-03-30

---

## 第一章：项目起源与核心洞察

### 1.1 起点

本项目源于一个核心洞察：**Coding Agent 有潜力成为通用问题求解系统（General Problem Solver）。**

原因在于：代码不仅是构建软件的工具，更是"可执行的逻辑"。当 LLM 具备了编写、运行、调试代码并从报错中学习的能力，它就从一个"静态文本补全机"进化成了一个"具备计算世界干预能力的实体"。任何能被转化为代码的问题，它都有潜力解决。

基于这个洞察，项目进一步设想：**是否可以实现一个"自生长"的多 Agent 系统？** 即在初期构建一个可被 Agent 编辑的框架，使其具备自我优化和持续演进的能力。

### 1.2 理论基础：Agent 进化的四个阶段

我们将业界现有项目按进化程度分为四个阶段，EvoCore 的目标是达到第四阶段：

**阶段一：工具使用者（Tool Users）**
- 人类预写 N 个 API，Agent 通过函数调用使用
- 代表：早期 LangChain, AutoGen
- 局限：遇到未预设的问题直接失败，无生长能力

**阶段二：工具创造者（Tool Makers）**
- 不给 Agent 具体 API，给它 Python 解释器（代码沙盒）
- Agent 遇到问题现场写代码，运行，看报错，修改，直到跑通
- 代表：OpenHands (原 OpenDevin)、SWE-agent、Aider
- 突破：能解决未知问题。但"失忆"——每次从头来

**阶段三：经验积累者（Skill Accumulators）**
- Agent 写出好用的工具代码后，总结归纳存入"技能库"，下次复用
- 代表：Voyager（Minecraft Agent，不断写 JS 控制游戏小人，学会挖矿后把 `mine_iron()` 存进技能库）、OpenSpace
- 突破："外挂式自生长"（工具库越来越大），但思考链路仍是人类写死的

**阶段四：架构自演进者（Framework Modifiers）—— EvoCore 的目标**
- 不仅工具库自己长，连 Agent 的编排逻辑、Prompt、反思机制、核心框架代码，都由 Agent 自己修改迭代
- 代表：ADAS（UBC/Vector Institute，Meta-Agent 写更好的 Agent 代码）、DGM/HGM（达尔文哥德尔机）、DSPy（自动优化 Prompt 流）
- 突破："内源性自生长"——系统在优化自己的 DNA

### 1.3 LLM 瓶颈的认知

我们明确认识到：**系统最终的能力天花板受限于 LLM。** 但这不是放弃的理由，原因有三：

1. 目前几乎所有 Agent 系统的瓶颈不是 LLM 不够聪明，而是框架没有把 LLM 已有的能力用到极致。自进化系统的意义恰恰在此——挖掘天花板下的巨大空间。
2. 当底层 LLM 升级时（如从 GPT-4o 换到未来更强的模型），系统积累的所有框架优化和技能库仍然生效，且 Meta-Agent 的自修改能力会因更强的模型而跃升。
3. 技能库是"凝固的智慧"——确定性代码不会犯 LLM 的随机性错误。

---

## 第二章：三个核心设计问题及其解答

在动手之前，我们深入讨论了三个决定项目成败的根本性问题。

### 2.1 如何判定一次进化是有意义的？

**核心机制：测试驱动进化（Test-Driven Evolution）**

维护一个"隔离且对 Agent 不可见的基准测试集"。进化规则：
- Agent 提出框架修改 → 系统用修改后的框架运行测试集
- **只有当新框架得分 ≥ 旧框架得分，且没有在旧框架曾经通过的测试上退步时，这次进化才被合并**

**多维度适应度函数：**
- 正确率（核心）
- Token 消耗 / 推理时间（奖励更高效的解法）
- 代码质量（可选，用 Pylint 等静态分析）

**对抗机制：**
- 设置 Evaluator Agent，根据最近的测试生成更难的变种任务
- 迫使系统朝"鲁棒性"和"泛化性"方向进化，而不是记住答案

**测试集结构：**
```
核心集 (60%):  固定的 50 个任务（判定不退步）
挑战集 (25%):  每周由 Adversary Agent 生成的新变种
混沌集 (15%):  跨领域任务（防止过度特化）
```

### 2.2 元框架的设计：不可变的骨骼是什么？

**核心洞察：必须严格区分"被进化的体细胞"和"控制进化的基因规则"。**

元框架绝对不能开放给 Agent 修改（否则它会为了通过测试直接把测试代码改成 `return True`）。

不可变元框架包含且仅包含四个模块：

**1. Sanctum（神圣隔离区 / 自动化测试台）**
- 拉起沙盒，注入测试任务，比对结果，打分
- 绝对规则：Agent 无权读取测试答案，无权修改打分脚本

**2. DNA Manager（Git 版本控制器）**
- 流程定死：Agent 提交 Patch → Git Checkout 新分支 → 跑测试 → 通过则 Merge / 失败则 Rollback
- 保证系统永远能兜底回到上一个可用版本

**3. Evo Loop（进化引擎主循环）**
- 固定流程：收集日志 → 唤醒 Meta-Agent 生成提案 → 唤醒 Coder-Agent 生成 diff → 交给 Sanctum 测试
- Agent 只能修改循环内部的"生成提案"和"生成 diff"逻辑，不能打断循环本身

**4. Sandbox（沙盒物理定律）**
- Docker 容器的网络限制、读写权限、API Key 限额、超时终止
- 由系统管理员写死，Agent 必须在这些法则内生长

### 2.3 个人项目的工程纪律

**成本控制：大小模型双轨制**
- 繁衍与修改框架（Meta-Agent 工作）：使用顶级模型
- 跑测试与执行任务（日常打工）：使用便宜模型或本地模型

**渐进式权限开放（极其重要）：**
```
Phase 1: 只允许 Agent 修改 prompts/（Prompt 文件）
Phase 2: 只允许向 skills/ 新增 .py 文件（外挂技能）
Phase 3: 允许修改 workflow.py（执行工作流代码）
```
绝不要一开始就给 Agent 完整的源码修改权限。

**强制 Patch 格式输出：**
Agent 以代码 diff 格式输出修改，而非重写整个文件。大幅降低把整个文件搞乱的概率。

**极强的可观测性：**
每一次进化提议、修改的 Diff、测试前后的分数，全部持久化到日志。必须能直观看到系统当前的世代数、通过率曲线。

**聚焦的切入领域：**
不做全能助理。初始领域选定为"数据处理与格式转换任务"（CSV 清洗、JSON 修复、PDF 提取等），因为：输入输出明确，易于构建自动化测试；难度梯度宽；已有 OpenSpace 的验证数据。

---

## 第三章：业界前沿参考项目

以下是与本项目设想直接相关的前沿研究和开源项目：

| 项目 | 核心贡献 | 对 EvoCore 的价值 |
|------|---------|------------------|
| **Darwin Gödel Machine (DGM)** — Sakana AI | 以 Coding Agent 初始化，自我分析弱点并重写代码，通过进化搜索在 SWE-bench 上从 20% 提升到 50% | 直接证明"自修改代码"路径可行 |
| **DGM-Hyperagents (DGM-H)** | 将 task agent 和 meta agent 集成到单个可编辑程序中 | 证明元进化（进化"进化机制"本身）可行 |
| **Huxley-Gödel Machine (HGM)** | 引入 clade-level metaproductivity，用谱系整体表现而非个体分数指导选择 | "评判谁值得进化"比"进化本身"更重要 |
| **ADAS (Meta Agent Search)** — UBC/Vector Institute | 搜索空间 + 搜索算法 + 评估函数三元框架，发现大幅超越手工设计的 Agent | 提供了完整的方法论范式 |
| **OpenSpace** — HKUDS | 自进化技能引擎，三种进化模式（FIX/DERIVED/CAPTURED），4.2× 性能提升 + 46% token 降低 | 最接近"外挂技能库自生长"的落地产品 |
| **EvoAgentX** | 开源框架，自动化构建/评估/进化 LLM Agent 工作流 | 可参考的工作流进化框架 |
| **OpenHands SDK** | 无状态、事件溯源、可组合的 Agent SDK | 成熟的 Coding Agent 底座参考 |
| **DSPy** — Stanford | 声明式框架，算法自动将 AI 程序编译为有效 prompt 和权重 | Prompt/工作流层面的自动优化思想 |
| **Voyager** — Nvidia/Caltech | Minecraft 中的终身学习 Agent：自动课程 + 可增长技能库 + 迭代反馈 | "技能库 + 自动课程"的原型验证 |

**关键 DGM 设计细节（直接参考）：**
- DGM 维护一个所有生成 Agent 的 archive（可视化为 Archive Tree），使系统能同时探索多条进化轨迹，发现"垫脚石"（暂时次优但能解锁未来突破的变体），以逃脱局部最优
- 选中的父代 Agent 分析自己的 benchmark 评估日志以识别弱点，该提案被框定为一个新的问题陈述让 Agent 在自身代码库上实现，从而生成"子代"Agent
- DGM 创造了多种自我改进方式：补丁验证步骤、更好的文件查看、增强的编辑工具、生成和排名多个解决方案、添加尝试历史记录

**关键 HGM 洞察：**
- 一个高分 Agent 可能产生无效后代，而一个较低分 Agent 可能孕育出实现更大长期收益的谱系。在我们的 Sanctum 里，不仅记录每个 Agent 变体的得分，还要记录其子代们的平均得分。优先让"好母亲"产生更多后代。

---

## 第四章：MACS 评估与集成决策

### 4.1 MACS 是什么

MACS（Multi-Agent Coding System）是一个基于 PydanticAI 框架构建的多智能体编程系统，当前处于 Phase 3 开发阶段（Planner + Coder 双角色架构）。170 个自动化测试全部通过，L1-L7 级评测 100% 成功率。

### 4.2 评估结论：模式 B（轻量级核心组件引入）

**引入的模块：**

| 模块 | 引入理由 |
|------|---------|
| `AgentRunner`（单体执行引擎） | ~800 行，给定任务和 workspace，Agent 自主执行直到完成或超时 |
| `edit_file` 三级匹配工具 | 精确→模糊→行号回退，L6 级验证，token 消耗降低 60-80% |
| 三层上下文压缩 | prune→LLM 摘要→硬截断，含 tool_call/tool_return 安全切分 |
| 门控系统（Gates） | 编辑前先读、编辑后 lint、危险命令拦截、成本熔断 |
| 成本追踪 + 预算熔断 | 每次 LLM 调用自动记录 token/成本，超限自动终止 |

**不引入的模块：**

| 模块 | 不引入理由 |
|------|-----------|
| CLI 层（typer/rich/prompt-toolkit） | 对 EvoCore 无价值 |
| Planner | 规划逻辑属于"可被进化的执行框架"，不应写死 |
| tree-sitter 代码理解工具 | 初期不需要，增加复杂度 |

**为什么不引入 Planner——这是一个重要的架构决策：**

MACS 的 Planner + Coder 编排是为"解决用户任务"设计的。但在 EvoCore 中，"任务分解和规划"的逻辑属于可被进化的执行框架——它正是 Meta-Agent 要优化的目标。如果把 MACS 的 Planner 写死在系统里，等于锁定了规划逻辑，违反了"执行框架完全可进化"的原则。我们只需要一个可靠的"给定具体任务→自主写代码执行→返回结果"的最小执行单元。

### 4.3 需要 MACS 团队完成的适配

| 优先级 | 适配项 |
|--------|--------|
| **必需** | SDK 化提取：`from macs import AgentRunner`，剥离 CLI 耦合 |
| **必需** | `SandboxBackend` 抽象接口：允许注入 DockerBackend |
| **必需** | Python 3.11 兼容：移除 3.12 专有语法 |
| **高度期望** | 暴露 `changed_files` 和 `get_message_history()` |
| **高度期望** | `runner.cancel()` 强制终止方法 |

### 4.4 MACS 提供的关键工程经验（务必吸收）

这些是他们踩坑后的宝贵教训，直接影响我们的设计：

1. **确定性 > 提示词**：用提示词要求 Agent "跑测试"，实测跳过率 30-40%。改为确定性 Middleware 后跳过率降为 0%。**凡是可以用代码强制的行为，不要依赖提示词。**

2. **tool_call/tool_return 配对是地雷**：压缩/截断切分消息列表时，如果切分点在 tool_call 和 tool_return 之间，API 会返回 400 错误。必须在切分前向前扫描确保不切断配对。

3. **edit_file 是精准编辑的关键**：没有它，Agent 修改 1 行代码会重写整个 500 行文件。在大文件场景下 token 浪费严重且容易引入错误。

4. **代码理解工具需要提示词强引导**：Agent 天然倾向 read_file 整个文件，不会主动用 get_symbols。必须在 System Prompt 中明确推荐。

5. **Agent 的常见失败模式**：
   - 凭记忆重写代码（而非从源文件复制）→ 常量/API 签名出错
   - 不读文件就编辑 → search 不匹配导致编辑失败
   - 不跑测试就声称完成 → 实际有 bug
   - 用 `cd` 命令 → 被拒绝后浪费轮次
   - 探测环境（`which python3`、`apt-get`）→ 浪费 5-8 轮

### 4.5 MACS 的接口契约

```python
# 输入
config = MacsConfig(
    api_key="sk-xxx",
    llm_model="qwen3.5-flash",
    base_url="https://...",
    workspace="/path/to/workspace",
    max_turns=30,
    cost_budget_usd=0.10,
)

# 执行
runner = AgentRunner(config, tracker)
result: AgentRunResult = await runner.run("任务描述")

# 输出（AgentRunResult 字段）
result.output              # str: Agent 最终输出
result.abandoned           # bool: 是否因超限放弃
result.total_requests      # int: LLM 调用轮次
result.input_tokens        # int
result.output_tokens       # int
result.estimated_cost_usd  # float
result.elapsed_ms          # int
result.tool_calls          # list[ToolCallRecord]: 每次工具调用的名称、参数、结果
result.gate_events         # list[GateEvent]: 门控事件（拦截/通过）
```

---

## 第五章：最终技术栈

### 5.1 分层架构

```
┌─────────────────────────────────────────────────────┐
│  EvoCore 元框架（绝对最小依赖）                        │
│                                                     │
│  Python 3.11+ 标准库                                 │
│  + subprocess（调用 git CLI 和 docker CLI）            │
│  + httpx（Meta-Agent 直接调 LLM，约50行封装）          │
│  + pytest（验收测试）                                 │
│                                                     │
│  直接依赖：httpx, pytest                              │
│  间接依赖：0                                          │
├─────────────────────────────────────────────────────┤
│  MACS SDK（作为执行引擎，黑盒引入）                     │
│                                                     │
│  对外接口：                                           │
│    async run(task, workspace, config) -> Result      │
│                                                     │
│  内部依赖（对我们透明）：pydantic-ai, httpx, etc.      │
├─────────────────────────────────────────────────────┤
│  Docker 容器（沙盒层，通过 subprocess 调用）            │
│                                                     │
│  docker run --rm --network=none ...                  │
│  无额外 Python 依赖                                   │
└─────────────────────────────────────────────────────┘
```

### 5.2 关于 PydanticAI

MACS 依赖 PydanticAI。经调研确认：
- PydanticAI 于 2025 年 9 月发布稳定版 V1，承诺 API 稳定性
- 拥有 100% 测试覆盖率
- 设计为尽可能薄的抽象层，不是 LangChain 那种重型框架
- 原生支持 LiteLLM 作为模型提供者
- 对我们透明——我们不直接与 PydanticAI 交互，只通过 MACS 的 AgentRunner 接口

### 5.3 沙盒方案

Phase 0-2 使用本地 Docker 容器（subprocess 调用）。理由：
- 零额外成本，零外部依赖
- 完全可控
- 实现极其简单：`docker run --rm --network=none -v workspace:/workspace python:3.11 bash -c "..."`
- Phase 3+ 视需要可升级到 E2B（云端 Firecracker microVM）或 Daytona

### 5.4 明确排除的技术

- ❌ 向量数据库 —— 初期用 TF-IDF 或关键词匹配检索技能
- ❌ Web 框架 —— 这不是 Web 服务
- ❌ ORM / 关系数据库 —— JSON Lines + 文件系统足够
- ❌ LangChain / LlamaIndex —— 抽象层太厚
- ❌ 消息队列 —— 单进程顺序执行
- ❌ Kubernetes —— 个人项目不需要

---

## 第六章：系统架构全景图

```
┌──────────────────── EvoCore（不可变元框架）─────────────────────┐
│                                                               │
│  ┌──────────┐    ┌──────────┐    ┌───────────────────────┐   │
│  │ EvoLoop  │───→│ DNA Mgr  │───→│       Sanctum         │   │
│  │          │    │ (Git)    │    │  ┌─────────────────┐  │   │
│  │ httpx 调 │    │          │    │  │ Docker 沙盒     │  │   │
│  │ LLM 生成 │    │ branch/  │    │  │ (subprocess)    │  │   │
│  │ 进化提案 │    │ merge/   │    │  │                 │  │   │
│  │          │    │ rollback │    │  │ ┌─────────────┐ │  │   │
│  └──────────┘    └──────────┘    │  │ │ MACS SDK    │ │  │   │
│                                  │  │ │ AgentRunner │ │  │   │
│                                  │  │ │ (黑盒执行)  │ │  │   │
│                                  │  │ └─────────────┘ │  │   │
│                                  │  └─────────────────┘  │   │
│                                  │  pytest 验收 → 评分    │   │
│                                  └───────────────────────┘   │
│                                                               │
├────────────── 可被进化的执行框架 ──────────────────────────────┤
│                                                               │
│  prompts/          skills/              workflow.py            │
│  (System Prompt)   (积累的工具代码)     (执行逻辑)             │
│                                                               │
│  ← Meta-Agent 可读写这些文件，但不能触及上方元框架的任何代码 →   │
│                                                               │
└───────────────────────────────────────────────────────────────┘
```

### 进化循环流程

```
收集执行日志（成功/失败/异常）
        │
        ▼
Meta-Agent 分析日志，生成改进提案（自然语言）
        │
        ▼
Coder-Agent 基于提案生成代码 Patch（diff 格式）
        │
        ▼
DNA Manager 创建 Git 分支，应用 Patch
        │
        ▼
Sanctum 在隔离 Docker 中运行完整测试集
        │
        ├─── 通过 → Merge 到主干，系统完成一次"自我进化"
        │
        └─── 失败 → 回滚分支，记录失败原因供下轮分析
```

---

## 第七章：实施阶段规划

### 原则

- 每个阶段只做三件事：确认唯一目标、设计技术方案、编写验收测试
- 只有当前阶段验收 100% 通过后才进入下一阶段
- 不提前设计未来阶段的细节

### Phase 0：底座搭建（预估 2 周）

**唯一目标**：一个能在 Docker 沙盒里执行 Python 代码并返回结构化结果的最小闭环。

核心产出：
- 元框架四个模块的接口定义（哪怕内部是空的）
- MACS AgentRunner 的集成 + DockerBackend 实现
- 50 个数据处理测试用例
- 预估 API 费用：~$20

### Phase 1：技能库自生长（预估 3 周）

**唯一目标**：系统在解决任务过程中自动积累可复用技能，第 N 个任务能调用前面积累的技能。

核心机制：
- 执行循环：Agent 接收任务→写代码→沙盒执行→反馈修正→通过验证
- 技能捕获：成功后触发"总结 Agent"提炼可复用函数
- 技能检索：新任务时检索相关技能注入上下文

里程碑：运行 100 个任务后技能库从 0 增长到 30+，第 100 个任务的平均解决时间显著低于第 1 个。

### Phase 2：框架自进化（预估 4 周）

**唯一目标**：Meta-Agent 能分析失败日志、提出框架修改、通过自动化测试后合并。

渐进式权限开放：
```
Week 1-2: 只允许修改 prompts/ 目录
Week 3:   允许向 skills/ 添加新文件
Week 4:   允许修改 workflow.py
```

### 持续运行

观察系统自我演进，预估 $5-10/天。

---

## 第八章：自行实现的模块清单

| 模块 | 约代码量 | 职责 |
|------|---------|------|
| `evocore/sanctum.py` | ~300 行 | 拉起 Docker 沙盒、注入测试、执行、打分、Pareto 判定 |
| `evocore/evo_loop.py` | ~200 行 | 进化主循环：日志分析→提案→Patch→测试→合并/回滚 |
| `evocore/dna_manager.py` | ~150 行 | Git 操作：checkout/branch/merge/rollback |
| `evocore/sandbox.py` | ~80 行 | `DockerBackend(SandboxBackend)` 实现 |
| `evocore/llm_caller.py` | ~50 行 | httpx 薄封装，Meta-Agent 用 |
| 测试用例集 | ~500 行 | 50 个数据处理任务 + pytest 验收 |
| **合计** | **~1280 行** | |

---

## 第九章：必须嘱咐的注意事项

### 9.1 架构红线（绝对不可违反）

1. **元框架的四个模块（Sanctum / DNA Manager / Evo Loop / Sandbox）的代码，绝对不能暴露给任何 Agent 读取或修改。** 这是整个系统安全性的根基。如果 Agent 能读到 Sanctum 的打分逻辑，它会为了拿高分而作弊而非真正进化。

2. **测试集的答案绝对不能出现在 Agent 的上下文中。** 测试集的输入可以给 Agent（它需要知道任务是什么），但预期输出必须只存在于 Sanctum 内部。

3. **每次进化必须经过 Git 版本控制。** 没有 commit 记录的修改等于没发生。系统必须在任何时刻都能回滚到上一个已验证的版本。

### 9.2 工程纪律（极易被忽视的）

4. **Agent 的输出格式必须强制为 Patch/Diff，不允许全文重写。** 这不仅是效率问题（节省 token），更是安全问题——全文重写时 Agent 经常"凭记忆"重建代码，引入细微错误。

5. **日志是一切的基础。** 没有结构化日志，Meta-Agent 就是瞎子。每次执行的 task、result、cost、duration、error trace 都必须以 JSON Lines 格式持久化。这不是"以后再加"的功能，是 Day 1 必须有的基础设施。

6. **不要过早优化进化算法。** Phase 0-1 完全不涉及进化。先把"Agent 稳定执行任务+积累技能"跑通。进化机制是 Phase 2 的事。过早引入会让调试变成噩梦。

### 9.3 容易踩的坑

7. **Docker 沙盒中的文件系统权限问题。** 容器内默认用户是 root，但挂载的 volume 可能有权限冲突。建议在 Dockerfile 中创建专用用户，或统一使用 `--user $(id -u):$(id -g)`。

8. **asyncio 事件循环嵌套。** MACS 的 `AgentRunner.run()` 是 async 函数。如果元框架的 Evo Loop 是同步的，需要用 `asyncio.run()` 调用。但如果在已有事件循环中（如 Jupyter），会报错。建议元框架也设计为 async，或用 `loop.run_until_complete()`。

9. **Git 操作在 Docker 容器内外的路径映射。** DNA Manager 在宿主机上操作 Git，但 Agent 的 workspace 被挂载到容器内。路径可能不一致。建议统一使用相对路径，以项目根目录为基准。

10. **进化"死循环"风险。** Agent 可能反复提出相同的修改（因为它不记得上次已经试过了）。必须在 Evo Loop 中维护一个"已尝试过的 Patch 摘要列表"，注入到 Meta-Agent 的上下文中，要求它不要重复。

11. **技能库膨胀风险。** 如果每次成功都存一个技能，库会快速膨胀，检索质量下降。需要设计技能去重/合并机制（可以在 Phase 1 后期做）。

### 9.4 设计哲学

12. **"宪法"先行。** 先把元框架的四个模块的接口定义清楚（输入类型、输出类型、行为契约），再写实现。接口一旦确定，轻易不改。

13. **可替换性优于完美性。** MACS 是执行引擎，但它不是不可替代的。元框架通过 `SandboxBackend` 接口与它交互，如果未来发现更好的执行引擎，只需实现同一个接口即可替换。永远不要让元框架的核心逻辑直接依赖 MACS 的内部类。

14. **先跑通闭环，再追求智能。** 第一次进化循环可以是极其愚蠢的——Meta-Agent 可能只是把 System Prompt 里的一个词改了，测试恰好多通过了一个。但只要这个闭环跑通了（提案→修改→测试→合并），整个系统的生命就开始了。

---

## 附录 A：项目目录结构（建议）

```
evocore/
├── evocore/                    # 不可变元框架
│   ├── __init__.py
│   ├── sanctum.py              # 测试评估台
│   ├── evo_loop.py             # 进化主循环
│   ├── dna_manager.py          # Git 版本管理
│   ├── sandbox.py              # Docker 沙盒 + SandboxBackend
│   └── llm_caller.py           # httpx 薄封装
│
├── execution/                  # 可被进化的执行框架
│   ├── prompts/                # System Prompt 模板（可被 Meta-Agent 修改）
│   ├── skills/                 # 积累的技能代码（可被 Meta-Agent 新增）
│   └── workflow.py             # 执行工作流逻辑（Phase 2 后可被修改）
│
├── tests/                      # 测试集（Sanctum 专用，Agent 不可见）
│   ├── core/                   # 核心集（60%）
│   ├── challenge/              # 挑战集（25%）
│   └── chaos/                  # 混沌集（15%）
│
├── logs/                       # JSON Lines 日志
├── archive/                    # 进化历史（Git Archive Tree）
├── pyproject.toml
└── README.md
```

## 附录 B：MACS 回复文档原文

MACS 团队的完整回复文档已作为附件保存，包含其系统概述、接口定义、依赖清单、最小可运行示例、已知限制、以及关键设计取舍分享。在集成 MACS 时请直接参考该原文。

---

*文档结束。*

*致后续开发者：这个项目的本质是搭建一个"数字培养皿"。你搭建的是培养皿本身（元框架），而不是培养皿里的生物（执行框架）。生物会自己长出来。你的工作是确保培养皿坚不可摧，且观测窗口足够清晰。*