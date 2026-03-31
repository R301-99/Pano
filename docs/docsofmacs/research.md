# MACS 开源生态调研报告

**日期**：2026-03-20
**作者**：TL（开发团队负责人）
**范围**：第一梯队 4 个项目 + PydanticAI 官方文档
**调研维度**：架构模式 / 上下文管理 / 工具系统 / 沙箱安全 / 可窃取亮点 / 需避开的坑

---

## 一、mini-swe-agent (Princeton/Stanford)

**GitHub**: `SWE-agent/mini-swe-agent`
**定位**: ~100 行 Python 核心，SWE-bench Verified >74%（最新模型），极简主义标杆

### 1. 架构模式

**单智能体，线性循环，非图编排。** 默认只有一个 `DefaultAgent`，主循环是 `while True`：`step()` → `query()`（调模型）→ `execute_actions()`（调环境），直到 `role == "exit"` 退出。

核心三层 Protocol 抽象：

| 层 | 职责 |
|----|------|
| **Agent** | 消息列表、步数/费用上限、循环与异常处理 |
| **Model** | 调用 LLM、解析动作（v2 默认走原生 tool calling） |
| **Environment** | `execute(action)` 执行动作（本地 subprocess / Docker / SWE-ReX 等后端可插拔） |

不必继承基类，实现 Protocol 约定方法即可互换。异常驱动控制流：`InterruptAgentFlow` 子类统一处理结束、超限、格式错误等分支。

### 2. 上下文管理策略

**无内置压缩/摘要机制。** 完全线性历史，轨迹即 prompt。官方明确表示若需 history processors 等更强上下文处理，应转向完整版 SWE-agent。长任务下 token 增长主要依赖步数/费用上限和模型窗口。

### 3. 工具系统设计

**不走 MCP，语义是"几乎只有 bash"。** v2 默认用 LLM 原生 tool calling，工具本质是 bash 命令。权限管理框架层面很薄——仅有 Cookbook 级正则黑名单拦截危险命令，不等同于 MCP 细粒度工具授权。

### 4. 沙箱与安全

执行模型为**无持久 shell，每次动作 `subprocess.run`**。隔离后端丰富：Local（无隔离）、Docker、Singularity、SWE-ReX（远程/Modal）、Bubblewrap（实验性）、ConTree。默认 Local 模式等同用户权限下的任意 shell，无安全保证。

### 5. 可窃取的设计亮点

**Protocol + 异常作为控制流。** 把循环模板压到极简（`run/step/query/execute_actions`），用 `InterruptAgentFlow` 统一所有分支。新增行为优先通过换 Environment 或 Model 完成。MACS 可以把每个 worker 做成 mini 式单一事件循环 + 明确 Protocol，多智能体层只负责任务路由与上下文分包。

### 6. 需避开的坑

- 默认无历史裁剪/摘要，长链路成本和延迟会放大
- "只有 bash"与 MACS 产品化能力错配——结构化 API 场景下过度依赖 shell 可靠性差
- 本地 Environment = 无隔离，不适合自动化场景
- 无持久 shell 语义：`cd`/`export` 不跨步保留
- 权限模型需自研，Cookbook 级正则拦截不是生产级方案
- 多智能体编排不在射程内——只适合当执行核或评测基线

---

## 二、Open SWE (LangChain, 2026-03-17)

**GitHub**: `langchain-ai/open-swe`
**定位**: 面向企业内部编码 Agent 的可组合框架，基于 LangGraph + Deep Agents

### 1. 架构模式

**多 Agent，阶段化图编排。** 三个专职 LangGraph Agent 按顺序协作：**Manager**（入口/路由）→ **Planner**（调研/出计划）→ **Programmer**（沙箱执行），Programmer 内含子 Agent **Reviewer** 形成闭环。2026 年框架叙述统一为 Deep Agent + 子 Agent + 确定性中间件（如错误处理、PR 兜底），本质仍是 LangGraph 上的受控多步工作流 + 子任务隔离。

### 2. 上下文管理策略

核心策略是**不把一切堆进消息历史**：
- **虚拟文件系统工具**：大段中间结果外置到文件/后端
- **子 Agent 隔离**：子任务在独立上下文中完成，降低主线程污染
- **`AGENTS.md`**：仓库根目录配置文件，注入系统提示，承载团队规范，每次运行自动生效
- **来源侧预填充**：在 Agent 开始前组装完整工单/Slack 线程，减少工具调用开销

