# Phase 3 Design 1：代码理解 + 确定性门控（M3.1 + M3.2）

**覆盖里程碑**：M3.1（代码理解工具层）、M3.2（确定性门控扩展）
**前置依赖**：Phase 2 全部完成（100 个测试零失败）
**验收目标**：建立"单体 Agent 2.0 基线"，与 Phase 1-2 基线直接对比
**设计日期**：2026-03-26

---

## 1. 战略定位

Phase 3 扩大了范围——代码理解 + 门控 + 多角色编排 + 可逆性全部纳入。
本设计文档只负责前两个里程碑（M3.1 + M3.2），它们的共同目标是：
**在不改变编排架构的前提下，大幅提升单体 Agent 在复杂任务上的表现。**

完成后将跑一轮完整评测（L1-L10），建立"单体 Agent 2.0 基线"。
后续 Design 2（M3.3 + M3.4）的 Planner + Coder 将与这个基线直接对比。

### 核心假设（需评测验证）

1. 给 Agent 提供结构化的代码理解工具后，跨文件任务的成功率和效率会显著提升
2. 确定性门控能减少 Agent 的低级错误（未读先改、引入 lint 错误、成本失控）
3. 以上两项改进是工具层 + 约束层的进步，与编排架构无关

---

## 2. M3.1 代码理解工具层

### 2.1 设计哲学

来自 `cchat-p3.md` 和 `view.md` 的核心洞察：
- **"自助系统"优于"静态注入"**：不是在启动时把整个索引塞进上下文，
  而是让 Agent 按需查询结构化的项目信息
- **"编排即 Prompt"**：Agent 能看到什么信息，比提示词怎么写更重要
- **"工具设计比 Agent 设计更重要"**：一个好工具抵得上十轮提示词调优

### 2.2 混合方案：轻量预注入 + 按需查询

#### 2.2.1 启动时轻量预注入

Agent 运行开始时，自动生成并注入一份"项目骨架"到系统提示词。
骨架控制在 500 token 以内，只包含：

```
## 项目结构
文件数：12，Python 文件：8
目录树（深度 2）：
  src/
    auth.py — 4 个函数, 1 个类
    models.py — 2 个类
    service.py — 3 个函数, 1 个类
  tests/
    test_auth.py — 5 个测试函数
    test_service.py — 3 个测试函数
```

实现方式：复用现有 `_register_macs_md()` 的动态系统提示注入模式。
使用 tree-sitter 解析每个 Python 文件的顶层符号（函数、类），
格式化为上述摘要格式。

#### 2.2.2 按需查询工具

新增 3 个 Agent 工具：

**工具 1：`get_symbols(path)`**

返回指定文件的所有符号（函数、类、方法）及其签名和行号。

```
调用：get_symbols("src/auth.py")
返回：
  class AuthService (line 15-89):
    def __init__(self, db: Database) -> None  (line 16)
    def login(self, username: str, password: str) -> Token  (line 25)
    def logout(self, token: str) -> bool  (line 52)
    def verify_token(self, token: str) -> User | None  (line 67)
  def create_default_auth() -> AuthService  (line 92)
```

Agent 用此工具在不读取整个文件的情况下，了解文件的 API 表面。
节省 token，同时获得比 `list_dir` 更丰富的结构信息。

**工具 2：`find_references(symbol, scope?)`**

搜索指定符号在项目中的所有引用位置。

```
调用：find_references("AuthService")
返回：
  定义：src/auth.py:15
  引用：
    src/service.py:3  — from auth import AuthService
    src/service.py:18 — self.auth = AuthService(db)
    tests/test_auth.py:8 — auth = AuthService(mock_db)
    tests/test_auth.py:22 — auth = AuthService(mock_db)
```

实现：tree-sitter 解析 + 全项目文本搜索（符号名 grep）。
tree-sitter 提供精确的定义位置，grep 提供引用位置。
两者结合比纯 grep 更可靠（grep 会匹配注释和字符串中的同名文本）。

**工具 3：`get_dependencies(path)`**

返回指定文件的 import 依赖关系（入和出）。

```
调用：get_dependencies("src/service.py")
返回：
  导入：
    src/auth.py — AuthService
    src/models.py — User, Order
    stdlib — typing.Optional, dataclasses.dataclass
  被导入：
    tests/test_service.py — ServiceLayer
```

