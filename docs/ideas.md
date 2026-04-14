# Pano 点子与讨论记录

**类型**：Living Document（讨论纪要，不是设计文档）
**维护方式**：每次重要讨论后，记录新点子、分歧、待验证假设、被推迟但值得追踪的方向。

---

## 2026-03-31：Seed 2.1 大规模优化

### 真机使用发现的核心问题

通过实际交互测试（`pano chat` + evolve），暴露出 20+ 个产品级问题：

1. **bash_tool 致命崩溃**：LLM 发送引号不闭合的命令 → `shlex.split` 抛 `ValueError` → 整个 chat session 崩溃
2. **Reviewer 微调路径错误**：Reviewer 输出 `src/pano/genome/compress.py` 但 workspace 是 `genome/`，edit_file 找不到文件
3. **进化 agent 路径迷失**：agent 尝试 `genome/compress.py` 而非 `compress.py`，浪费大量 turn
4. **进化 agent 过度 bash**：修复阶段盲目运行 30+ bash 命令寻找文件，消耗 token
5. **evolve trigger 误触发**："我的进化论" 中的 "进化" 子串也会触发进化
6. **Chat 无 Pano: 前缀**：agent 回复和工具调用视觉上无法区分
7. **Chat 崩溃不恢复**：evolution 失败通过异常传播到 CLI，杀死整个会话
8. **duckduckgo_search 废弃警告**：RuntimeWarning 直接打印到控制台

### 关键设计决策

**Reviewer 角色重定位**：从 "代码审阅者"（rework 循环过重）变为 "规划师 + 质量门"
- **前置规划**：接收 hint → 分析代码全景 → 输出结构化任务计划 → 交给 coder
- **后置审阅**：单轮制，pass / tweak(一次) / reject。不再打回重做
- **认知**：Reviewer 本质是利用更强模型（plus）的知识来指导 flash 模型的执行，不是流程阻碍

**Evolution prompt 核心改进**：
- 明确告知 "所有路径都是相对于 genome/ 的"，给出正确/错误示例
- 明确 "不要手动跑 pytest，系统自动运行"
- 警告 "bash 命令引号必须闭合"

### 值得追踪的方向

- Reviewer plan 的质量目前未量化评估，需要在后续进化中观察
- web_search 在国内网络环境下可靠性存疑，可能需要备选搜索引擎
- Chat session 的 token 消耗目前只在 work 模式显示，chat 模式需要添加

---

## 2026-03-31：Seed 2.0 全面重构完成

### 重构成果

1. **step/Session 架构验证了"分层复用"假设**：run() 和 chat() 共用 step()，evolver 也可以创建独立 Session
2. **Reviewer agent 引入了独立审阅视角**：与进化 agent 的对话历史完全隔离，避免"自己审自己"的盲区
3. **跨对话记忆为长期进化提供了连续性**：agent 不再每次从零开始，能看到历史工作和进化摘要
4. **Web search 工具扩展了进化的信息来源**：agent 在进化时可以查阅最佳实践和开源实现
5. **对话模式为交互式进化铺路**：用户可以在对话中直接触发进化，缩短反馈循环

### 架构反思

- **Session 的 on_text 回调模式足够灵活**：CLI、测试、evolver 都能各自提供不同的回调
- **Reviewer 的 JSON 解析需要极其鲁棒**：LLM 返回的 JSON 格式千变万化，_extract_json 的三层尝试策略是必要的
- **memory.jsonl 的 append-only 模式简单可靠**：但长期来看需要摘要和淘汰机制
- **config.toml 的 reviewer 配置段为"进化配置"开了先河**：未来可以考虑更多运行时可调参数

### Phase 0 新增考虑

- Reviewer 模型选择的自适应（根据进化复杂度动态选择 flash/plus）
- 记忆的选择性加载（不是所有记忆都与当前任务相关）
- Reviewer 的评审标准本身也应该是可进化的
- 对话模式中的进化应该支持 "partial evolve"（只改指定文件）

---

