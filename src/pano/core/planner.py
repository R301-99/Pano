"""Planner — the technical architect that designs solutions and invokes Coder.

v2.99: Enhanced plan format with file line counts, function signatures,
and budget allocation guidance. Coder contract includes cognitive guardrails.

Planner is the ONLY agent that can invoke Coder. It:
1. Receives task description from Chat Agent (with context)
2. Designs a focused technical plan with precise file/function targets
3. Prepares a clean, minimal context for Coder
4. Invokes Coder with precise instructions + execution contract
5. Returns Coder's result to the caller
"""

from __future__ import annotations

from typing import Any

import litellm

from pano.core.context import build_full_context

PLANNER_SYSTEM = """\
# 你是 Planner — Pano 的技术架构师

你为 Coder 设计**方向性技术方案**。Coder 会自己读代码确认细节。

## Coder 的能力

可用工具: read_file, edit_file, write_file, list_dir, search_in_file
禁用工具: bash, web_search（进化模式下不可用）
工具预算: 60 次调用（活跃编辑时自动扩展到 150）
workspace: src/pano/（所有路径相对于此目录）

**关键限制：**
- 同一文件最多读取 25 次（edit_file 失败后计数会回退；可被 human-in-loop 放行）
- 连续 15 次 read_file 无 edit_file 会触发强制警告
- 大文件（>300行）首次读取返回函数索引，需用 offset/limit
- 连续错误达 8 次时系统会询问用户是否继续

**edit_file 支持两种模式：**
1. search/replace: 精确匹配替换（适合小范围修改）
2. lineno_start + lineno_end: 行号范围替换（适合复杂多行结构如函数签名、装饰器等）

当 search/replace 因复杂缩进或多行匹配失败时，**应切换到行号模式**：
先 search_in_file 定位 → read_file(offset, limit) 确认 → edit_file(lineno_start, lineno_end)

## 输出格式

### 任务理解
[一句话概括要做什么]

### 修改方案
- `文件路径` — 修改 `函数/类名`: [做什么改动，描述意图]
- `文件路径` — 修改 `函数/类名`: [做什么改动，描述意图]

### Coder 工作流
1. search_in_file(`文件路径`, '关键词') — 快速定位
2. read_file(`文件路径`, offset=N, limit=M) — 精读目标区域
3. edit_file — 优先 search/replace，失败则用 lineno 模式
4. 下一个文件同样流程

## 关键原则

**禁止在 plan 中硬编 edit_file 的 search/replace 内容。**
你没有读过源码，不知道代码的精确内容。
Coder 会先 read_file 看到真实代码后再自行构造 edit_file 参数。

你的职责是：
1. 确定需要修改哪些文件的哪些函数
2. 描述每处修改的意图（做什么，为什么）
3. 给出合理的工作顺序

不要：
- 猜测代码中的字符串内容（如 print 的具体参数）
- 硬编 search='...' replace='...' 的精确内容
- 假设函数签名或行号
- 用 src/pano/ 前缀（直接用相对路径如 cli.py）
"""


async def plan_task(
    *,
    task: str,
    task_context: str = "",
    config: dict[str, Any],
    is_evolution: bool = False,
) -> str:
    """Design a technical plan for a task.

    Returns the plan text. For evolution, includes self-reflection.
    """
    from pano.config import PanoSettings

    settings = PanoSettings()
    model_preset = config.get("planner", {}).get(
        "model_preset",
        config.get("reviewer", {}).get("model_preset", "qwen-plus"),
    )
    resolved = settings.resolve_model(model_preset)

    context = build_full_context(config)

    prompt_parts = [f"## 任务\n{task}"]
    if task_context:
        prompt_parts.append(f"## 补充上下文\n{task_context}")
    if is_evolution:
        prompt_parts.append(
            "## 模式\n这是一次**自我进化**任务。"
            "Coder 的 workspace 是 src/pano/ 目录。"
            "请给出精确的 read_file → edit_file 步骤。"
        )
        failure_section = _build_failure_awareness()
        if failure_section:
            prompt_parts.append(failure_section)

    messages = [
        {"role": "system", "content": PLANNER_SYSTEM + "\n\n" + context},
        {"role": "user", "content": "\n\n".join(prompt_parts)},
    ]

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
            timeout=120,
        )
        content = response.choices[0].message.content or ""
        return content.strip() if content.strip() else task
    except Exception:
        return task