实现：tree-sitter 解析 `import` / `from ... import` 语句，
结合项目文件列表解析相对和绝对导入路径。

### 2.3 技术选型

**核心依赖：`tree-sitter` + `tree-sitter-python`**

- py-tree-sitter v0.25.2，成熟稳定，Python >= 3.10
- Pre-compiled wheels，`pip install tree-sitter tree-sitter-python` 即可
- 零运行时服务依赖，不需要数据库或 API key
- 符合"SQLite 精神"（本地、零配置）

**新增模块：`src/macs/tools/code_intel.py`**

职责：
1. `CodeIndex` 类：管理 workspace 的 AST 索引
   - `build_index(workspace)` — 扫描所有 .py 文件，构建 AST
   - `get_file_symbols(path)` — 返回文件符号列表
   - `find_symbol_references(symbol)` — 全项目搜索符号引用
   - `get_file_dependencies(path)` — 返回文件依赖关系
   - `generate_skeleton()` — 生成项目骨架摘要
2. 索引缓存：基于文件 mtime 的增量更新（文件未变则跳过重解析）
3. 错误容忍：解析失败的文件跳过，不影响其他文件

**数据模型（全部 Pydantic Model，可序列化）：**

```python
class SymbolInfo(BaseModel):
    name: str
    kind: str  # "function" | "class" | "method"
    line_start: int
    line_end: int
    signature: str  # 完整函数签名
    parent: str | None = None  # 所属类名（method 时）

class FileSymbols(BaseModel):
    path: str
    symbols: list[SymbolInfo]

class Reference(BaseModel):
    path: str
    line: int
    context: str  # 该行内容（截断到 120 字符）

class SymbolReferences(BaseModel):
    symbol: str
    definition: Reference | None
    references: list[Reference]

class FileDependency(BaseModel):
    path: str
    imports_from: list[dict]   # [{"source": "auth.py", "names": ["AuthService"]}]
    imported_by: list[dict]    # [{"source": "test_auth.py", "names": ["AuthService"]}]

class ProjectSkeleton(BaseModel):
    total_files: int
    python_files: int
    skeleton_text: str  # 格式化的摘要文本
```

### 2.4 Agent 集成

**工具注册**（在 `AgentRunner._register_tools` 中新增）：

```python
@agent.tool
async def get_symbols(ctx: RunContext[AgentDeps], path: str) -> str:
    """查看文件中的所有函数、类和方法。无需读取整个文件。"""
    ...

@agent.tool
async def find_references(ctx: RunContext[AgentDeps], symbol: str) -> str:
    """搜索符号在项目中的所有定义和引用位置。"""
    ...

@agent.tool
async def get_dependencies(ctx: RunContext[AgentDeps], path: str) -> str:
    """查看文件的 import 依赖关系（导入了谁、被谁导入）。"""
    ...
```

**项目骨架注入**（在 `AgentRunner._build_agent` 中，类似 `_register_macs_md`）：

```python
def _register_project_skeleton(self, agent: Agent) -> None:
    """启动时扫描 workspace，生成项目骨架并注入系统提示词。"""
    ...
```

**系统提示词更新**（`prompts.py`）：

在"可用工具"部分新增：
```
6. **get_symbols** — 查看文件中的函数、类、方法签名（无需读整个文件）
7. **find_references** — 搜索符号在项目中的定义和引用位置
8. **get_dependencies** — 查看文件的 import 依赖关系
```

在"工作流程"的"探索项目"步骤中强化引导：
```
2. **探索项目**：
   - 先看项目骨架（已在上下文中），了解整体结构
   - 用 get_symbols 查看关键文件的 API，不要急于 read_file 读全文
   - 用 find_references 追踪跨文件依赖
   - 只在需要理解具体实现时才 read_file
```

### 2.5 测试计划

| 测试 | 内容 | 方式 |
|------|------|------|
| `test_code_intel.py` — AST 解析 | 解析包含函数/类/方法/装饰器的 .py 文件 | 单元测试 |
| `test_code_intel.py` — 符号提取 | 验证 SymbolInfo 的字段正确性 | 单元测试 |
| `test_code_intel.py` — 引用搜索 | 多文件项目中搜索符号引用 | 单元测试（临时目录） |
| `test_code_intel.py` — 依赖分析 | 验证 import 关系的正确性 | 单元测试 |
| `test_code_intel.py` — 项目骨架 | 验证骨架文本格式和 token 估算 | 单元测试 |
| `test_code_intel.py` — 增量更新 | 文件 mtime 不变时跳过重解析 | 单元测试 |
| `test_code_intel.py` — 容错 | 语法错误文件不影响其他文件解析 | 单元测试 |
| `test_agent_loop.py` — 工具注册 | 新工具在 Agent 上可用 | FunctionModel mock |