## 2026-03-31：Seed 实验完成 — 结果分析与 Phase 0 预研

### Seed 实验结论

1. **手写 loop + LiteLLM + MACS 工具层**路线完全可行：52 个测试全绿，agent 能完成编程任务也能进化自己
2. **铁律机制有效**：gen1~gen3 因 pytest 失败自动回滚，gen4/gen5 通过后自动 commit
3. **自我认知 prompt 对进化质量影响显著**：告知 LLM "这是你自己的代码" 后，修改更精准、更保守
4. **多轮修复机制必要**：初版一次失败即回滚太激进，改为最多 3 次尝试后成功率提高
5. **模型选择影响成本**：qwen3.5-flash 单次进化约 57K input tokens，相比 qwen-plus 大幅降低成本

### 前沿调研（2026.03.31）

| 项目/论文 | 关键发现 | 对 Pano 的启发 |
|-----------|---------|---------------|
| **yoyo-evolve** (Rust, 2026.03) | 24 天从 200 行进化到 31000+ 行，1346 个测试。每天 1 commit | 验证了"一天一进化"的可行性。我们可以尝试自动化定时进化 |
| **recursive-improve** (2026.03) | 捕获每次 LLM 调用 trace，自动分析失败模式并生成改进提案 | 进化不应只看代码，还应分析 **调用日志中的失败模式** |
| **SICA** (Robeyns, 2025) | 同一 agent 既工作又自改，SWE-bench 17~53% 提升。Docker 容器化 | 最直接的对标。Phase 0 应引入 Docker 沙箱隔离 |
| **OpenHands SDK** (2025.11) | CodeAct 范式（agent 直接生成并执行代码），事件溯源状态管理 | 事件溯源比我们的 JSONL 更结构化，值得考虑 |
| **MemEvolve** (2025.12) | 记忆系统本身也进化（不只是记忆的内容），12 种记忆架构对比 | compress.py 只是开始——记忆架构应该是核心进化对象 |
| **All-Mem** (2025) | 非破坏性记忆合并（Split/Merge/Update），保留证据可追溯 | 对比我们的粗暴滑动窗口压缩，这是正确方向 |
| **Constitutional Memory** (2026.03) | 记忆作为可检查的、策略治理的基础设施 | 与我们的"宪法"概念一致，但更深——宪法也应治理记忆 |

### Phase 0 设计预想（我的想法）

1. **Docker 沙箱执行**：Seed 用 subprocess 够了，但正式阶段 agent 必须在容器内进化，防止污染宿主环境。可参考 SICA 的 Docker 方案。

2. **调用 Trace 分析驱动的进化**：当前进化只看源码和日志。应该捕获 agent 的完整 tool_call 链，分析哪些模式低效（例如 edit_file 频繁失败），自动生成进化 hint。这是 recursive-improve 的核心思想。

3. **记忆架构进化**：compress.py 是 Pano 的"海马体"。现在只有滑动窗口，但 MemEvolve 证明记忆架构本身可以进化。Phase 0 可以：
   - 把压缩策略接口化（Strategy 模式）
   - 让 agent 自己选择和切换压缩策略
   - 用工作日志中的成功/失败作为信号

4. **进化评估体系**：Seed 阶段用"你的眼睛"做 benchmark 是对的。但 Phase 0 需要半自动评估：
   - 给定一组标准任务（mini SWE-bench）
   - 进化前后各跑一遍
   - 自动统计成功率、token 消耗、轮次

5. **自动化进化调度**：从"人类手动 `pano evolve`" 到 "cron 每天自动进化 + 人类审阅"。这是 yoyo-evolve 的模式。

6. **告知 LLM 自身的完整架构**：Seed 验证了自我认知 prompt 有效。Phase 0 应进一步：
   - 不只说"这是你的代码"，还要说"这是你的进化历史"
   - 让 agent 看到自己的 SWE-bench 分数趋势
   - 给 agent 读自己过去的进化日志并总结经验