公开材料未强调 token 级 trim_messages 压缩，更强调文件外置 + 子 Agent 隔离 + 预 hydrate。

### 3. 工具系统设计

**精选自定义工具集（~15 个），非 MCP 为核心。** 包括 `execute`（沙箱 shell）、`fetch_url`、`commit_and_open_pr`、`linear_comment`、`slack_thread_reply` 等。设计哲学是"少而稳、可测试"。权限边界在沙箱与凭据配置，非 MCP 逐工具 OAuth 模型。

### 4. 沙箱与安全

**云侧隔离优先。** 每个任务在独立远程 Linux 沙箱中运行，多提供商可插拔（Modal、Daytona、Runloop 等），也可自实现 backend。中间件承担确定性兜底（如 `ToolErrorMiddleware`、`open_pr_if_needed`）。

### 5. 可窃取的设计亮点

**`AGENTS.md` + 任务来源预填充的双层上下文工程。** 把长期不变的规范固化在仓库根 `AGENTS.md`，在构造系统提示时自动读入；当次任务说明在第一条消息前就拼好。迁移成本最低、收益最稳，直接服务多 Agent 协作时的共同契约。PydanticAI 可在动态 system_prompt 中实现同样效果。

次选：确定性 middleware 做关键步骤兜底（如"确保一定开 PR / 一定落盘"），可用 PydanticAI 的 run hook 或后置校验节点实现。

### 6. 需避开的坑

- 小任务成本过高——完整规划+审查流水线对单行修复不划算
- 集成预设偏"团队协作栈"（Slack/Linear/GitHub），自研 Git 或内网工单需重做触发与路由
- 运维与供应商锁定——多沙箱后端、GitHub App、LangGraph Platform 带来部署成本
- Reviewer/Planner 的质量仍依赖模型与提示，不能替代测试门禁与 CI
- 工具哲学差异——默认小而精，若要广接 MCP 需自行规划工具注册与权限模型

---

## 三、OpenCode (anomalyco)

**GitHub**: `anomalyco/opencode`
**定位**: 120K+ Stars，终端 CLI + 桌面应用 + IDE 扩展的综合编程 Agent

### 1. 架构模式

**多智能体 + 工具循环（ReAct 风格），非图编排。** 分两层：
- **Primary Agent（主智能体）**：用户直接交互，内置 `build`（全工具、改代码）和 `plan`（分析方案、受限操作）
- **Subagent（子智能体）**：通过 Task 工具调用，包括 `general`（综合多步）和 `explore`（只读快速探索）
- **Hidden system agents**：`compaction`（上下文压缩）、`title`、`summary`，自动运行

Build + Plan 不是两个独立程序，而是**权限与目标不同的主对话角色**，子智能体通过子会话实现任务委托。

### 2. 上下文管理策略

**自动压缩 + 修剪工具输出 + 预留 token 缓冲。** 核心机制：
- `compaction: auto` — 上下文满时自动调用隐藏的 compaction agent 摘要/压紧
- `prune: true` — 直接修剪旧工具输出（对话爆炸的最常见源头）
- `reserved` — 为压缩过程预留 token 窗口
- `small_model` — 标题等轻任务用小模型降本
- 子会话树 — 子智能体任务在独立子会话中展开

社区存在 `/compact` 行为不符预期的讨论，稳定性需关注具体版本。

### 3. 工具系统设计

**内置工具 + MCP + 自定义工具 + 插件。** 内置典型编码工具：`read/grep/glob/list`、`edit/write/patch`、`bash`、`webfetch`、`todowrite/todoread`。MCP 支持 local（命令拉起）和 remote（URL + OAuth）。

**权限系统是产品级核心能力：** 三态 `allow/ask/deny`，支持按工具输入做模式匹配（如 bash 命令、edit 路径），规则"最后匹配优先"。额外安全钩：`doom_loop`（重复相同工具输入触发）、`external_directory`（工作区外路径）。按智能体可覆盖全局权限。

**官方明确警告**：MCP 会显著增加上下文与工具描述 token，需谨慎启用。

### 4. 沙箱与安全

