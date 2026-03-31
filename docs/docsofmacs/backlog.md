# MACS 遗留问题与技术债务（Living Document）

**维护规则**：发现问题即追加，解决后标注日期和解决方式，不删除条目。

---

## 未解决

### B-001：cost.py 模块命名与职责扩展
- **来源**：Phase 0 M0.4
- **描述**：设计文档原定 `logging.py`，实际为避免标准库冲突改名 `cost.py`。当前只覆盖 LLM 调用日志。Phase 1 引入 tool_call、error 等更多日志类型时，需要评估是否拆分为 `cost.py`（纯成本）+ `events.py`（事件日志）。
- **优先级**：低（Phase 1 开始时评估）

### B-002：重试机制未覆盖 API 层 429 Rate Limit
- **来源**：Phase 0 M0.5
- **描述**：`retry.py` 的 `RETRYABLE_EXCEPTIONS` 只包含 `ConnectionError`、`TimeoutError`、`OSError`。PydanticAI 的 `ModelRetry` 异常和 HTTP 429 Rate Limit 响应未专门处理。Phase 1 跑长任务时可能暴露。
- **优先级**：中（M1.2 Agent Loop 实现时处理）

### B-003：DeepSeek 备选模型冒烟测试未实际执行
- **来源**：Phase 0 M0.2
- **描述**：`DEEPSEEK_API_KEY` 未配置，冒烟测试 `pytest.skip()` 跳过。Token 用量字段完整性未验证。C 老师建议不急于补齐，Phase 1 评测时再做。
- **优先级**：低（Phase 1 M1.4 评测时补齐）

### ~~B-004：write_file 工具需记录写入模式~~ ✅ 已解决
- **来源**：Dx 指示（Phase 1 规划讨论）
- **描述**：M1.1 的评测中应记录 Agent 使用 write_file 时是全文重写还是局部修改。
- **解决方案**：`write_file_tool` 的 metadata 中记录 `write_mode`（create/overwrite）和 `changed_ratio`。
- **解决日期**：2026-03-20（M1.1）

### ~~B-005：M1.2 验收需记录"Agent 跳过测试次数"~~ ✅ 已解决
- **来源**：C 老师 Review（Phase 1 设计文档）
- **描述**：纠错循环中 Agent 可能跳过测试直接声称"已完成"。
- **解决方案**：`_extract_tool_trace` 中统计 write_file 后无 bash(pytest) 的次数，CLI 输出和验收日志中均展示。5 次验收中 2 次各出现 1 次跳过。
- **解决日期**：2026-03-20（M1.2）

### ~~B-006：M1.3 Token 估算方法需明确~~ ✅ 已解决
- **来源**：C 老师 Review（Phase 1 设计文档）
- **描述**：三层压缩的触发条件依赖"估算当前 token 数"，但 PydanticAI 的 `result.usage()` 只返回单次调用的 Token 数，不含累计上下文。需用 tiktoken 本地估算或自维护累计计数器，否则压缩永远不触发。
- **解决方案**：采用字符数 / 1.5 的轻量估算（中英文混合偏保守），通过 PydanticAI 原生 `history_processors` 机制在每次模型请求前自动触发。不引入 tiktoken 依赖，精度足够触发压缩决策。
- **解决日期**：2026-03-20

### B-008：压缩第二层 LLM 摘要待 M1.4 评测数据驱动补充 — ✅ 已解决
- **来源**：Dx 指示（M1.3 完成后）
- **描述**：当前压缩策略只有 prune + truncate 两层，缺少 LLM 摘要层。
- **解决方案**：M2.1 实现了完整的 LLM 摘要层（Layer 2），使用独立的 summarize_agent 在 prune 后仍超过 compact 阈值时调用 LLM 生成结构化摘要。采用 PydanticAI 官方推荐的 async history_processor 模式。
- **解决日期**：2026-03-20

### ~~B-007：M1.4 评测结果需 JSONL 持久化~~ ✅ 已解决
- **来源**：C 老师产品建议（Phase 1 设计文档）
- **描述**：评测结果应以 JSONL 格式落盘到 `logs/evals/`，支持跨版本对比和回归检测。与 Phase 0 日志系统保持一致。
- **解决方案**：`tests/evals/run_evals.py` 中 `save_results()` 函数将 `EvalResult` 以 JSONL 格式写入 `logs/evals/eval_YYYYMMDD_HHMMSS.jsonl`。
- **解决日期**：2026-03-20（M1.4）