7. **宪法渐进开放**：Seed 硬保护 core/，Phase 0 可以逐步放开：
   - 先开放 config.py（让 agent 调整自己的参数）
   - 再开放 cli.py（让 agent 添加新命令）
   - constitution.py 是最后一道防线

---

## 2026-03-30：第五轮 — PydanticAI 调研 + 正式方案

### PydanticAI 调研要点

1. **MACS 选用原因**：类型安全工具注册（@agent.tool + RunContext）、结构化输出验证（TaskPlan）、依赖注入（AgentDeps）、流式输出（run_stream）、history_processor 上下文压缩、多模型支持、Graph 图编排
2. **LiteLLM 也有 tool calling**：OpenAI 格式统一 100+ 提供商；支持 parallel function calling；有 JSON schema 验证；但不提供类型推断和自动重试
3. **关键差异**：PydanticAI 的价值在于把 Python 类型系统和 LLM 交互打通（函数签名 → 自动生成 schema，返回值 → 自动验证）；手写 loop 需要手动做这些，但代码完全显式
4. **结论**：当前不用。PydanticAI 的抽象层（Agent 类、RunContext、ModelMessage、装饰器）会增加 LLM 修改自身代码时的认知负担。手写 loop 更透明、更可进化。但未来可以引入，LiteLLM 和 PydanticAI 兼容

### 正式方案 vs 讨论稿的变化

- 新增：PydanticAI 调研结论和对比分析（§2.2）
- 新增：完整的 agent loop 代码示例（§4.1）
- 新增：工具 schema + dispatch 完整实现（§4.2）
- 新增：compress.py 完整实现 + "故意简陋"的设计意图说明（§4.3）
- 新增：evolver.py 核心逻辑（§4.4）
- 新增：constitution.py 铁律实现（§4.5）
- 新增：CLI 设计（§7）
- 新增：配置文件样例（§9）
- 新增：自审视（§10）

---

## 2026-03-30：第四轮 — MACS 代码审阅与 Seed 设计修订

### MACS 代码审阅关键发现

1. **PydanticAI 耦合度比预想的深**：Agent/RunContext/capture_run_messages/UsageLimits/ModelMessage 贯穿整个系统。手写 loop 需要替换这些，但工具层完全独立。
2. **工具实现是纯函数**：bash_tool/read_file_tool/write_file_tool/edit_file_tool 都是 `async def → ToolResult`，零框架依赖，可以原样移植。
3. **edit_file 三级匹配非常成熟**：精确匹配 → 缩进容差 → 相似片段反馈，经过 L10 级别实战验证。
4. **系统提示词工程量大**：意图判断、工作流程、核心纪律、重构标准流程、工作记忆——这些都是实战打磨出来的，值得参考。
5. **CompactionProcessor 与 PydanticAI 深度耦合**：依赖 ModelMessage/ModelRequest/ModelResponse 类型系统。Pano 需要自己实现压缩，但可以参考策略。
6. **AgentRunner 698 行**：包含工具注册、门控、lint 检查、后置验证、续跑等。Pano 的 agent loop 目标 ~30 行核心，其余能力由 agent 自己进化出来。

### Dx 反馈要点

1. **初始能力不能过弱**：seed 应该是基本可用的 coding agent，不是玩具
2. **跨版本记忆**：进化日志（evolution.jsonl）解决失忆问题
3. **实验心态**：这是正式阶段前的实验，为后续开发积累经验

### 设计修订

- 新增：直接复用 MACS 工具实现层（tool_impl/ 目录）
- 新增：进化日志（logs/evolution.jsonl）作为跨版本记忆
- 新增：list_dir 工具（MACS 有，之前漏了）
- 调整：genome/ 初始结构增加 tool_impl/ 子目录（存放移植的工具）

---

## 2026-03-30：第三轮 — 认知修正与播种讨论

### Dx 的关键修正