**默认本机用户权限，非强隔离沙箱。** `bash` 在项目环境/本机 shell 中执行。安全靠权限 + 人工确认（`ask`）+ 模式/路径级规则。文件变更可通过 snapshot 跟踪回滚。存在过 Web UI XSS → 本地命令执行的安全漏洞记录。社区共识：缺乏强沙箱，常用 Docker 作为外部补偿。

### 5. 可窃取的设计亮点

**Plan/Build 作为一等公民的"主智能体角色切换" + 配套权限默认值。** 用产品交互（切换主智能体）+ 权限默认（plan 更保守）把认知阶段与落地阶段分离。比单纯"提示词里写要先计划"更硬、更可测试。MACS 可映射为：不同 PydanticAI Agent 绑定不同 tool 集合/不同 approval 策略，用显式 handoff 控制并行探索与只读侦察。

### 6. 需避开的坑

- 默认过于宽松的安全假设——MACS 面向自动化应默认更保守（全局 `ask`）
- `bash` 的 shell 组合/重定向可能绕过"命令前缀式"规则
- MCP 工具/schema 很容易撑爆上下文——需按智能体裁剪工具可见性
- 子委托层级带来 UX 与一致性成本——需明确状态回传契约
- 自动 prune/compaction 可能丢掉调试关键证据——需结构化事件日志保底
- snapshot 在大仓库可能慢且占空间

---

## 四、Aider (41K+ Stars, CLI 编程"黄金标准")

**GitHub**: `Aider-AI/aider`
**定位**: 终端优先的 AI pair programming 工具，Git 一等公民

### 1. 架构模式

**单会话 REPL + 可选双模型流水线，非多智能体图编排。**
- 默认 `code` 模式：单模型在读写循环里工作——组装提示 → 模型产出编辑块 → 应用补丁 →（可选）Git 提交
- `architect` 模式：固定顺序的双调用——先 Architect Model 做方案/改动说明，再 Editor Model 生成具体文件级编辑
- `/ask` 模式：只讨论不改文件，内置只读推理通道

**AST 使用**：通过 tree-sitter 从源码提取符号与定义行片段构建 repo map，是语法树级的结构化信息提取。

### 2. 上下文管理策略

**Repo Map + Token 预算排名 + 软限制摘要。**
- **Repo map**：全仓库压缩鸟瞰——文件列表 + 各文件中重要符号/签名片段
- **大仓库裁剪**：在文件依赖图上做 graph ranking，在固定 token 预算（`--map-tokens`，默认 ~1k）内选最相关子图；随会话状态动态调整
- **历史管理**：`--max-chat-history-tokens` 软限制，超出触发摘要（用 weak model）；社区反馈实际上下文有时仍偏大
- **操作式治理**：`/clear`、`/drop`、`/tokens` 监控

### 3. 工具系统设计

**内置编辑协议族，非 MCP 原生。** 核心是多种编辑格式：
- `whole`：整文件回写
- `diff`（SEARCH/REPLACE）：类 merge conflict 标记
- `udiff`：简化统一 diff，减少模型"偷懒"
- `editor-diff` / `editor-whole`：Architect 模式下给 Editor 的精简指令面

Shell 命令执行强调人工确认，不默认全权自动执行。社区有 MCP Server 包装 Aider 的实现，但上游 MCP 集成仍在讨论中。

### 4. 沙箱与安全

**默认本机执行，无内置强沙箱。** 通过 subprocess 调用 Git/测试/linter。提供 Docker 镜像但更偏部署/环境打包。存在 QEMU microVM / exec-sandbox 提案但尚非标配。

**Git 一等公民**：编辑前对已脏文件先单独提交；每次 AI 编辑带说明的自动 commit（可关）；`/undo` 快速回滚；提交信息用 weak model 生成，默认 Conventional Commits。

### 5. 可窃取的设计亮点

**Repo Map + Token 预算排名的上下文产品化。** 把全库理解做成可预算、可排序、随会话状态伸缩的结构化摘要。多智能体场景下可由 orchestrator 统一发"世界模型快照"：共享只读 repo sketch + 按任务子图扩容，而不是让每个子 agent 自由 read_file 堆满窗口。

