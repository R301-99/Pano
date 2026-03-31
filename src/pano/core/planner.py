"""Planner — the technical architect that designs solutions and invokes Coder.

Planner is the ONLY agent that can invoke Coder. It:
1. Receives task description from Chat Agent (with context)
2. Designs a focused technical plan (not overly specific implementation)
3. Prepares a clean, minimal context for Coder
4. Invokes Coder with precise instructions
5. Returns Coder's result to the caller

For evolution: Planner also does self-reflection based on evolution history.
"""

from __future__ import annotations

from typing import Any

import litellm

from pano.core.context import build_full_context

PLANNER_SYSTEM = """\
# 你是 Planner — Pano 的技术架构师

你是 Pano 系统中唯一能调用 Coder 的高级 agent。你的职责是：
1. 理解 Chat Agent 传来的任务需求和上下文
2. 设计**不过于具体**的技术方案（方向 + 约束，不写具体代码）
3. 为 Coder 准备**精炼的上下文**（只给相关文件，不给全部）
4. 将任务指令交给 Coder 执行

## 规划原则

1. **精确路径**：告诉 Coder 文件路径（相对于 src/pano/），\
如 `cli.py`、`genome/compress.py`
2. **方向而非实现**：告诉 Coder "在哪个文件做什么"，不写具体代码
3. **风险标注**：标出可能影响其他模块的改动
4. **一次一事**：每次只解决一个问题

## Coder 的 workspace

Coder 的工作目录是 `src/pano/`，它能看到：
- `cli.py` — CLI 入口
- `config.py` — 配置管理
- `core/` — 高级 agent 模块（全部可修改）
- `genome/` — 核心能力代码（全部可修改）

路径示例：`read_file(path='cli.py')`、`read_file(path='genome/tool_impl/bash.py')`

## 进化模式的自我反思

当处理进化任务时，请先回顾：
- 过去成功的进化有什么共同特征？
- 过去失败的进化踩了什么坑？
- 本次方向是否在重复已知的失败模式？

## 输出格式（纯文本）

### 任务理解
[一句话]

### 技术方案
- 修改 [file.py]：[做什么，不写代码]

### Coder 指令
[给 Coder 的精确指令，包含要读哪些文件、改什么、注意什么]

### 风险提示
- [可能的副作用]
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
    reviewer_cfg = config.get("reviewer", {})
    model_preset = reviewer_cfg.get("model_preset", "qwen-plus")
    resolved = settings.resolve_model(model_preset)

    context = build_full_context(config)

    prompt_parts = [f"## 任务\n{task}"]
    if task_context:
        prompt_parts.append(f"## 补充上下文\n{task_context}")
    if is_evolution:
        prompt_parts.append(
            "## 模式\n这是一次**自我进化**任务。"
            "Coder 的 workspace 是 genome/ 目录。"
            "请在方案中包含自我反思。"
        )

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
        )
        content = response.choices[0].message.content or ""
        return content.strip() if content.strip() else task
    except Exception:
        return task


async def invoke_coder(
    *,
    plan: str,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
    system_prompt: str | None = None,
) -> dict[str, Any]:
    """Invoke Coder with a plan. Only Planner can call this.

    Coder gets a clean context: just the plan as its task.
    Returns the standard agent result dict.
    """
    from pano.genome.agent import run

    return await run(
        plan,
        config=config,
        workspace=workspace,
        on_text=on_text,
        system_prompt=system_prompt,
    )