1. **设计导向 ≠ 产品目标**：问题求解是远方灯塔，自进化 coding agent 才是当下要做的工程
2. **相信 LLM**：不要过度限定，不要过度依赖指标。初期你的眼睛就是 benchmark
3. **不锁定未来**：阶段规划不是现阶段能敲定的，保证绝对灵活性
4. **宪法可修宪**：铁律是暂时保护，不是永久枷锁
5. **复杂度是进化的前提问题**：模块化/清晰/可扩展/可解释不是审美，是 LLM 能否理解和修改代码的前提

### TL 的设计判断

1. **手写 loop 而非框架**：agent 要改自己的代码，代码越简单越好改。PydanticAI 的抽象增加了 LLM 理解自身的认知负担
2. **genome/ 不预设结构**：让 agent 自己决定如何组织代码。结构本身也是进化对象
3. **铁律极少（4条）**：可回滚、能跑、能自检、不碰保护区。其余信任 LLM
4. **不区分 meta-agent**：SICA 验证了同一个 agent 既工作又进化的路线
5. **LiteLLM 做 API 统一**：不侵入 agent 逻辑，换掉只需改一个函数

### 业界参考新增

| 项目 | 发现 |
|------|------|
| A-Evolve (2026.3) | Agent Workspace 结构（manifest + prompts + skills + tools + memory）；Mutation Engine 直接修改文件；git-tag 每次变异 |
| SICA | 同一个 agent 既执行任务又改自己；17-53% 性能提升 |
| Geneclaw | 5 层 Gatekeeper；append-only JSONL 审计；dry-run 默认 |
| SMAS 架构 | Lyapunov 稳定性约束防止修改发散；原子性应用 + 审计 |
| 40 行 agent loop | 手写 while 循环覆盖 80% 生产 agent 场景 |

---

## 2026-03-30：项目启动讨论

### 关键洞察

1. **Coding 能力 ≈ 自改进能力**：DGM 在 SWE-bench 上从 20% 到 50%
2. **每次只改一处**比一次改十处可靠得多
3. **最终最好的 agent 的进化路径上有两次性能下降**——hill-climbing 不够
4. **规范而非实现才是稳定的工件**
5. **自进化三难困境**：隔离系统不可能同时持续进化 + 完全隔离 + 安全不变

### 从 MACS 继承的核心经验

- 确定性 Middleware 比提示词可靠 100 倍
- tool_call/tool_return 配对切分是上下文压缩的隐蔽地雷
- edit_file 三级匹配将 token 消耗降低 60-80%
- 基建必须先于业务
- 4 工具起步，评测驱动扩展

### 被推迟的方向

- **存档树 / MAP-Elites**：生长阶段再考虑
- **Docker 沙箱**：subprocess 起步，需要时再引入
- **多模态能力**：当前聚焦文本/代码
- **自动进化循环**：初期人类触发，后续再自动化

---

## 2026-03-31：Seed 2.2-2.9 三角色架构 + E2E 验证

### 核心发现

1. **行为逻辑增强 vs 输出美化**：前者成功率 100%（5/5），后者成功率 0%（0/3）
   - 成功：web_search fallback、空响应防御、bash 排序、read_file 截断、edit_file diff
   - 失败：list_dir 人类可读大小（3次）、compress.py token 估算（1次）
   - 启示：改变"做什么"比改变"怎么显示"更安全

2. **自我反思引导的效果**：从 Gen6 开始，Agent 明确引用过去的成功/失败模式
   - Gen6 的 planner："过去三次失败均源于对工具输出格式的表面增强"
   - Gen9 的 planner："Gen4/Gen5 连续两次因输出美化失败"
   - 结论：反思引导让 Agent 具备了"避免重复错误"的能力

3. **Reviewer tweak 的双刃剑**：Gen5 的 tweak 引入了 SyntaxError
   - 解决方案：apply_tweaks 后自动 compile() 语法检查
   - 启示：任何自动修改代码的环节都需要安全网

4. **三角色协作模式**：Sage 提供洞察、Reviewer 把控质量、Coder 执行修改
   - Sage 的进化历史分析能力超出预期
   - Reviewer 的 planner 角色比 gate 角色更有价值

---

## 2026-03-31 ~ 04-02：Seed 2.95–2.99 四角色分层 + 认知护栏