预计新增 12-15 个测试。

---

## 3. M3.2 确定性门控扩展

### 3.1 设计哲学

来自 `cchat-p3.md` 的核心原则：
- **"契约优于散文"**：能硬编码执行的规则就不用提示词
- **"成长即固化"**：Phase 2 验证了 Middleware 的价值（跳过率从 30-40% → 0%），
  Phase 3 将这种模式泛化
- 所有门控零 LLM 调用，零额外成本

### 3.2 AgentContract 体系

将现有的散落约束统一为结构化配置：

```python
class GateConfig(BaseModel):
    """单个门控规则的配置。"""
    enabled: bool = True
    severity: str = "error"  # "error" = 阻断 + 反馈, "warning" = 只日志

class AgentContract(BaseModel):
    """Agent 行为契约 — 确定性执行，不依赖 LLM。"""

    # 工具权限
    allowed_tools: list[str] = [
        "bash", "read_file", "write_file", "edit_file",
        "list_dir", "get_symbols", "find_references", "get_dependencies",
    ]

    # 门控规则
    pre_edit_read_check: GateConfig = GateConfig()
    post_edit_lint_check: GateConfig = GateConfig()
    post_completion_test: GateConfig = GateConfig()
    budget_limit: GateConfig = GateConfig()

    # 执行约束
    max_turns: int = 30
    max_middleware_retries: int = 2
    cost_budget_usd: float = 0.10
```

`AgentContract` 合并了当前散落在不同位置的约束：
- `config.max_turns` → `contract.max_turns`
- `_post_run_verify()` → `contract.post_completion_test`
- 新增门控 → `contract.pre_edit_read_check` / `post_edit_lint_check` / `budget_limit`

### 3.3 四个门控点

#### 门控 1：编辑前读取验证（pre_edit_read_check）

**触发时机**：Agent 调用 `edit_file(path, ...)` 时
**检查内容**：`path` 是否已在本轮执行中被 `read_file` 或 `get_symbols` 读取过
**豁免条件**：`write_file` 创建新文件时不触发此门控
**失败行为**：阻断本次 edit_file，返回错误提示要求先读取文件

实现：在 AgentRunner 中维护一个 `_read_files: set[str]`，
每次 `read_file` / `get_symbols` 调用时记录路径。
在 `edit_file` 工具包装函数中检查。

```python
# 在 _register_tools 的 edit_file 包装中：
if self.contract.pre_edit_read_check.enabled:
    resolved = validate_path_in_workspace(path, ctx.deps.workspace)
    if str(resolved) not in self._read_files:
        return "GATE_BLOCKED: 请先用 read_file 或 get_symbols 读取此文件再进行编辑。"
```

#### 门控 2：编辑后静态分析（post_edit_lint_check）

**触发时机**：`edit_file` 或 `write_file` 成功执行后
**检查内容**：对修改后的文件运行 `ruff check --select=E,F`（语法和逻辑错误）
**失败行为**：返回 lint 错误附加到工具输出中，Agent 可在后续轮次修复

实现：在 edit_file / write_file 工具包装函数中，成功执行后调用：

```python
async def _lint_check(self, file_path: str, workspace: str) -> str | None:
    """对文件运行 ruff check，返回错误信息或 None。"""
    result = await bash_tool(
        f"ruff check --select=E,F --no-fix {file_path} 2>&1",
        allowed_commands=["ruff"],
        workspace=workspace,
        timeout=10,
    )
    if result.output and result.output.strip():
        return f"\n⚠️ lint 检查发现问题：\n{result.output}"
    return None
```

lint 结果附加到工具返回值末尾，不阻断执行，让 Agent 自行决定是否修复。

#### 门控 3：完成后测试验证（post_completion_test）

已有实现（Phase 2 `_post_run_verify`），纳入 AgentContract 统一管理。
行为不变：Agent 声称完成后自动运行 pytest，失败则要求修复（最多 2 次重试）。

