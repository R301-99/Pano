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