### ~~B-011：config.py `model` 字段名与 Pydantic 冲突~~ ✅ 已解决
- **来源**：M1.4 评测模型切换时发现
- **描述**：`MacsConfig` 的 `model` 字段名与 Pydantic BaseModel 内部保留名冲突，导致 pydantic-settings 从 `.env` 文件加载时该字段被忽略（环境变量覆盖正常）。
- **解决方案**：字段名改为 `llm_model`，设置 `alias="model"` + `populate_by_name=True`。`.env` 中变量名改为 `MACS_LLM_MODEL`。
- **解决日期**：2026-03-20

### ~~B-009：L3 评测成功率低（40%）— pytest 环境问题~~ ✅ 已解决
- **来源**：M1.4 评测结果（qwen3-max 首轮）
- **描述**：qwen3-max 在 L3 上成功率仅 40%，Agent 在 workspace 中执行 pytest 时浪费大量轮次。
- **解决方案**：切换到 qwen3.5-flash 后 L3 成功率 100%（5/5）。问题归因于 qwen3-max 的 tool calling 效率较低，而非系统架构缺陷。
- **解决日期**：2026-03-20

### ~~B-010：L3/L5 评测数据不完整 — API 欠费中断~~ ✅ 已解决
- **来源**：M1.4 评测运行
- **描述**：阿里云 Qwen3-Max API 因账户欠费中断。
- **解决方案**：切换到 qwen3.5-flash（Dx 提供 100 万额度），完成全部 6 级 × 5 次 = 30 次评测，100% 成功率。
- **解决日期**：2026-03-20

### B-013：Agent 思考过程不透传，用户体验割裂
- **来源**：Dx 实测（Phase 1 收尾）
- **描述**：Agent 闷头干 15 轮工具调用，用户只看到 `tool bash ... OK/FAIL`，最后蹦出"任务完成"。不知道 Agent 在想什么。
- **计划解决**：M2.1 系统提示词要求 Agent 每次工具调用前说明意图；M2.4 UX 全面升级
- **优先级**：高（M2.1）

### B-014：Agent 全文重写问题 — ✅ 已解决
- **来源**：Phase 1 评测数据
- **描述**：write_file 的 changed_ratio 接近 100%，Agent 修改 1 行代码却重写整个文件。
- **解决方案**：M2.2 实现 edit_file 工具（SEARCH/REPLACE 三级匹配），系统提示词强制 Agent 优先使用。
- **解决日期**：2026-03-20

### B-012：Ollama 本地模型评测 — 已取消
- **来源**：Dx 指示（Phase 1 后期）
- **描述**：尝试用 Ollama 本地模型（qwen3:4b）替代云 API 以降低开发测试成本。实测发现 4B 模型 tool calling 能力不足，推理速度也不理想。
- **处置**：Dx 决定取消本地模型方案，继续使用阿里云 API。已清理 Ollama 模型和相关代码。
- **取消日期**：2026-03-20

### B-015：MACS.md 注入截断阈值可能需调优
- **来源**：M2.3 实现
- **描述**：当前 MACS.md 截断阈值为 3000 字符。对于大型项目规范可能不够，需要根据实际使用数据调优。
- **优先级**：低（Phase 3 评估）

### B-016：Docker 可选沙箱 — 显式推迟
- **来源**：原定 Phase 2 M2.5，C 老师 Phase 2 Review 指出被默默跳过
- **描述**：Phase 2 设计文档中原定包含 Docker 可选隔离模式（用户装了 Docker 自动使用容器隔离，没装则退回 subprocess + 安全警告）。实际开发中因优先级判断推迟，但未在报告中显式声明。当前安全模型仍停留在命令白名单 + 路径校验阶段。
- **计划解决**：Phase 3 或 Phase 4
- **优先级**：中

### B-017：MCP 工具协议迁移 — 显式推迟
- **来源**：原定 Phase 2 M2.2，TL 决策推迟到 Phase 3
- **描述**：当前 4+1 个手写工具运行良好（Phase 1 评测 100%），但 Phase 3 多智能体编排需要标准化工具协议。OpenCode 警告"MCP 会显著增加上下文与工具描述 token"，需要在 Phase 3 的 Lazy Tool Discovery 中一并解决。
- **计划解决**：Phase 3
- **优先级**：高（Phase 3 必做）

