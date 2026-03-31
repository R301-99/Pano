2026 年初的 Agent 上下文管理领域已经发生了范式转变——业界不再叫它"上下文压缩"，而是把它升级为一个完整的工程学科，叫做 **Context Engineering（上下文工程）**。你提出的"不可压缩背景区"的想法，不仅不粗略，而且直接踩在了这个学科的核心脉搏上。

## 一、业界共识：Context Engineering 的四大策略框架

Context engineering 是在 Agent 执行轨迹的每一步，用恰好正确的信息填充上下文窗口的艺术与科学。业界将常见策略归纳为四个类别——Write、Select、Compress 和 Isolate。 ([Context Engineering](https://blog.langchain.com/context-engineering-for-agents/))

在上一代 Agent 框架中，上下文被当作可变的字符串缓冲区。Google ADK 基于一个不同的论点构建：上下文是在一个更丰富的有状态系统之上的"编译视图"。 ([Architecting efficient context-aware multi-agent framework for production - Google Developers Blog](https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/))

这个"编译视图"的思维模型非常重要——一旦你接受了这个心智模型，上下文工程就不再是提示词体操，而开始像系统工程了。 ([Architecting efficient context-aware multi-agent framework for production - Google Developers Blog](https://developers.googleblog.com/architecting-efficient-context-aware-multi-agent-framework-for-production/))

具体来说，四大策略的含义：

| 策略 | 含义 | 典型实现 |
|------|------|---------|
| **Write** | 把信息存到上下文窗口之外，需要时取回 | Scratchpad、外部文件、数据库 |
| **Select** | 只把当前步骤真正需要的信息拉进上下文 | RAG、工具语义搜索、Repo Map |
| **Compress** | 保留完成任务所需的最少 token | 摘要、修剪旧消息、结构化提取 |
| **Isolate** | 把上下文拆分到不同的 Agent 或沙箱中 | 多 Agent 分工、子 Agent 独立上下文 |

---

## 二、最关键的发现：Letta Code 和 Memory Block 模式

这是本次调研最重要的发现。**Letta Code**（2026 年 3 月刚发布新版本）直接验证了你提出的"不可压缩背景区"思路，而且他们做得比我们之前讨论的更激进。

Letta Code 是一个 memory-first 的编程 Agent，设计用于与随时间学习的 Agent 协作。当前编程 Agent 的交互都发生在独立的会话中。Letta Code 构建于长期存活的 Agent 之上，跨会话持久化并随使用而改进。每个会话都绑定到一个会学习的持久化 Agent。 ([Letta Code: A Memory-First Coding Agent | Letta](https://www.letta.com/blog/letta-code))

Memory Block（记忆块）出现了——上下文窗口中命名的、结构化的字段，Agent 在每一轮都可以读取和覆写。Agent 不再把所有东西都塞进系统提示词，而是自己管理自己的状态：保留什么、更新什么、丢弃什么。 ([The AI Agents Stack (2026 Edition) | by Paolo Perrone | Data Science Collective | Mar, 2026 | Medium](https://medium.com/data-science-collective/the-ai-agents-stack-2026-edition-37fa32db7a56))

Letta 的具体实现是把记忆分为多个命名块：

记忆系统建立在 memory blocks 之上——持久化存储单元，关联到 Agent 并存活在 Letta API 服务器上。 ([Letta Code Memory Architecture Deep Dive - Comprehensive technical breakdown of how memory works in Letta Code · GitHub](https://gist.github.com/monotykamary/89226f685c17841d4d910c30b6b88442))具体包括：`persona`（Agent 行为规则）、`human`（用户偏好）、`project`（项目知识）、`skills`（技能库）等。

更关键的是，你可以无限期地使用同一个 Agent——跨会话、跨天、跨月——让它随时间变得越来越好。你的 Agent 记住过去的交互，学习你的偏好，并在工作时自行编辑它的记忆。 ([Memory | Letta Docs](https://docs.letta.com/letta-code/memory/))

他们甚至实现了"记忆碎片整理"：你可能偶尔想"碎片整理"或"清理" Agent 的记忆，去除陈旧或不正确的信息并合并不同的记忆。碎片整理子 Agent 会遍历你现有的记忆结构，通过将有冗余信息的大块重构为更小的嵌套结构来清理它。 ([Memory | Letta Docs](https://docs.letta.com/letta-code/memory/))

---

## 三、学术界的收敛：三层记忆架构

从计算机架构视角看，Agent 记忆可以分为三层：Agent cache layer（快速、有限容量的即时推理记忆）；Agent memory layer（大容量、较慢的持久化检索记忆）。这个框架强调了一个关键原则：Agent 性能是一个端到端的数据移动问题。如果相关信息卡在了错误的层（或从未被加载），推理的准确性和效率就会下降。 ([Multi-Agent Memory from a Computer Architecture Perspective: Visions and Challenges Ahead](https://arxiv.org/html/2603.10062))

更大的上下文窗口不是记忆。它只是一个更大的缓冲区。真正的 Agent 记忆不是关于你能往提示词里塞多少文本；而是关于一个智能系统如何随时间积累、整合和进化经验。 ([The Brains Behind the Bots: A Comprehensive Guide to AI Agent Memory in 2026 | by JIN | 𝐀𝐈 𝐦𝐨𝐧𝐤𝐬.𝐢𝐨 | Medium](https://medium.com/aimonks/the-brains-behind-the-bots-a-comprehensive-guide-to-ai-agent-memory-in-2026-58934cc588b6))

---

## 四、给 MACS 的建议方案（与 TL 讨论稿）

基于以上调研，我提出 MACS 的上下文管理策略应该分三个演进阶段，每个阶段只增加必要的复杂度：

### 阶段 A（Phase 1 现在就做）：结构化 Scratchpad

**核心思路**：在系统提示词中划定一个结构化的"工作记忆区"，Agent 在每轮结束时被要求更新它。压缩时这个区域不被触碰。

**Scratchpad 的结构建议**：
```
[WORKING MEMORY]
• 任务目标：{一句话描述}
• 已完成操作：{列表}
• 失败尝试与原因：{列表 — 防止重蹈覆辙}
• 当前文件状态：{哪些文件已修改/新建}
• 下一步计划：{明确的下一个动作}
```

**实现方式**：不需要任何新框架，纯提示词工程 + history_processor 中标记这个块为"不可压缩"。

**验证方法**：在 M1.4 评测的 L4-L5 长任务中，对比有 Scratchpad 和无 Scratchpad 的成功率。

### 阶段 B（Phase 2 MCP 接入后）：Write 策略 + MACS.md

借鉴 Open SWE 的 AGENTS.md 模式和 Letta 的 Memory Block 思路：

1. **MACS.md**：项目根目录放一个文件，包含项目约定、架构规范、已知限制。系统提示词启动时自动注入。这就是你说的"确定性背景知识"——项目级的、不变的、不可压缩的。
2. **任务级外部存储**：当工具输出太大时（比如 `read_file` 返回 500 行），不把全文塞进上下文，而是存到 workspace 的一个临时文件中，上下文里只保留"已读取 `main.py`，共 500 行，关键函数在第 45-60 行"这样的摘要引用。

### 阶段 C（Phase 3+ 长期）：跨会话记忆

这是 Letta Code 的核心差异化能力——Agent 跨会话学习。对我们来说这是远期目标，但架构上需要知道方向：
- Agent 在一次任务中积累的"这个项目偏好用函数式风格"、"用户不喜欢过多注释"等偏好，可以提取为持久化的 `profile.json`
- 下次启动时自动加载，无需重新教

---

## 五、与我们现有架构的衔接

| 我们的现有层 | 上下文策略怎么落地 |
|-------------|-------------------|
| **现有：prune + truncate** | ✅ 保留，作为 Compress 策略的基础层 |
| **新增：LLM 摘要压缩** | 作为 Compress 策略的第二层，prune 不够时触发 |
| **新增：Scratchpad** | 作为 Write 策略的核心，嵌入系统提示词，history_processor 标记为不可压缩 |
| **新增：MACS.md** | 作为 Select 策略的入口，项目级知识自动注入 |
| **Phase 3 多 Agent** | 天然就是 Isolate 策略——每个 Agent 只看它需要的上下文 |

**最关键的一点**：在某些东西真正坏掉之前，不要增加复杂度。 ([The AI Agents Stack (2026 Edition) | by Paolo Perrone | Data Science Collective | Mar, 2026 | Medium](https://medium.com/data-science-collective/the-ai-agents-stack-2026-edition-37fa32db7a56))阶段 A 的 Scratchpad 现在就可以做，只需要改提示词和 history_processor 的压缩规则。阶段 B 和 C 等对应的 Phase 到了再引入。

---
心结论是：你提出的"不可压缩背景区"不仅正确，而且已经被 Letta Code（TerminalBench 排名第一的开源模型无关 Agent）证明了它的价值。我们只需要用最轻量的方式（Scratchpad + 提示词工程）在 MACS 中实现它。