次选：Architect/Editor 两阶段映射为两个 PydanticAI agent 或图节点——规划与打补丁分离，有利于换"强推理弱编辑"和"强编辑"模型组合。

### 6. 需避开的坑

- 不是多智能体范本——核心是单会话工具，MACS 的并行/争用/消息总线需另行设计
- "历史 token 软限制"不够可靠——需配合显式上下文策略
- 默认无强沙箱——不适合不可信提示或自动化 CI
- Architect 模式每轮两次 LLM 调用——需策略门控决定何时启用
- Git 强假设——非 Git 或 monorepo 子集需更灵活的变更集抽象
- Shell 自动执行与人工确认存在产品预期冲突

---

## 五、PydanticAI 官方文档调研

**版本**: v1.70.0 (2026-03-17)
**文档**: https://ai.pydantic.dev/

### 1. Agent 核心

- `Agent[DepsT, OutputT]` 聚合：指令、工具/toolsets、结构化输出类型、依赖类型、默认模型
- 系统提示：静态 `instructions=` 或动态 `@agent.system_prompt`（接收 `RunContext`）
- 运行方式：`run()` / `run_sync()` / `run_stream()` / `run_stream_events()` / `iter()`
- **依赖注入**：`deps_type=` 声明类型，`run(deps=)` 传入实例，工具/系统提示通过 `RunContext[DepsT].deps` 访问
- **MACS 适用性**：工作区路径、VCS、终端会话、权限策略都可放进 deps

### 2. 工具系统

- 注册方式：`Agent(tools=[...])`、`@agent.tool`（首参可为 RunContext）、`@agent.tool_plain`
- 参数 schema 由函数签名生成，描述从 docstring 提取
- 重试机制：参数校验失败自动生成 RetryPromptPart；工具内可 `raise ModelRetry("...")`
- **MACS 适用性**：读文件/搜索/运行命令用 `@agent.tool` + deps 注入沙箱；危险操作结合 `requires_approval`

### 3. 流式输出

- `run_stream()` 返回 `StreamedRunResult`，用 `stream_text()` 流式消费
- 实现打字机：消费 `TextPartDelta` 的 `content_delta` 直接 write 到 stdout 并 flush
- `run_stream_events()` 异步迭代原始 `AgentStreamEvent`，可观察工具调用/结果
- **注意**：默认下 `run_stream()` 把第一个符合 output_type 的结果视为最终输出，后续工具调用可能不执行；需全程执行时用 `run_stream_events()` 或 `iter()`

### 4. Graph (pydantic-graph)

- 节点为 `BaseNode` 子类，在 `run(ctx: GraphRunContext[State])` 中返回 `NextNode | End[T]`
- **边由返回类型注解表达**，联合类型表示多出口，可自动生成 Mermaid 图
- 状态持久化：`FileStatePersistence`（JSON 文件）、`FullStatePersistence`（内存）、`SimpleStatePersistence`
- 中断后恢复：`load_next()` 取下一待执行快照，结合外部输入构造新节点继续
- **MACS 适用性**：多智能体流水线（规划→实现→审查→测试）用图更清晰，持久化适合长任务和人工介入

### 5. MCP 集成

- 三类客户端：`MCPServerStdio`（子进程+stdio）、`MCPServerSSE`（已弃用）、`MCPServerStreamableHTTP`
- 用 `async with agent:` 管理连接生命周期；MCP 服务器作为 toolset 注册到 Agent
- `FastMCPToolset` 支持 JSON 配置、脚本、URL、进程内 Server 等
- **阿里云 DashScope**：`Agent("alibaba:qwen-max")` 或显式 `AlibabaProvider(base_url='https://dashscope.aliyuncs.com/compatible-mode/v1')`

### 6. 持久化执行

- **DBOS（推荐 MACS 使用）**：轻量级进程内库，状态写入 SQLite/Postgres
  - `DBOSAgent(agent)` 包装后模型请求与 MCP 通信自动为 DBOS step
  - **限制**：workflow 内不支持 `run_stream()`，需用 `event_stream_handler` + `DBOSAgent.run()`
  - deps 与工具输出需可 pickle
- **Temporal**：企业级，将 I/O 下沉为 Activity，工作流保持确定性

### 7. Human-in-the-Loop