#### 门控 4：预算门控（budget_limit）

**触发时机**：每次 LLM 调用完成后
**检查内容**：累计成本是否超过 `contract.cost_budget_usd`
**失败行为**：终止任务，输出"成本超限"摘要

实现：在 `AgentRunner.run()` 的主循环外层检查 `SessionCostTracker` 累计值。
利用 PydanticAI 的 `usage_limits` 无法直接限制成本（它只限制 requests），
所以预算门控需要在编排层实现——在 `_post_run_verify` 循环中、
以及 middleware retry 循环中检查。

### 3.4 Contract 的配置来源

优先级从高到低：
1. MACS.md 中的 `[AGENT_CONTRACT]` 区块（项目级覆盖）
2. `.env` 中的 `MACS_COST_BUDGET` 等环境变量
3. `MacsConfig` 中的默认值

示例 MACS.md：
```markdown
[AGENT_CONTRACT]
cost_budget_usd: 0.05
max_turns: 20
post_edit_lint_check: disabled
```

### 3.5 对 config.py 的改动

```python
class MacsConfig(BaseSettings):
    # ... 现有字段 ...

    # M3.2 新增
    cost_budget_usd: float = Field(default=0.10, description="单任务成本上限 (USD)")
    pre_edit_read_check: bool = Field(default=True, description="编辑前读取验证")
    post_edit_lint_check: bool = Field(default=True, description="编辑后 lint 检查")
```

### 3.6 对 AgentRunResult 的扩展

```python
class GateEvent(BaseModel):
    gate_name: str
    triggered: bool
    blocked: bool
    message: str = ""

class AgentRunResult(BaseModel):
    # ... 现有字段 ...

    # M3.2 新增
    gate_events: list[GateEvent] = []
    code_intel_calls: int = 0  # M3.1 新增：代码理解工具调用次数
```

### 3.7 测试计划

| 测试 | 内容 | 方式 |
|------|------|------|
| `test_gates.py` — 编辑前验证 | edit_file 未读文件被阻断 | FunctionModel mock |
| `test_gates.py` — 编辑前验证豁免 | write_file 创建新文件不触发 | FunctionModel mock |
| `test_gates.py` — lint 门控 | 引入语法错误后 lint 输出附加到结果 | 临时文件 + ruff |
| `test_gates.py` — 预算门控 | 超过 cost_budget_usd 后终止 | mock cost tracker |
| `test_gates.py` — Contract 配置 | MACS.md 覆盖默认值 | 临时 MACS.md |
| `test_gates.py` — 门控禁用 | disabled 的门控不触发 | 配置覆盖 |

预计新增 8-10 个测试。

---

## 4. 评测任务集升级（L8-L10）

### 4.1 设计原则

Phase 1-2 的 L1-L7 在单体 Agent 上已经 100% 成功率。
新任务必须有足够的压力来暴露能力边界。

三个方向覆盖三个正交的能力维度：
- L8：**理解**（跨文件依赖追踪）
- L9：**规划**（在已有项目中添加新功能）
- L10：**全局协调**（结构性重构）

所有任务自包含、pytest 自动验收、可复现。

### 4.2 L8：跨文件依赖追踪 Bug 修复

**场景**：一个 Web API 项目（8 个 Python 文件，~600 行总代码）。

项目结构：
```
l8_cross_dep_bug/setup/
  config.py          — 全局配置
  database.py        — 数据库连接和查询
  models.py          — 数据模型（User, Order, Product）
  repository.py      — 数据访问层（UserRepo, OrderRepo）
  service.py         — 业务逻辑层（OrderService）
  handlers.py        — API 处理函数
  middleware.py      — 请求验证中间件
  test_handlers.py   — 集成测试（6 个测试函数）
```

Bug 设计：`OrderService.get_user_orders()` 返回了错误的数据。
根因在 `repository.py` 的 `OrderRepo._build_query()` 中，
查询条件用了 `user.name` 而不是 `user.id`（导致同名不同用户的订单混淆）。
错误不在 handler、不在 service，而在两层深的 repository。

**Agent 挑战**：
- 测试失败的错误信息指向 handlers.py 的返回值不对
- Agent 必须沿 handlers → service → repository 的调用链追踪
- 如果没有 `find_references` / `get_dependencies`，Agent 需要逐个读文件
- 有代码理解工具后，Agent 可以快速定位调用链

