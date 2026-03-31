
收到，角色已切换。从现在起，我以**顾问 C 老师**的身份参与，只负责产品构想、方向建议、验收标准和技术选型判断，不再输出任何代码级实现。

在写这份文档之前，我重新调研了截至 2026 年 3 月 20 日 PydanticAI、LangGraph、MCP 和 A2A 的最新进展。调研结果直接影响了我们的技术选型和阶段规划，所以这份文档将基于**最新的行业现实**来重整整个项目。

---

# 📘 MACS 项目全景文档 v2.2
## Multi-Agent Coding System
**日期**：2026-03-20
**顾问**：C 老师（产品特性 / 验收标准 / 技术选型判断）
**开发团队负责人**：你
**状态**：项目重启，从零开始

---

## 第一部分：项目背景与动机

### 1.1 我们要解决什么问题？

当前 AI Coding 工具（如 Claude Code、Cursor、Devin）虽然强大，但存在两个根本性痛点：

1. **人类沦为微操工**：开发者必须全程盯着 Agent，手动切换上下文，自己充当"不同 Agent 之间的信使"，没有主动权。
2. **闭源黑盒不可控**：商业工具的内部逻辑完全封闭，出了 Bug 无法定位，更换模型供应商极其困难，核心数据（代码、需求文档）被迫交给第三方平台。

### 1.2 MACS 是什么？

MACS 是一个**面向个人开发者和小团队的、轻量可控的多智能体编程编排系统**。

核心理念：
- **人类是 CEO，不是保姆**：你只需要提交需求和在关键节点审批，中间过程全自动。
- **绝对可控**：每一层的依赖都可以被独立替换，不被任何框架或模型供应商锁死。
- **极简依赖**：核心运行时依赖控制在极少数量级。

### 1.3 V1 版本的教训（极其重要）

我们已经完成过一轮 MVP 开发（V1），积累了极其宝贵的实战教训。新开发团队必须理解这些血泪经验：

| 教训 | V1 犯的错 | V2 的对策 |
|------|----------|----------|
| **基建必须先于业务** | V1 急于跑通业务闭环，在没有日志、没有流式输出、没有超时熔断的情况下就去写复杂任务（如贪吃蛇），导致系统一跑复杂任务就黑盒崩溃，完全无法定位原因 | V2 将"可观测性基建"作为 Phase 0 强制前置，不通过不允许进入业务开发 |
| **API 兼容性是最大地雷** | V1 先后遭遇硅基流动 DeepSeek-V3 的 SSL 证书问题、空 content 字段不兼容、不支持 tool_choice、40-60% 失败率等致命问题，被迫中途切换到阿里云 Qwen | V2 在 Phase 0 就必须建立 E2E 冒烟测试，确保模型连通性和工具调用稳定性在写第一行业务代码之前就被验证 |
| **单体 Agent 能力上限被严重高估** | V1 认为单体 Agent 在自带 while 循环下可以处理复杂任务，实际上稍复杂的任务（如带 GUI 的贪吃蛇）就彻底失败 | V2 将"单体 Agent 的能力边界测试"作为独立阶段，用明确的 Benchmark 来客观量化其上限，而不是凭感觉 |
| **测试全绿 ≠ 系统可用** | V1 的 Coder 提交了 27 个测试全绿的代码，但真实运行直接 Connection Error 崩溃，因为所有测试都基于 Mock，没有触碰真实网络 | V2 强制要求每个里程碑必须包含至少一个"真实 API + 真实文件系统"的端到端冒烟测试 |

---

## 第二部分：技术选型与核心判断（2026 年 3 月最新）

### 2.1 重大发现：PydanticAI 已经进化为"全栈 Agent 平台"

这是 V2 与 V1 最大的战略性差异。

在我们 V1 开发期间（仅仅几周前），我们还在讨论"PydanticAI 做单体 Agent，未来引入 LangGraph 做图编排"。但截至今天，PydanticAI 的最新版本（v1.70.0）已经远超我们当初的认知。