### B-018：用户体验系统性打磨未完成
- **来源**：C 老师 Phase 2 Review
- **描述**：Dx 在 Phase 1 末尾提出的三个核心体验问题（流式输出卡顿感、Agent 过程不透明、输出不像在和用户说话）没有系统性解决。`/status`、`/diff` 做了，但思考透传的实际遵从率未验证，进度感知（进度条/阶段提示）未实现。
- **计划解决**：Phase 3 的 UX 打磨 Sprint
- **优先级**：高

### B-013：Agent 思考过程不透传 — ⚠️ 部分解决
- **来源**：Dx 实测（Phase 1 收尾）
- **描述**：M2.1 系统提示词要求 Agent 每次工具调用前说明意图。但"要求"不等于"遵从"，实际遵从率未验证。需要在评测中统计 Agent 是否真的在工具调用前输出了意图说明。
- **当前状态**：提示词层面已实现，行为层面待验证
- **优先级**：中（评测数据驱动）

### B-019：tree-sitter 对 Python 3.12+ 新语法的兼容性
- **来源**：Phase 3 Design 1
- **描述**：tree-sitter-python 可能对最新语法特性（如 PEP 695 泛型、PEP 701 f-string）解析不完整。需要在实现时验证。
- **缓解**：解析失败的文件退化为"无符号信息"，不影响其他文件。
- **优先级**：低（实现时验证）

### B-020：Agent 是否主动使用代码理解工具
- **来源**：Phase 3 Design 1
- **描述**：新增的 get_symbols / find_references / get_dependencies 工具需要 Agent 主动调用。如果 Agent 习惯直接 read_file 而不用新工具，收益为零。需要在评测中监控工具使用率。
- **缓解**：系统提示词强引导 + 项目骨架暗示 + 评测指标追踪
- **优先级**：高（M3.1 评测时重点关注）

### B-021：预算门控 ✅ 已实现
- **来源**：M3.2 实现
- **描述**：`cost_budget_usd` 运行时自动熔断已在 Agent Loop 中实现。累计成本超限后自动终止任务并记录 GateEvent。
- **状态**：已解决

### B-022：L8-L10 评测任务尚未实际运行
- **来源**：M3.1+M3.2 完成
- **描述**：三个新评测任务已创建并注册，但尚未执行实际的 LLM 评测运行。需要在"单体 2.0 基线"评测中运行。
- **更新**：L9/L10 已升级为高复杂度（L9: 7文件仓库系统23项测试, L10: 700行电商系统→8模块拆分58项测试）
- **优先级**：高（下一步骤）

### B-023：bash 工具非零退出码不再前缀 "ERROR:"
- **来源**：ToolResult FAIL 误判修复
- **描述**：bash 返回非零时改为输出 stdout+stderr+exit code，不再加 "ERROR:" 前缀。`_extract_tool_trace` 判定也从内容嗅探改为仅对 `GATE_BLOCKED:` 标记失败。需观察是否有副作用。
- **优先级**：低（观察期）

### B-024：CodeIndex 多行 import 解析
- **来源**：M3.1 优化
- **描述**：`_extract_imports` 已支持 `from x import (\n  a,\n  b\n)` 形式的多行导入。但尚未支持 `import x; import y` 单行多 import 或反斜杠续行。
- **优先级**：低

### B-025：write_file 后 edit_file 被 pre_edit_read_check 拦截 ✅ 已修复
- **来源**：L10 三次执行记录分析
- **描述**：Agent 用 write_file 新建模块后 lint 报错 → 尝试 edit_file 修复 → 被门控拦截。原因：write_file 不注册 `_read_files`。三次运行合计被拦截 9 次，浪费大量轮次。
- **解决方案**：write_file 成功后自动将文件路径注册到 `_read_files` 集合。
- **解决日期**：2026-03-20

### B-026：Agent "重写"而非"精确复制"源代码
- **来源**：L10 三次执行记录分析
- **描述**：重构任务中 Agent 凭记忆重写代码而非从源文件精确复制，导致枚举值、阈值常量、API 签名错误。三次运行中每次都因此浪费 10+ 轮次修复自己引入的错误。
- **缓解**：系统提示词新增"重构/拆分文件标准流程"章节，强制要求精确复制。
- **优先级**：高（需持续观察提示词效果）

### B-027：bash 命令白名单过窄
- **来源**：L10 三次执行记录分析
- **描述**：Agent 需要 grep 搜索测试文件中的函数签名，被白名单拒绝后被迫用 `python -c "import re; ..."` 替代，浪费 token。
- **解决方案**：白名单新增 grep, head, tail, wc, find, sort, diff。
- **解决日期**：2026-03-20