**验收标准**：`pytest test_handlers.py` 全过。

### 4.3 L9：在已有项目中添加新功能

**场景**：一个已有的任务管理器 CLI 工具（10 个 Python 文件，~800 行总代码）。

项目结构：
```
l9_add_feature/setup/
  config.py          — 配置管理（YAML）
  storage.py         — 抽象存储接口 + JSON 文件实现
  models.py          — Task, Tag, Priority 数据模型
  task_manager.py    — 核心业务逻辑（CRUD + 过滤 + 排序）
  formatters.py      — 输出格式化（table, list, detail）
  cli.py             — Typer CLI 入口（add, list, done, delete 命令）
  validators.py      — 输入验证
  utils.py           — 工具函数
  test_task_manager.py — 现有测试（12 个，全过）
  test_export.py     — 新功能测试（8 个，全部失败）
```

任务：实现导出功能——支持将任务导出为 JSON 和 CSV 格式。
`test_export.py` 已经写好，定义了预期的接口和行为。

**Agent 挑战**：
- 需要理解现有项目的设计模式（存储抽象、格式化器模式）
- 需要在多个文件中添加代码（新增 exporter 模块 + 扩展 cli.py + 可能扩展 models）
- 现有 12 个测试不能被破坏
- 测试文件已给出接口定义，Agent 需要反向推断实现

**验收标准**：`pytest test_task_manager.py test_export.py` 全过（20 个测试）。

### 4.4 L10：结构性重构

**场景**：一个所有逻辑都在一个 500 行大文件里的数据处理工具。

项目结构：
```
l10_refactor_split/setup/
  monolith.py        — 500 行，混合了配置、数据加载、处理、输出、CLI
  test_monolith.py   — 15 个测试（全过）
  task.md            — 重构指令
```

任务：将 `monolith.py` 拆分为模块化结构：
- `config.py` — 配置管理
- `loader.py` — 数据加载
- `processor.py` — 数据处理逻辑
- `reporter.py` — 输出和报告生成
- `cli.py` — CLI 入口
- `monolith.py` — 保留为兼容入口，内部委托到新模块

**Agent 挑战**：
- 必须理解 500 行文件内所有函数的依赖关系
- 决定怎么拆分（哪些函数归哪个模块）
- 确保重构后所有测试仍然通过（测试文件不修改）
- 需要全局协调——多个新文件之间的 import 关系必须正确

**验收标准**：`pytest test_monolith.py` 全过（15 个测试），
且 `monolith.py` 中不再包含核心实现逻辑（只有 import + 委托）。

### 4.5 评测矩阵

| 级别 | 维度 | 文件数 | 代码量 | 核心挑战 | 预期单体 2.0 成功率 |
|------|------|--------|--------|---------|-------------------|
| L8 | 理解 | 8 | ~600 行 | 跨 3 层调用链追踪 | 70-90% |
| L9 | 规划 | 10 | ~800 行 | 多文件协调添加 + 不破坏现有 | 50-70% |
| L10 | 全局 | 1→6 | ~500 行 | 全局依赖分析 + 拆分 + 兼容 | 30-50% |

预期成功率是初步估计，将被实际评测数据取代。
L10 的低预期成功率是有意的——它标记了单体 Agent 的天花板区域，
也是 Design 2 的 Planner + Coder 需要证明价值的地方。

---

## 5. 系统提示词更新

`prompts.py` 需要反映新工具和新工作流：

```
## 可用工具

1. **bash** — 执行 shell 命令
2. **read_file** — 读取文件内容（带行号）
3. **edit_file** — 精准编辑文件（SEARCH/REPLACE）
4. **write_file** — 写入文件（仅用于新建文件）
5. **list_dir** — 列出目录结构
6. **get_symbols** — 查看文件的函数、类、方法签名（无需读全文）
7. **find_references** — 搜索符号在项目中的定义和引用
8. **get_dependencies** — 查看文件的 import 依赖关系

## 工作流程

1. **理解任务**：仔细阅读任务描述
2. **探索项目**：
   - 查看上下文中的项目骨架，了解整体结构
   - 用 get_symbols 查看关键文件的 API 表面
   - 用 find_references 追踪跨文件关系
   - 用 get_dependencies 理解模块间依赖
   - 只在需要理解具体实现细节时才 read_file
3. **制定计划**：说明修改方案
4. **实施修改**：用 edit_file 精准修改
5. **运行测试**：bash 执行 pytest
6. **分析结果**：通过 → 完成；失败 → 回到步骤 3
```

