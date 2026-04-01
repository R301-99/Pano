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

你为 Coder 设计精确的执行计划。

## Coder 的能力（v2.98）

可用工具: read_file, edit_file, write_file, list_dir
禁用工具: bash, web_search（进化模式下完全不可用）
工具预算: 40 次调用（超出自动终止）
workspace: src/pano/（所有路径相对于此目录）

## 路径示例

- `cli.py` — CLI 入口
- `config.py` — 配置管理
- `core/evolver.py` — 进化引擎
- `core/chat_agent.py` — Chat Agent
- `core/planner.py` — 你自己
- `core/reviewer.py` — Reviewer
- `genome/agent.py` — agent 循环
- `genome/tools.py` — 工具定义与分发
- `genome/compress.py` — 上下文压缩
- `genome/prompts.py` — 系统提示词
- `genome/memory.py` — 跨对话记忆
- `genome/config.toml` — 运行参数

## 输出格式（严格遵守）

### 任务理解
[一句话概括]

### 步骤
1. `read_file(path='xxx.py')` — 读取 [文件名]，定位 [函数名/类名]
2. `edit_file(path='xxx.py', search='...', replace='...')` — [做什么]

### 注意
- Coder 不能运行 bash/python/pytest/find/cat，不要在步骤中包含这些
- 不要用 src/pano/ 前缀，直接用相对路径
- 步骤要精确到具体函数和修改内容
- 控制步骤数量，Coder 工具预算有限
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
            "Coder 的 workspace 是 src/pano/ 目录。"
            "请给出精确的 read_file → edit_file 步骤。"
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


_CODER_CONTRACT = """\

---
## 执行环境（系统自动注入，不可修改）

可用工具: read_file, edit_file, write_file, list_dir
禁用工具: bash, web_search（进化模式下不可用）
workspace: src/pano/（所有路径相对于此目录）
路径示例: cli.py, genome/agent.py, core/evolver.py
错误路径: src/pano/cli.py（不要加前缀，系统会自动修正但请避免）
工具预算: 40 次调用（超出后自动终止）
"""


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