- **延迟工具（Deferred Tools）**：运行以 `DeferredToolRequests` 结束，携带 approvals/calls 列表；下一轮用原历史 + `DeferredToolResults` 继续
- 固定审批：`@agent.tool(requires_approval=True)`
- 动态审批：工具内 `raise ApprovalRequired`
- MCP toolset：用 `ApprovalRequiredToolset` 按工具名/参数决定是否审批
- 审批结果：`ToolApproved`（可 override_args）/ `ToolDenied`（可附 message）

### 8. Evals (pydantic-evals)

- 代码优先：Dataset、Case、Evaluator、Experiment 均在 Python 中定义
- 评估器：内置类型匹配 + 自定义 Evaluator + LLM Judge + 基于 OTel Span 的评估
- **MACS 适用性**：可对"是否正确调用编辑工具""是否遵守目录约束"等建库评测

### 9. 模型支持

- 支持 OpenAI、Anthropic、Gemini、Bedrock、Ollama、LiteLLM、OpenRouter、**Alibaba Cloud** 等
- OpenAI 兼容 API：`OpenAIChatModel` + `OpenAIProvider` + `base_url`
- DashScope：环境变量 `DASHSCOPE_API_KEY`；中国区 base_url `https://dashscope.aliyuncs.com/compatible-mode/v1`
- 多供应商可用 FallbackModel 模式

---

## 六、跨项目对比总结

| 维度 | mini-swe-agent | Open SWE | OpenCode | Aider |
|------|---------------|----------|----------|-------|
| **架构** | 单 Agent 线性循环 | 多 Agent 图编排 | 多 Agent 工具循环 | 单 Agent + 可选双模型 |
| **上下文管理** | 无（依赖模型窗口） | 文件外置 + 子 Agent 隔离 | 自动压缩 + prune | Repo Map + Token 预算 |
| **工具系统** | 几乎只有 bash | 精选 ~15 个自定义 | 内置 + MCP + 插件 | 内置编辑格式族 |
| **沙箱** | 多后端可插拔 | 云侧隔离优先 | 本机 + 权限系统 | 本机 + Git 保护 |
| **MACS 最佳借鉴** | Protocol 抽象 + 异常控制流 | AGENTS.md 上下文工程 | Plan/Build 角色切换 + 权限 | Repo Map Token 预算排名 |

---

## 七、对 MACS 的综合建议

基于以上调研，以下是对 MACS 各阶段的具体建议：

### Phase 0-1 应吸收

1. **mini-swe-agent 的 Protocol 极简主义**：Agent/Model/Environment 三层解耦，用 PydanticAI 的 `deps` + `@agent.tool` 天然对应
2. **Aider 的 Repo Map 思想**：在 Phase 1 就为 Agent 提供仓库结构摘要而非让其盲目 `read_file`
3. **OpenCode 的自动 compaction**：Phase 1 M1.3 上下文压缩测试可参考其 `prune` + `compaction agent` 双机制

### Phase 2 应吸收

4. **Open SWE 的 `AGENTS.md`**：将团队规范/项目约定固化为文件，在系统提示中自动注入
5. **OpenCode 的权限模型**：`allow/ask/deny` 三态 + 模式匹配，直接对标 PydanticAI 的 `requires_approval`
6. **Aider 的编辑格式族**：Phase 2 M2.1 精准编辑可参考 SEARCH/REPLACE diff 格式

### Phase 3 应吸收

7. **Open SWE 的 Manager/Planner/Programmer 分工**：直接映射为 PydanticAI Graph 节点
8. **OpenCode 的 Plan/Build 角色切换**：不同 Agent 绑定不同 tool 集合和 approval 策略

### 需要 MACS 自研的（竞品都没做好）

- **真正可靠的上下文压缩**：所有竞品要么没有（mini）、要么社区反馈不稳定（OpenCode）、要么只是软限制（Aider）
- **MCP 工具的 token 管理**：OpenCode 明确警告 MCP 撑爆上下文，但没给出好方案——这正是我们 M2.2b 懒加载的价值
- **结构化事件日志 + 可审计执行记录**：所有竞品的安全审计都偏弱，MACS 的可观测性前置是真正的差异化优势

---

*调研完成。以上结论直接服务于 MACS v2.1 的开发决策，如需深入某个项目的具体实现细节，可随时补充调研。*
