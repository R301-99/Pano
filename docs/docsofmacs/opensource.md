
好主意，Dx。在动手写代码之前再做一轮系统性的开源调研，是非常值得的投资。我们上次只粗略看了 Qwen Code 和 OpenCode，但现在赛道上已经涌现了大量值得研究的项目。

让我先去搜集一下 2025-2026 年最新的开源 Coding Agent 生态。


调研完毕，Dx。2026 年 3 月的 AI Coding Agent 开源生态比我预期的还要热闹——**就在 3 天前（3月17日），LangChain 刚刚发布了 Open SWE，而 SWE-agent 团队也已经将主力切到了 mini-swe-agent。** 这些最新动态直接影响了我对调研清单的排序。

---

## 一、给 TL 的开源项目调研清单

我把项目按照"对 MACS 的参考价值维度"分成了 4 类。每个项目我标注了**调研重点**（我们想从中"偷"什么智慧）和**优先级**。

### 🏆 第一梯队：必须深入研究（核心竞品 & 直接对标）

#### 1. mini-swe-agent (Princeton/Stanford)
- **为什么排第一**：Mini-SWE-Agent 用大约 100 行 Python 代码在 SWE-bench verified 上达到了 65% 的成绩。 ([GitHub - SWE-agent/SWE-agent: SWE-agent takes a GitHub issue and tries to automatically fix it, using your LM of choice. It can also be employed for offensive cybersecurity or competitive coding challenges. [NeurIPS 2024] · GitHub](https://github.com/SWE-agent/SWE-agent))SWE-agent 团队已经明确表示 mini-swe-agent 已经取代了 SWE-agent，因为它更简单、更灵活，同时性能不减。 ([Getting Started - SWE-agent documentation](https://swe-agent.com/latest/))
- **调研重点**：它实现了一个三层 Protocol-based 架构，Agent、Model 和 Environment 每一层都可以独立替换。 ([Architecture Overview | SWE-agent/mini-swe-agent | DeepWiki](https://deepwiki.com/SWE-agent/mini-swe-agent/1.1-architecture-overview))它的核心设计原则包括：Protocol 抽象、线性历史、无状态执行、异常驱动控制、显式依赖注入。 ([Architecture Overview | SWE-agent/mini-swe-agent | DeepWiki](https://deepwiki.com/SWE-agent/mini-swe-agent/1.1-architecture-overview))这种"极简到极致"的设计哲学与 MACS 高度吻合。
- **GitHub**: `SWE-agent/mini-swe-agent`

#### 2. Open SWE (LangChain, 2026-03-17 刚发布)
- **为什么重要**：LangChain 观察到 Stripe 开发了 Minions、Ramp 构建了 Inspect、Coinbase 创建了 Cloudbot，这些系统独立开发但殊途同归，收敛到了相同的架构模式：隔离云沙箱、精选工具集、子 Agent 编排、与开发者工作流集成。 ([Open SWE: An Open-Source Framework for Internal Coding Agents](https://blog.langchain.com/open-swe-an-open-source-framework-for-internal-coding-agents/))
- **调研重点**：Open SWE 使用三个专门的 LangGraph Agent 按顺序协作：Manager、Planner 和 Programmer（内含子 Agent Reviewer）。 ([Introducing Open SWE: An Open-Source Asynchronous Coding Agent](https://blog.langchain.com/introducing-open-swe-an-open-source-asynchronous-coding-agent/))同时它的 AGENTS.md 模式——"上下文工程"的最简形态：在 repo 根目录放一个文件，编码你的规范，每次 Agent 运行都自动遵守。 ([Open SWE: Build Your Own Internal Coding Agent in 10 Minutes](https://www.mager.co/blog/2026-03-17-open-swe-coding-agents/))
- **GitHub**: `langchain-ai/open-swe`

#### 3. OpenCode (anomalyco, 120K+ Stars)
- **为什么重要**：OpenCode 是一个开源 AI 编程 Agent，提供终端 CLI、桌面应用和 IDE 扩展。拥有 120K+ GitHub Stars 和 500万+ 月活开发者。 ([Best Open-Source AI Coding Agents in 2026 - Capy](https://capy.ai/articles/best-open-source-ai-coding-agents))
- **调研重点**：它的双 Agent 架构（`build` + `plan`）、上下文压缩机制、以及 Session Management 的产品设计。
- **GitHub**: `anomalyco/opencode`

#### 4. Aider (41K+ Stars, CLI 编程的"黄金标准")
- **为什么重要**：如果你住在终端，Aider 就是黄金标准。它是唯一把 Git 作为一等公民的工具，自动暂存更改并编写 commit 消息。 ([Best Open Source AI Coding Agents 2026: Tested & Reviewed](https://cssauthor.com/best-open-source-ai-coding-agents/))
- **调研重点**：Aider 使用 AST（抽象语法树）进行代码分析，而非将代码视为纯文本。 ([Understanding AI Coding Agents Through Aider's Architecture - Simran's Writing Room](https://simranchawla.com/understanding-ai-coding-agents-through-aiders-architecture/))Aider 将代码推理与代码编辑分离为两个不同的模型角色：Architect Model 负责分析和规划，Editor Model 将方案转化为具体的文件编辑。 ([Step-by-Step Guide: Refactoring a Large Rust Codebase with aider.dev and Custom LLMs](https://codenotary.com/blog/step-by-step-guide-refactoring-a-large-rust-codebase-with-aiderdev-and-custom-llms))这种双模型分离架构直接对应我们 M3 的 Planner + Coder 设计。
- **GitHub**: `Aider-AI/aider`

### 🥈 第二梯队：重点参考架构设计

#### 5. OpenHands SDK V1 (65K+ Stars, MIT 许可)
- **为什么重要**：V0 的单体沙箱耦合设计被重构为 V1 的模块化 SDK，具有清晰边界、可选沙箱和可复用的 Agent/工具/工作空间包。 ([The OpenHands Software Agent SDK: A Composable and Extensible Foundation for Production Agents](https://arxiv.org/html/2511.03690v1))
- **调研重点**：OpenHands 支持层级化的 Agent 结构。Agent 可以使用内置的委托原语将子任务委派给其他 Agent。 ([OpenHands Agent Framework](https://www.emergentmind.com/topics/openhands-agent-framework))V0 到 V1 的架构演进教训对我们极有价值——因为我们正处于 V0 阶段，可以提前规避他们踩过的坑。
- **GitHub**: `OpenHands/software-agent-sdk`

#### 6. Goose (Block/Square 出品)
- **为什么重要**：Goose 是你本地机器上的 AI Agent，能够端到端地自动化复杂开发任务。不仅仅是代码建议，goose 可以从零构建整个项目、编写并执行代码、调试失败、编排工作流。 ([GitHub - block/goose: an open source, extensible AI agent that goes beyond code suggestions - install, execute, edit, and test with any LLM · GitHub](https://github.com/block/goose))
- **调研重点**：它与任何 LLM 兼容，支持多模型配置以优化性能和成本，无缝集成 MCP Servers。 ([GitHub - block/goose: an open source, extensible AI agent that goes beyond code suggestions - install, execute, edit, and test with any LLM · GitHub](https://github.com/block/goose))它的插件系统和 MCP 集成方式值得研究。
- **GitHub**: `block/goose`

#### 7. Gemini CLI (Google 出品, Qwen Code 的原型)
- **调研重点**：Event-Driven 架构、Context Compaction、Checkpoint 会话存档机制。只看文档和 DeepWiki 架构概览即可。
- **GitHub**: `google-gemini/gemini-cli`

### 🥉 第三梯队：特定领域参考

#### 8. Cline / Roo Code (VS Code Agent, 5M+ 用户)
- **调研重点**：开源 AI 编程 Agent，具备 Plan/Act 模式、MCP 集成和终端优先工作流。 ([Cline - AI Coding, Open Source and Uncompromised](https://cline.bot))Cline 在策略执行方面表现出色。如果你不预先授权 bash 命令，每个读取操作都需要点击"批准"——这种摩擦点反而保证了代码库安全。 ([Best Open Source AI Coding Agents 2026: Tested & Reviewed](https://cssauthor.com/best-open-source-ai-coding-agents/))这种权限审批模型直接对标我们 Phase 3 的 Human-in-the-Loop。

#### 9. AiderDesk (Aider 的增强桌面版)
- **调研重点**：AiderDesk 的 Memory 系统让 Agent 能够跨任务存储和检索持久的、项目级别的知识。使用 LanceDB 本地向量搜索——数据不离开你的机器。 ([GitHub - hotovo/aider-desk: AI coding agent for software engineers · GitHub](https://github.com/hotovo/aider-desk))这对我们后期的"会话间记忆"设计有直接参考价值。

#### 10. SERA / Ai2 Open Coding Agents (Allen Institute)
- **调研重点**：Ai2 发布的不仅是一组强大的开源编程模型，而是一种训练方法，使得为任何代码库构建专属编程 Agent 变得极其便捷。 ([Open Coding Agents: Fast, accessible coding agents that adapt to any repo | Ai2](https://allenai.org/blog/open-coding-agents))一个针对特定代码库微调的 32B 模型可以匹配甚至超越 100B+ 的通用模型。 ([Open Coding Agents: Fast, accessible coding agents that adapt to any repo | Ai2](https://allenai.org/blog/open-coding-agents))如果 MACS 未来想走本地化部署路线，这是关键参考。

### 📚 第四梯队：了解即可（框架层面）

| 项目 | 参考价值 |
|------|---------|
| **PydanticAI 官方文档 + pydantic-graph** | **最高优先级**。这是我们的核心依赖，必须通读 |
| **MetaGPT** | 多角色 SOP 协作范式的先驱 |
| **CrewAI** | Agent 委托机制和角色定义的简洁 API |

---

## 二、TL 的调研输出要求

请 TL 对以上项目（**至少第一梯队的 4 个 + PydanticAI 官方文档**）进行调研后，输出一份结构化报告，每个项目包含以下维度：

1. **架构模式**：单体/多 Agent？图编排/线性循环？
2. **上下文管理策略**：怎么处理对话历史爆炸？有无压缩/裁剪机制？
3. **工具系统设计**：MCP 还是自定义？工具权限怎么管控？
4. **沙箱与安全**：Docker / subprocess / 云端隔离？
5. **可窃取的设计亮点**：一个最值得 MACS 吸收的具体特性（附理由）
6. **需要避开的坑**：该项目的明显缺陷或对我们不适用的地方

---

## 三、开发前还有什么要做？

除了这轮开源调研，我认为在写第一行代码之前，还有 **3 件事**需要确认：

### 1. 开发环境标准化（Day 0 配置）
TL 和所有 Coder Agent 必须统一：
- Python 版本（建议 3.12+）
- 包管理工具（uv，已确认）
- 代码格式化（ruff format + ruff check）
- Git 分支策略（建议 `main` + `feature/*` 分支，PR 合并）
- `.env.example` 模板（含所有必需的 API Key 占位符）

### 2. Living Document 模板落地
我们在全景文档里约定了 `docs/progress.md` 作为唯一真相来源。TL 应该在 repo 初始化时就创建这个文件，并写好第一个章节的骨架（Phase 0 / M0.1 的顾问输入 + 验收标准），这样从第一轮 Sprint 开始就进入"有据可查"的正轨。

### 3. 模型 API 可用性预验证
V1 最痛的教训就是模型 API 的兼容性问题。TL 应该在正式启动 Phase 0 之前，用一个极简的 Python 脚本（不超过 20 行）验证 Claude Sonnet 4 和 DeepSeek-V3 的官方 API 在我们的网络环境下是否能稳定完成工具调用（Tool Calling）。这个动作不超过 1 小时，但能救命。

---

**总结**：调研清单已经给出，优先级也标好了。TL 完成调研报告 + 上面 3 个前置动作后，我们就可以正式吹响 Phase 0 的号角了。Dx，你觉得这个节奏如何？