### B-028：read_file 默认 limit 过低
- **来源**：L10 三次执行记录分析
- **描述**：默认 200 行限制导致 481 行源文件和 414 行测试文件各需 2-3 次 read_file 才能读完，浪费 4-6 个 tool call。
- **解决方案**：默认 limit 从 200 提升到 500。
- **解决日期**：2026-03-20

### B-029：评测 per-task max_turns 配置
- **来源**：L10 三次执行记录分析
- **描述**：L10 需要 ~35 次有效 tool call，加上被拦截和浪费的轮次，30 轮限制导致 2/3 次超时失败。
- **解决方案**：TASK_REGISTRY 支持 per-task `max_turns` 字段。L9 设为 40，L10 设为 50。CLI --max-turns 显式指定时覆盖 per-task 值。
- **解决日期**：2026-03-20

### B-030：Agent 不知道正确的 pytest 命令
- **来源**：L10 三次执行记录分析
- **描述**：三次运行中 Agent 每次都先尝试 `cd /testbed && pytest`（cd 非法）→ `pytest`（解释器路径错误）→ `python -m pytest`（终于成功），浪费 2-3 个 tool call。
- **缓解**：系统提示词工具表中明确注明"测试命令始终用 `python -m pytest`"。
- **解决日期**：2026-03-20

### B-031：轮次计数 Bug（abandoned 路径显示 0）✅ 已修复
- **来源**：C老师 L10 Review（问题 1）
- **描述**：`_sum_usage_from_messages()` 未正确累加 `requests` 字段（`ModelResponse.usage` 类型是 `Usage`，不含 requests），导致放弃的运行摘要中"轮次"显示为 0。
- **解决方案**：手动计数 `ModelResponse` 消息数作为 requests。
- **解决日期**：2026-03-26

### B-032：门控事件表格噪音过大 ✅ 已修复
- **来源**：C老师 L10 Review（问题 2）
- **描述**：相同的 lint 警告（如 F401）重复展示 7+ 次，淹没 BLOCKED 事件。
- **解决方案**：BLOCKED 始终独立展示，pass 事件按 `(gate_name, message_prefix)` 去重合并为 "msg (xN)"。
- **解决日期**：2026-03-26

### B-033：执行过程缺乏阶段感 ✅ 已修复
- **来源**：C老师 L10 Review（问题 3）
- **描述**：32 个 tool call 线性列表无阶段划分。
- **解决方案**：每次 pytest 调用后自动插入分隔线 `─── ▲ 测试运行 ───`。
- **解决日期**：2026-03-26

### B-034：tool_io 截断缺乏上下文 ✅ 已修复
- **来源**：C老师 L10 Review（问题 4）
- **描述**：pytest 输出截断后丢失通过/失败摘要。
- **解决方案**：智能截断函数 `_smart_truncate()` 检测 pytest 特征，截断时保留最后的摘要行。
- **解决日期**：2026-03-26

### B-035：run 模式轮次耗尽直接放弃 ✅ 已修复
- **来源**：Dx 需求
- **描述**：`macs run` 达到 max_turns 后直接打印"任务放弃"退出，用户无法续跑。
- **解决方案**：暂停并展示进度（轮次/消费/token），询问用户追加轮次数。支持多次续跑。
- **解决日期**：2026-03-26

### B-036：系统提示词未禁止 cd 命令
- **来源**：L10 Run 5 观察
- **描述**：Agent 仍尝试 `cd /testbed && pytest`，浪费 1 轮。
- **缓解**：系统提示词新增"禁止使用 cd 命令"纪律条目。
- **解决日期**：2026-03-26

### B-038：压缩层 tool_call/tool_return 配对断裂 ✅ 已修复
- **来源**：L10 执行中 2 次 400 API Error
- **描述**：`truncate_history` 和 `_compact_with_llm` 按固定偏移切分消息列表时，tail 首条可能是 `ModelRequest(ToolReturnPart)`，其对应的 `ModelResponse(ToolCallPart)` 在被删除/摘要的部分，导致 API 收到孤立 tool return 报 400。
- **解决方案**：新增 `_safe_split_index()` 函数，向前扩展 tail 直到首条不是 ToolReturnPart。compact 和 truncate 均使用此函数。
- **解决日期**：2026-03-26