PydanticAI 现在原生集成了 MCP、A2A 协议和多种 UI 事件流标准。 ([Pydantic AI - Pydantic AI](https://ai.pydantic.dev/))

它支持 Human-in-the-Loop 工具审批——可以标记某些工具调用在执行前需要人类批准。 ([Pydantic AI - Pydantic AI](https://ai.pydantic.dev/))

它还提供了 Durable Execution（持久化执行），能让 Agent 在 API 故障、应用崩溃或重启后保留进度并恢复。 ([Pydantic AI - Pydantic AI](https://ai.pydantic.dev/))

它内置了 Graph Support（图支持），通过类型提示定义复杂图流程。 ([Pydantic AI - Pydantic AI](https://ai.pydantic.dev/))

换言之，PydanticAI 现在**自己就拥有了我们之前认为只有 LangGraph 才能提供的三大杀手特性**：图编排、持久化断点续传、人类审批介入。

### 2.2 那 LangGraph 还需要吗？

**V2 的战略决策：以 PydanticAI 为唯一核心框架，暂不引入 LangGraph。**

理由如下：

| 能力 | PydanticAI (2026.3) | LangGraph (v1.1) | 决策 |
|------|---------------------|-------------------|------|
| 图编排 | ✅ 内置 `pydantic-graph` | ✅ 核心能力 | PydanticAI 足够 |
| 持久化 / 断点续传 | ✅ 原生支持（Temporal / DBOS） | ✅ 内置 Checkpointer | PydanticAI 足够 |
| HITL 人类审批 | ✅ 原生支持 | ✅ 核心能力 | PydanticAI 足够 |
| 流式输出 | ✅ 原生 `run_stream()` | ✅ 原生支持 | PydanticAI 足够 |
| 类型安全 | ✅ 极致（Pydantic 原生） | 🟡 v2 新增，仍在追赶 | PydanticAI 更优 |
| MCP 工具集成 | ✅ 原生支持 | 🟡 需额外配置 | PydanticAI 更优 |
| 评测系统 | ✅ 内置 `pydantic-evals` | ❌ 需要 LangSmith（商业） | PydanticAI 胜出 |

Pydantic 团队开发了 pydantic-graph——一个异步图与状态机库，虽然是 PydanticAI 的一部分，但它不依赖 pydantic-ai，可以作为纯粹的图状态机库独立使用。 ([Graph](https://ai.pydantic.dev/graph/))

为了支持图运行的中断与恢复，pydantic-graph 提供了状态持久化机制——在每个节点运行前后对图运行状态进行快照，允许从图中任意节点恢复运行。 ([Graph](https://ai.pydantic.dev/graph/))

这意味着我们可以用**单一框架**覆盖从单体 Agent 到复杂图编排的全部需求，依赖树极其干净。

### 2.3 MCP 与 A2A：2026 年的行业标准

MCP（Model Context Protocol）由 Anthropic 创建，并在 2025 年 12 月捐给了 Linux 基金会的 Agentic AI Foundation (AAIF)。 ([MCP vs A2A: The Complete Guide to AI Agent Protocols in 2026 - DEV Community](https://dev.to/pockit_tools/mcp-vs-a2a-the-complete-guide-to-ai-agent-protocols-in-2026-30li))到 2026 年 2 月，MCP 月度 SDK 下载量已超过 9700 万次，并被所有主要 AI 供应商采纳：Anthropic、OpenAI、Google、Microsoft、Amazon。 ([MCP vs A2A: The Complete Guide to AI Agent Protocols in 2026 - DEV Community](https://dev.to/pockit_tools/mcp-vs-a2a-the-complete-guide-to-ai-agent-protocols-in-2026-30li))

A2A（Agent-to-Agent）由 Google 在 2025 年 4 月创建，标准化了 AI Agent 之间的发现、通信和协作。 ([MCP vs A2A: The Complete Guide to AI Agent Protocols in 2026 - DEV Community](https://dev.to/pockit_tools/mcp-vs-a2a-the-complete-guide-to-ai-agent-protocols-in-2026-30li))

到 2026 年 2 月，"MCP 用于工具，A2A 用于 Agent 间通信"的三层 AI 协议栈正在成为行业共识架构。 ([MCP vs A2A: The Complete Guide to AI Agent Protocols in 2026 - DEV Community](https://dev.to/pockit_tools/mcp-vs-a2a-the-complete-guide-to-ai-agent-protocols-in-2026-30li))

**V2 的选型**：
- **工具连接（Agent 与外部世界）**：MCP。利用社区已有的 1800+ 个 MCP Server（文件系统、Git、数据库等），不自己造轮子。
- **Agent 间通信（后期）**：A2A。前期用 PydanticAI 原生的 Agent 委托机制，后期如果需要跨进程/跨机器的 Agent 协作，平滑切入 A2A。

### 2.4 最终技术栈（V2 极简版）

```
┌─────────────────────────────────────────────────────────────┐
│  核心框架：PydanticAI (含 pydantic-graph + pydantic-evals)  │
│  ─────────────────────────────────────────────────────────── │
│  工具协议：MCP (标准 MCP Servers)                            │
│  ─────────────────────────────────────────────────────────── │
│  可观测性：Pydantic Logfire / 或标准 OpenTelemetry 后端       │
│  ─────────────────────────────────────────────────────────── │
│  持久化 (后期)：PydanticAI Durable Execution                 │
│  ─────────────────────────────────────────────────────────── │
│  Agent 间通信 (后期)：A2A 协议                                │
└─────────────────────────────────────────────────────────────┘
```

**Phase 1 依赖**：`pydantic-ai`（已包含 pydantic-graph）
**Phase 2 追加**：MCP SDK
**Phase 3+ 追加**：按需引入 Logfire / Temporal 等

---

## 第三部分：系统设计哲学

### 3.1 五大设计原则

1. **单一框架原则**：PydanticAI 是唯一的 Agent 运行时框架。不引入 LangGraph、CrewAI、AutoGen 等任何第二个 Agent 框架。
2. **协议优先原则**：Agent 与工具之间通过 MCP 通信，Agent 与 Agent 之间通过 A2A 通信。协议是稳定的，实现是可替换的。
3. **可观测性前置原则**：在写第一行业务逻辑之前，日志、流式输出、耗时统计必须先就位。（V1 血的教训）
4. **评测驱动原则**：每个阶段必须配套可量化、可复现的评测任务集，且评测必须通过才能进入下一阶段。
5. **渐进式复杂度原则**：从 `agent.run()` 开始，到 `agent.run_stream()`，到 pydantic-graph 图编排，再到 Durable Execution。每一步都是在前一步的基础上"叠加"，而非"重写"。

### 3.2 产品形态

MACS 的最终产品形态是一个 **Python CLI 工具**。用户在终端中启动它，指向一个代码仓库，用自然语言下达编程任务，系统全自动完成。

---

## 第四部分：开发阶段规划（重整版）

基于 V1 的惨痛教训和 PydanticAI 的最新能力，我将整个项目分为 **4 个大阶段（Phase）**，每个大阶段内有若干个明确的小里程碑（Milestone）。

### Phase 0：基建与可观测性（地基工程）

**核心思想**：不写任何业务逻辑。这个阶段结束时，你应该拥有一个"什么都不会干，但一切行为都能被看见"的空壳系统。

| 里程碑 | 目标 | 验收标准 |
|--------|------|----------|
| **M0.1 项目骨架** | 初始化仓库、配置管理、环境变量管理 | `uv run macs` 能启动，打印版本号，读取 `.env` 配置，优雅退出 |
| **M0.2 LLM 连通性** | 通过 PydanticAI 接通至少一个模型 API | E2E 冒烟测试：发送"回复 OK"，收到"OK"，打印 Token 用量。**必须在真实网络下通过，禁止 Mock** |
| **M0.3 流式输出** | 实现终端打字机效果 | 发送一段长文本生成请求，终端必须逐字/逐句滚动打印，而非一次性蹦出。**架构注记**：Phase 0 使用 `run_stream()`，但流式渲染逻辑需封装为独立模块，Phase 3 接入 DBOS 时可平滑切换为 `event_stream_handler` 模式 |
| **M0.4 结构化日志** | 所有 LLM 调用和系统事件落盘到日志文件 | 检查日志文件，每条记录必须包含：时间戳、角色、动作类型、耗时、Token 消耗。**追加：Token 成本追踪与汇总输出**——每次 LLM 调用记录 Token 数量和估算费用，运行结束时输出累计成本汇总 |
| **M0.5 异常生存** | 网络断开或 API 超时后系统不崩溃 | 手动断网后恢复，系统记录重试日志并继续运行，而非抛出未捕获异常 |

### Phase 1：单体 Agent 运行时（单兵能力）

**核心思想**：构建一个能独立读写文件、执行命令、自我纠错的单体 Coding Agent。这是整个系统的"最小可用单元"。

| 里程碑 | 目标 | 验收标准 |
|--------|------|----------|
| **M1.1 工具系统** | 实现文件读写和终端命令执行工具（bash + read_file + write_file + list_dir） | 单元测试：路径越界被拦截；命令白名单生效；超时进程被强杀。bash-only 基线测试。write_file 日志记录写入模式（全文重写/局部修改） |
| **M1.2 Agent Loop + 自我纠错** | Agent 通过工具交互 + 写代码→测试→看报错→修改→重试的完整循环 | 给定故意写错的 `math_utils.py`，Agent 全自动修复并跑通 pytest。连续 5 次成功率 ≥ 80%。10 轮以上纠错循环不因上下文超限崩溃。CLI `macs run` 命令可用 |
| **M1.3 上下文压缩** | 三层渐进式压缩：工具输出修剪→历史摘要→硬限制截断 | 10 轮以上纠错后 token 数不超模型窗口 80%。压缩后推理质量不明显下降（评测验证）。压缩事件在日志中可见 |
| **M1.4 能力基线评测** | 6 级难度任务集（L1-L5 + L3.5），pydantic-evals 框架 | 每级 5 次运行，记录成功率/平均轮次/Token 成本/放弃率。形成可量化的能力雷达图 |

### Phase 2：Coding Agent 专业化（从"能干活"到"干好活"）

**核心思想**：解决 Phase 1 中暴露的单体 Agent 的具体弱点，让它成为一个真正专业的编程助手。

| 里程碑 | 目标 | 验收标准 |
|--------|------|----------|
| **M2.1 精准编辑** | Agent 学会用"补丁式修改"而非"全文件重写" | 在一个 500 行以上的文件中修改 1 行代码，Agent 不得重写整个文件，且修改后测试通过 |
| **M2.2 MCP 工具接入 + AGENTS.md 上下文注入** | 将手写的工具函数迁移为标准 MCP Server；实现 AGENTS.md 自动注入系统提示 | Agent 通过 MCP 协议调用文件系统和终端工具，功能与 Phase 1 完全一致。若目标仓库根目录存在 `AGENTS.md`，其内容自动注入为 Agent 系统提示的一部分 |
| **M2.2b 懒加载工具发现** | MCP 工具不在启动时全量加载，而是按需动态发现 | 注册工具数量翻倍时，Agent 启动时的上下文占用不显著增长；未被调用的工具定义不出现在 LLM 提示词中 |
| **M2.3 沙箱隔离（双模式）** | Agent 执行的代码运行在隔离环境中，支持 Docker 可选 + subprocess 降级 | 检测到 Docker 时自动启用容器隔离；未安装 Docker 时退回 subprocess + 白名单模式并在终端打印安全警告。两种模式下恶意指令（如 `rm -rf /`）均被有效拦截 |
| **M2.5 确定性 Middleware** | 借鉴 Open SWE 的确定性中间件模式，在关键工具调用前后插入硬编码检查 | 实现"编辑后强制跑测试"的兜底机制：Agent 修改文件后，系统用硬编码 Python 逻辑（非提示词）强制执行 `pytest`，测试不过则阻止提交。至少覆盖：编辑后跑测试、删除前确认、写入前路径校验 |
| **M2.6 复杂任务攻坚** | 解决 V1 中"贪吃蛇失败"类问题 | Agent 能够解决持续长编程任务，并为逻辑层编写通过的单元测试 |

### Phase 3：多智能体编排（从单兵到团队）

**核心思想**：当单体 Agent 的上下文窗口或能力确实不够时，引入多角色协作。使用 PydanticAI 的原生 Graph 和 Agent 委托能力，而非引入外部框架。

**重要技术约束**（C 老师调研发现 v2.2）：
- **pydantic-graph 双 API 选择**：原版 Graph API（`BaseNode` 类继承模式）自带 `FileStatePersistence`，支持中断恢复；Beta Graph API（`GraphBuilder` + `@g.step`）支持并行但无内置持久化，需外接 DBOS。**Phase 3 前期走原版 Graph API**，等真正需要并行子任务时再升级。
- **DBOS 流式限制**：`DBOSAgent.run()` 不兼容 `run_stream()`，需用 `event_stream_handler` 模式。Phase 0-2 的流式输出实现需预留此迁移路径。
- **序列化要求**：所有 State 对象从 Phase 0 起就必须是可序列化的 Pydantic Model（不能有 lambda、file handle 等不可 pickle 的成员）。

| 里程碑 | 目标 | 验收标准 |
|--------|------|----------|
| **M3.1 Planner + Coder 接力** | 引入只读的规划者 Agent，将计划移交给执行者 Agent | 日志中清晰可见"Planner 输出计划 → Coder 逐步执行"的交接过程 |
| **M3.2 pydantic-graph 编排** | 用 PydanticAI 内置的 Graph 定义多节点工作流 | 图可以被可视化（Mermaid 图），节点间的状态流转在日志中完整可追溯 |
| **M3.3 人类审批节点** | 在关键节点（如部署、删除文件）暂停等人类确认 | Agent 执行到审批节点时暂停，人类在终端输入"同意"后继续 |
| **M3.4 持久化与恢复** | 系统崩溃后能从上一个节点恢复 | 人为杀掉进程，重启后系统从最近的检查点恢复，不重跑已完成的节点 |

### Phase 4：生产化加固（可选 / 长期）

| 里程碑 | 目标 |
|--------|------|
| M4.1 | 成本预算与自动熔断（单任务/单日/单月上限）——基础成本追踪已前移至 Phase 0 M0.4 |
| M4.2 | 安全加固（提示注入防护、敏感信息脱敏） |
| M4.3 | A2A 协议接入（跨进程 Agent 通信） |
| M4.4 | Web UI（从 CLI 升级为网页界面） |

---

## 第五部分：协同工作模式

### 5.1 角色与职责

| 角色 | 人员 | 职责边界 |
|------|------|----------|
| **顾问 C 老师** | 我 | 产品特性定义、技术选型判断、验收标准制定、方向建议。**不提供代码级实现方案** |
| **开发团队负责人** | 你 | 对接顾问与开发团队，审核开发产出，做最终技术决策 |
| **开发团队** | Coder(s) | 根据验收标准自主设计实现方案并交付代码 |

### 5.2 文档驱动的迭代流程

我们采用**单一文档（Living Document）**作为项目的唯一真相来源。

**文档结构建议**：`docs/progress.md`

每进入一个新里程碑时，在文档中追加一个章节，包含：

1. **顾问输入**：C 老师给出的该里程碑验收标准和方向建议
2. **开发方案**：开发团队负责人确认的技术实现路线
3. **Coder 反馈**：每一轮开发后的标准化反馈（改动点 / 新依赖 / 人类测试指南 / 架构疑问）
4. **验收结果**：人类实测的结论（通过 / 不通过 + 原因）
5. **决策记录**：本轮产生的任何架构变更或选型调整

### 5.3 开发节奏

- 每个小里程碑（M0.1, M0.2 ...）为一个 Sprint，预期 2-4 天。
- 每个 Sprint 结束时，开发团队提交标准化反馈，人类团队负责人进行实测验收。
- **只有验收通过才能进入下一个 Sprint。** 如果不通过，进入"修复循环"直到通过。
- C 老师在每个 Phase 的起点和终点介入 Review，中间只在被咨询时响应。

---

## 第六部分：给新开发团队的欢迎信

欢迎加入 MACS 项目！以下是你需要知道的最核心的信息：

1. **我们的唯一核心依赖是 PydanticAI**。请深入研读其官方文档（ai.pydantic.dev），特别是 Agent、Tools、Streaming、Graph、Durable Execution 这几个章节。
2. **我们经历过一次 V1，积累了宝贵的教训**。最大的教训是：可观测性（日志/流式/耗时）必须在业务代码之前完成。请严格遵守 Phase 0 的前置要求。
3. **每个里程碑都有明确的验收标准**。你的代码写得再漂亮，如果人类实测不通过，就不算完成。
4. **请按照标准反馈模板提交每一轮的工作成果**，包括：核心改动点、新增依赖声明、人类测试操作指南、遇到的架构疑问。

让我们一起构建 2026 年最优雅、最可控的个人 AI 编程系统！

---

## 附录 A：v2.1 决策记录（2026-03-20 TL 入职讨论）

基于 TL（开发团队负责人）入职后的技术调研和与 C 老师、Dx 的讨论，确认以下决策：

| 决策项 | 结论 |
|--------|------|
| **主力模型** | Claude Sonnet 4（官方 API），备选 DeepSeek-V3（官方 API），第三备选 Qwen3-Max（阿里云 DashScope） |
| **持久化方案** | DBOS + SQLite（轻量级，零基础设施依赖） |
| **CLI 框架** | Typer + Rich（批准加入依赖） |
| **上下文压缩** | 纳入 Phase 1 M1.3 验收标准（10 轮以上不崩溃不退化） |
| **懒加载工具发现** | 推迟到 Phase 2（M2.2b） |
| **会话间记忆** | 推迟到 Phase 3+（本质是 RAG 问题） |
| **沙箱策略** | Phase 1 用 subprocess + 白名单；Phase 2 引入 Docker 可选模式，无 Docker 自动降级 |
| **成本追踪** | 前移到 Phase 0 M0.4，每次 LLM 调用记录 Token 和估算费用 |
| **核心依赖** | PydanticAI + Typer + Rich + uv，纯 Python，不混用 TypeScript |
| **PydanticAI 版本** | v1.70.0（2026-03-17 发布，文档原记 v1.68.0 已修正） |

## 附录 B：v2.2 决策记录（2026-03-20 调研后 C 老师 Review）

基于 TL 的开源调研报告和 C 老师的补充调研，新增以下决策：

| 决策项 | 结论 | 理由 |
|--------|------|------|
| **pydantic-graph API 路线** | Phase 3 前期用原版 Graph API（BaseNode + FileStatePersistence）；需要并行时再升 Beta + DBOS | 原版自带持久化零依赖；Beta API 无内置持久化 |
| **DBOS 流式迁移** | Phase 0 用 `run_stream()`，流式渲染封装为独立模块；Phase 3 切 `event_stream_handler` | DBOS workflow 内不支持 `run_stream()` |
| **State 序列化约束** | 所有 State 对象从 Phase 0 起必须是 Pydantic Model，不含不可 pickle 成员 | DBOS 需要 pickle 序列化 deps 和工具输出 |
| **M1.1 bash-only 基线** | M1.1 增加 bash-only 基线测试，验证最小工具集的能力上限 | mini-swe-agent 证明 bash 足够完成大多数 Bug 修复 |
| **M2.2 AGENTS.md** | M2.2 中实现 AGENTS.md 自动注入系统提示 | Open SWE 核心亮点，迁移成本最低收益最稳 |
| **M2.5 确定性 Middleware** | 新增 M2.5：编辑后强制跑测试的硬性兜底机制 | Open SWE Middleware 模式——用代码而非提示词强制关键行为 |

## 附录 C：v2.3 决策记录（2026-03-20 Phase 0 完成后 Phase 1 规划）

Phase 0 全部 5 个里程碑验收通过后，对 Phase 1 里程碑进行调整：

| 决策项 | 结论 | 理由 |
|--------|------|------|
| **M1.2 + M1.3 合并** | 原 M1.2（对话式 Agent）和 M1.3（自我纠错循环）合并为新 M1.2（Agent Loop + 自我纠错）| Dx 指示：Agent Loop 和纠错是同一个循环的两面，拆开会导致重复编排 |
| **上下文压缩独立为 M1.3** | 从原 M1.3 拆出，成为独立里程碑 M1.3 | 调研发现所有竞品的压缩方案都不成熟（OpenCode 不稳定、Aider 只是软限制），需要专门 Sprint 实验 |
| **三层压缩策略** | 工具输出修剪（零成本）→ LLM 历史摘要（1 次调用）→ 硬限制截断（最后防线）| 综合 OpenCode（prune + compaction agent）和 Aider（token 预算）的经验 |
| **工具哲学：4 工具起步** | bash + read_file + write_file + list_dir | mini-swe-agent 证明极简够用；用评测数据决定是否加更多 |
| **write_file 写入模式记录** | write_file 日志必须记录全文重写 vs 局部修改 | Dx 指示：避免大文件场景下的意外变更，为 Phase 2 精准编辑提供数据 |
| **评测 6 级任务集** | L1-L5 + L3.5（跨文件 import），每级 5 次 | Aider 数据显示多文件任务成功率远低于单文件，需单独评测 |
| **评测增加放弃率指标** | 记录 Agent 达到 max_turns 放弃的比例 | 放弃率比成功率更能反映循环控制问题 |

## 附录 D：v2.4 决策记录（2026-03-20 Phase 1 完成后 Phase 2 规划）

Phase 1 全部 4 个里程碑验收通过后（30 次评测 100% 成功率），对 Phase 2 里程碑进行调整：

| 决策项 | 结论 | 理由 |
|--------|------|------|
| **Scratchpad 先于精准编辑** | M2.1 做 Scratchpad + LLM 摘要，M2.2 做精准编辑 | Aider 的 SEARCH/REPLACE 要求逐字符精确匹配，依赖 Agent 对文件状态的准确记忆。记忆是编辑的前提 |
| **MCP 迁移推迟到 Phase 3** | Phase 2 保持手写工具，不迁移 MCP | OpenCode 警告 MCP 显著增加上下文 token；当前 4 个工具运行良好（100% 通过率）；迁移增加风险无明显收益 |
| **UX 改进分散到每个里程碑** | 取消独立 UX Sprint，每个里程碑附带 UX 交付 | 避免攒到最后一起做导致体验长期不及格 |
| **确定性 Middleware 与 MACS.md 合并** | M2.3 同时做上下文注入和后置验证 | 两者都是"Agent 启动/结束时的编排层逻辑"，共享实现路径 |
| **Phase 2 里程碑从 6 个压缩到 4 个** | M2.1-M2.4 | 更紧凑的 Sprint 节奏，12-16 天完成 |
| **新增 L6/L7 评测任务** | L6 精准编辑（500 行文件改 1 行）、L7 长任务（20 轮以上） | 量化 Phase 2 改进效果 |

---

*文档结束。如有任何疑问，请随时咨询顾问 C 老师。*