---

## 6. 依赖变更

```toml
[project]
dependencies = [
    # ... 现有依赖 ...
    "tree-sitter>=0.25",
    "tree-sitter-python>=0.23",
]
```

tree-sitter 是可选功能——如果导入失败（比如未安装），
代码理解工具退化为"不可用"，Agent 回退到 Phase 2 的纯 read_file 模式。
项目骨架注入也相应退化为只使用 list_dir 的简单目录树。

---

## 7. 实施顺序

| 步骤 | 内容 | 预计测试数 |
|------|------|-----------|
| 1 | `src/macs/tools/code_intel.py` — CodeIndex + AST 解析 | +12 |
| 2 | `src/macs/agent.py` — 注册 3 个新工具 + 项目骨架注入 | +3 |
| 3 | `src/macs/prompts.py` — 更新系统提示词 | 0 |
| 4 | `src/macs/agent.py` — AgentContract + 4 门控点 | +8 |
| 5 | `src/macs/config.py` — 新增配置字段 | +2 |
| 6 | `tests/evals/tasks/l8_*` — L8 评测任务 | 自包含 |
| 7 | `tests/evals/tasks/l9_*` — L9 评测任务 | 自包含 |
| 8 | `tests/evals/tasks/l10_*` — L10 评测任务 | 自包含 |
| 9 | `tests/evals/run_evals.py` — 注册 L8-L10 | 0 |
| 10 | 跑完整评测 L1-L10，建立单体 2.0 基线 | — |

预计新增约 25 个测试。完成后总测试数 ~125。

---

## 8. 验收标准

### M3.1 验收

| 项目 | 标准 |
|------|------|
| 单元测试 | `test_code_intel.py` 全过 |
| 工具可用性 | Agent 能成功调用 3 个新工具并获得正确结果 |
| 项目骨架 | 启动时自动注入，token 数 < 500 |
| 容错 | tree-sitter 不可用时优雅退化 |
| 性能 | 1000 行项目的全量索引 < 2 秒 |

### M3.2 验收

| 项目 | 标准 |
|------|------|
| 单元测试 | `test_gates.py` 全过 |
| 编辑前验证 | 未读文件的 edit_file 被阻断 |
| lint 门控 | 引入语法错误后 Agent 收到 lint 反馈 |
| 预算门控 | 超过预算后任务终止 |
| 配置覆盖 | MACS.md 中的 [AGENT_CONTRACT] 生效 |

### 综合验收（单体 2.0 基线）

| 项目 | 标准 |
|------|------|
| L1-L7 回归 | 成功率 ≥ Phase 2 基线（100%），无退化 |
| L8 首轮 | 成功率 > 50%（2 次运行中至少 1 次成功） |
| L9 首轮 | 有运行数据（成功率不设下限，用于基线对比） |
| L10 首轮 | 有运行数据（成功率不设下限，用于基线对比） |
| 代码理解工具使用率 | L8-L10 中 Agent 调用代码理解工具的比例 > 50% |
| 门控触发 | L1-L10 中至少有门控触发的实例 |

---

## 9. 风险与缓解

| 风险 | 缓解 |
|------|------|
| tree-sitter 解析 Python 3.12+ 新语法失败 | tree-sitter-python 持续更新；失败时该文件退化为"无符号信息" |
| Agent 不主动使用新工具 | 系统提示词强引导 + 项目骨架暗示工具的存在 |
| lint 门控产生过多噪音 | 只检查 E（错误）和 F（逻辑错误），不检查风格类规则 |
| 评测任务设计偏差（太简单或太难） | 先在 mock 模式下验证任务合理性，再跑真实 LLM |
| L8-L10 任务代码编写工作量大 | 逐个任务实现，每个验证后再开始下一个 |

---

## 10. 文档更新计划

| 文档 | 更新内容 |
|------|---------|
| `docs/progress.md` | 追加 M3.1 / M3.2 章节 |
| `docs/backlog.md` | 标记 B-017（MCP）仍推迟；新增 M3.1/M3.2 相关问题 |
| `README.md` | 新增代码理解工具和门控的使用说明 |
| `docs/ideas.md` | 记录评测数据和新发现 |