### B-037：重构场景原始文件丢失风险
- **来源**：C老师 L10 核心发现
- **描述**：Agent 覆写原文件后丢失参考源，只能从测试逆推业务规则。
- **缓解**：系统提示词新增"先创建新模块，最后修改原文件"流程 + "覆写前 cp 备份"纪律。根本解决需 Git 集成（M3.4）。
- **优先级**：高（M3.4 根本解决）

### B-039：M3.3 Planner+Coder 评测对比待执行
- **来源**：M3.3 完成
- **描述**：M3.3 已实现 Planner+Coder 双角色编排（`--plan` 模式），但尚未在 L8-L10 上与单体 2.0 基线进行正式对比评测。
- **计划**：在评测中使用 `--plan` 和 不使用 `--plan` 分别跑 L8-L10 各 2 次，对比成功率、token 消耗、工具使用率。
- **优先级**：高

### B-040：Planner 结构化输出稳定性
- **来源**：M3.3 实现
- **描述**：PydanticAI `output_type=TaskPlan` 要求模型产出有效的 JSON 结构。qwen3.5-flash 的结构化输出稳定性需要在真实评测中验证。如果失败率高，可能需要增加 retries 或简化 Plan 结构。
- **优先级**：中（首次评测时观察）

### B-041：M3.3 不含 replan 能力
- **来源**：M3.3 设计决策
- **描述**：当前编排循环中 Coder 步骤失败后不回 Planner 重新规划。保持简单归因为设计初衷。如果评测显示失败主要来自 Plan 质量而非 Coder 执行，需要在后续里程碑中加入 replan。
- **优先级**：低（评测数据驱动）

### B-042：Plan Preview 的 auto_approve 参数需要在评测框架中传递 ✅ 已实现
- **来源**：C老师建议（Plan Preview 机制）
- **描述**：`run_planned_task` 新增 `auto_approve` 参数，评测模式下跳过用户确认。
- **解决日期**：2026-03-30

### B-043：Planner clarification_needed 的多轮追问
- **来源**：C老师建议（需求澄清）
- **描述**：当前只支持一轮追问。如果用户回答后 Planner 仍有疑问，需要支持多轮澄清循环。
- **优先级**：低（真实使用中观察需求）

### B-045：bash 白名单过窄导致 Agent 环境搭建失败 ✅ 已修复
- **来源**：销售系统开发实验（运行实验分析）
- **描述**：Agent 尝试 `rm`、`mkdir` 等基础文件操作命令被白名单拒绝，被迫用 `python -c "import os; ..."` 绕行，浪费大量轮次。
- **解决方案**：白名单新增 rm, mkdir, cp, mv, touch, chmod, sed, awk, tee, xargs。同时保留危险命令检测（`rm -rf /` 等仍被拦截）。
- **解决日期**：2026-03-30

### B-046：Agent 缺乏运行环境感知 ✅ 已修复
- **来源**：销售系统开发实验
- **描述**：Agent 反复尝试 `which python3`、`apt-get install`、`pip --version` 等探测命令，浪费 5-8 轮次。原因：系统提示词未告知 Agent 运行环境信息。
- **解决方案**：系统提示词新增"运行环境"章节，明确告知 Python/pip 可用性和常用命令。
- **解决日期**：2026-03-30

### B-047：chat 模式普通对话触发工具调用 ✅ 已修复
- **来源**：销售系统开发实验
- **描述**：用户在 chat 模式下进行普通对话（闲聊、知识问答），Agent 仍尝试调用 list_dir 等工具，浪费轮次且体验割裂。
- **解决方案**：系统提示词新增"意图判断"章节，要求 Agent 先区分编程任务和普通对话，普通对话不调用工具。
- **解决日期**：2026-03-30

### B-044：symbols_to_extract 的实际效果验证
- **来源**：C老师建议（认知分层）
- **描述**：Planner 是否真的会填充 `symbols_to_extract` 和 `import_hints`，以及 Coder 是否因此减少了"凭记忆重写"的问题，需要在 L10 级别评测中验证。
- **优先级**：高（M3.3 评测时重点关注）

---

## 已解决

B-004, B-005, B-006, B-007, B-008, B-009, B-010, B-011, B-014 — 详见上方各条目。
B-025, B-027, B-028, B-029, B-030 — L10 执行分析后修复。
B-031, B-032, B-033, B-034, B-035, B-036 — C老师 Review + Dx 续跑需求后修复。
B-045, B-046, B-047 — 运行实验分析后修复（白名单、环境感知、意图分类）。