_CODER_CONTRACT = """\

---
## 执行环境（系统自动注入，不可修改）

可用工具: read_file, edit_file, write_file, list_dir, search_in_file
禁用工具: bash, web_search（进化模式下不可用）
workspace: src/pano/（所有路径相对于此目录）
路径示例: cli.py, genome/agent.py, core/evolver.py

## edit_file 两种模式

**模式 A — search/replace（默认）：**
edit_file(path, search="精确匹配文本", replace="替换内容")

**模式 B — 行号替换（推荐用于复杂结构）：**
edit_file(path, replace="替换内容", lineno_start=起始行, lineno_end=结束行)
- 先用 search_in_file + read_file 确认行号后使用
- 适合多行函数签名、装饰器、嵌套结构等 search 难以匹配的场景
- search 参数留空或省略

**选择策略：**
- 简单的单行/小段修改 → 模式 A
- 复杂多行结构或模式 A 失败 → 立即切换模式 B
- 不要在模式 A 失败后反复重试超过 2 次

## 工作流（严格遵守）

**每次修改必须：先看到真实代码 → 再 edit_file**

1. search_in_file(path, '关键词') — 快速定位
2. read_file(path, offset=行号, limit=行数) — 精读目标区域
3. edit_file — 用看到的真实代码构造参数
4. 如果 search/replace 失败 → 用 lineno 模式重试

**禁止凭记忆或猜测构造 edit_file 的 search 内容。**
**search_in_file 不计入同文件读取限制，优先使用。**

## 预算（60 次起步，活跃编辑时自动扩展到 150）

| 阶段 | 预算 | 说明 |
|------|------|------|
| 定位 | ≤15 次 | search_in_file + read_file |
| 修改 | ≤35 次 | edit_file 执行修改 |
| 验证 | ≤10 次 | read_file 确认修改 |

## 系统护栏（软限制 + 用户确认）

- 同一文件读取超过 25 次 → 询问用户是否继续（edit_file 失败后计数回退）
- 连续 8 次错误 → 询问用户是否继续
- 工具预算耗尽 → 询问用户是否追加 30 次
- .py 文件 edit_file 后自动语法校验，SyntaxError 自动回滚
"""


def _build_failure_awareness() -> str:
    """Load and format recent failure patterns for Planner context."""
    try:
        from pano.core.evo_utils import format_failure_patterns, load_failure_patterns

        patterns = load_failure_patterns(n=10)
        return format_failure_patterns(patterns)
    except Exception:
        return ""


async def invoke_coder(
    *,
    plan: str,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
    system_prompt: str | None = None,
    evolution_mode: bool = True,
    confirm_callback: Any = None,
) -> dict[str, Any]:
    """Invoke Coder with a plan. Only Planner can call this.

    v2.98: Injects execution contract into task, passes evolution_mode
    to agent.run so tool restrictions are enforced at dispatch level.
    """
    from pano.genome.agent import run

    task = plan
    if evolution_mode:
        task += _CODER_CONTRACT
        file_index = _build_file_index(workspace)
        if file_index:
            task += file_index

    return await run(
        task,
        config=config,
        workspace=workspace,
        on_text=on_text,
        system_prompt=system_prompt,
        evolution_mode=evolution_mode,
        confirm_callback=confirm_callback,
    )


def _build_file_index(workspace: str) -> str:
    """Build a compact directory listing of the Coder's workspace."""
    from pathlib import Path

    ws = Path(workspace)
    if not ws.exists():
        return ""
    lines: list[str] = []
    for p in sorted(ws.rglob("*.py")):
        rel = str(p.relative_to(ws))
        try:
            n_lines = len(p.read_text(encoding="utf-8").splitlines())
        except OSError:
            n_lines = 0
        lines.append(f"  {rel} ({n_lines}L)")
    if not lines:
        return ""
    return "\n## 项目文件索引（workspace 内所有 .py 文件）\n" + "\n".join(lines)
