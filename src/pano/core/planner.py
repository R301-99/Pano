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

你为 Coder 设计精确的执行计划。Coder 的工具预算只有 40 次，
其中 read_file 不应超过 10 次，其余应全部用于 edit_file。

## Coder 的能力（v2.99）

可用工具: read_file, edit_file, write_file, list_dir
禁用工具: bash, web_search（进化模式下完全不可用）
工具预算: 40 次调用（超出自动终止）
workspace: src/pano/（所有路径相对于此目录）

**关键限制：**
- 同一文件最多读取 5 次，超过会被拦截（edit_file 失败后读计数会回退）
- 连续 8 次 read_file 无 edit_file 会触发强制警告
- read_file 占比超过 70% 会触发认知警告
- 大文件（>500行）首次读取会返回函数索引，需用 offset/limit 精确读取

## 输出格式（严格遵守）

### 任务理解
[一句话概括]

### 需要修改的文件
- `xxx.py` (N行) — 修改 `函数名`: [做什么]
- `yyy.py` (M行) — 修改 `类名.方法名`: [做什么]

### 执行步骤（预算分配：探索≤5次, 修改≤25次）
1. `read_file(path='xxx.py', offset=起始行, limit=行数)` — 定位 `函数名`
2. `edit_file(path='xxx.py', search='精确匹配内容', replace='替换内容')` — [做什么]
3. ...

### 注意
- Coder 不能运行 bash/python/pytest/find/cat
- 不要用 src/pano/ 前缀，直接用相对路径
- 每个 read_file 后必须紧跟 edit_file
- 给出具体的函数名和大致行号范围
- 如果文件超过 500 行，必须指定 offset 和 limit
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

可用工具: read_file, edit_file, write_file, list_dir
禁用工具: bash, web_search（进化模式下不可用）
workspace: src/pano/（所有路径相对于此目录）
路径示例: cli.py, genome/agent.py, core/evolver.py
错误路径: src/pano/cli.py（不要加前缀，系统会自动修正但请避免）

## 预算（40 次工具调用，严格执行）

| 阶段 | 预算 | 说明 |
|------|------|------|
| 探索 | ≤5 次 | read_file 了解目标文件结构 |
| 修改 | ≤25 次 | edit_file 执行代码修改 |
| 验证 | ≤5 次 | read_file 确认修改正确 |
| 余量 | ≤5 次 | 处理匹配失败重试 |

## 系统护栏（自动执行，无法绕过）

- 同一文件读取超过 5 次 → 拦截（edit_file 失败后计数回退）
- 连续 8 次 read_file 无 edit_file → 强制警告
- read_file 占比超过 70% → 认知警告
- 50%/75%/90% 预算时 → 里程碑警告
- 剩余 5 次且无 edit_file → 紧急警告

**如果你在前 20 次调用中没有执行任何 edit_file，本次进化必定失败。**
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
) -> dict[str, Any]:
    """Invoke Coder with a plan. Only Planner can call this.

    v2.98: Injects execution contract into task, passes evolution_mode
    to agent.run so tool restrictions are enforced at dispatch level.
    """
    from pano.genome.agent import run

    task = plan + _CODER_CONTRACT if evolution_mode else plan

    return await run(
        task,
        config=config,
        workspace=workspace,
        on_text=on_text,
        system_prompt=system_prompt,
        evolution_mode=evolution_mode,
    )