### 架构演进的关键认知

1. **四角色分层 > 三角色扁平**（v2.95）
   - Sage → Chat Agent：从"对话智者"升级为"LLM 驱动的意图理解与调度中枢"
   - Reviewer 中的 plan() → 独立 Planner：规划和审阅是本质不同的认知过程，不应耦合
   - 关键发现：Chat Agent 用 JSON 结构化 action 做调度，比正则表达式路由准确得多

2. **保护区开放是进化的必要条件**（v2.96）
   - 从"genome/ 可改"到"src/pano/ 全可改"是一次信任跃升
   - 仅保留 tests/ 和 pyproject.toml 保护——这是最小安全边界
   - 结果：Coder 能力空间大幅扩展，但也暴露了更多失败模式

3. **死循环是自进化系统的头号杀手**（v2.97–2.99）
   - 三种死循环类型：空 LLM 响应重试、重复工具调用、read_file 预算耗尽
   - 核心教训：**仅靠 prompt 无法防止死循环**。必须有代码级的检测和熔断
   - v2.99 的认知护栏是对这个教训的系统性回应

4. **诊断能力比修复能力更重要**（v2.99）
   - 加入 coder_diagnostics 后，失败的进化也产生了有价值的信息
   - tool_distribution、has_edit、failure_reason 让失败模式变得可分析
   - 启示：系统应该首先能"说清楚发生了什么"，然后才能有效修复

### v2.95–2.99 的技术决策反思

| 决策 | 效果 | 反思 |
|------|------|------|
| Chat Agent LLM 意图理解 | 好。准确率远超正则 | 成本略增，但值得 |
| Planner 从 Reviewer 独立 | 好。职责清晰 | Planner prompt 质量决定进化上限 |
| 保护区精简到最小 | 双刃剑。能力扩展但风险增大 | 需要更强的 Reviewer 来补偿 |
| 工具预算 40 次 | 好。有效限制资源消耗 | 可能需要按任务复杂度动态调整 |
| 8 种认知护栏 | 理论上好，待验证 | 可能有误报，需要 E2E 数据调优阈值 |
| 早期 no_edit 退出 | 好。避免浪费重试机会 | 简单有效的优化 |

### 前沿调研摘要（2025.11–2026.04）

详细调研在上次对话中完成，关键项目：
- **Live-SWE-agent**：跨 session 持久进化，"self_improve" 命令
- **SEMAG**：语义感知自进化，运行时动态创建新工具
- **ReVeal**：验证驱动，分离验证器与执行器
- **mini-SWE-agent**：极简 agent 架构参考（<200 行核心 loop）
- **死循环防护最佳实践**：call budget + 重复检测 + 渐进式警告

---

## 2026-04-14：Seed 3.0 规划讨论

### Seed 3.0 的本质定义

Seed 3.0 是 Seed 阶段的**最后一个版本**——实验阶段的毕业考。

2.99 → 3.0 的跨越不是"再加 50 个 feature"，而是回答一个根本问题：
**这个系统有没有做到"可靠的自进化"？**

Seed 的全部意义在于验证"coding agent 自进化"的可行性。1.0 证明了"能改"，2.x 证明了"改了有防护"，3.0 需要证明的是"**改了会变好**"——不是偶尔变好，而是在合理的成功率下可重复地变好。

### 3.0 的方向预想

优先级从高到低：

1. **结构重构 + E2E 验证**：还清技术债务，用真实数据证明 v2.99 的护栏有效
2. **跨进化失败模式记忆**：系统自动记住"哪类修改容易失败"并在下次规避
3. **Plan 验证**：Reviewer 在 Coder 执行前审阅 Planner 方案
4. **E2E 测试框架**：结构化的进化实验流程，不再纯手工
5. **毕业评估**：定义"Seed 毕业"的明确标准并达到它

被推迟到 Phase 0 的方向：
- Docker 沙箱
- 自动化进化调度
- Runtime 自工具创建
- 语义化记忆系统
- 动态模型选择
