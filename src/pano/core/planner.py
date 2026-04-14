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
工具预算: 40 次调用（超出自动终止）
workspace: src/pano/（所有路径相对于此目录）

**关键限制：**
- 同一文件最多读取 5 次（edit_file 失败后计数会回退）
- 连续 8 次 read_file 无 edit_file 会触发强制警告
- 大文件（>500行）首次读取返回函数索引，需用 offset/limit

## 输出格式

### 任务理解
[一句话概括要做什么]

### 修改方案
- `文件路径` — 修改 `函数/类名`: [做什么改动，描述意图]
- `文件路径` — 修改 `函数/类名`: [做什么改动，描述意图]

### Coder 工作流
1. read_file(`文件路径`) — 阅读目标代码，确认实际结构
2. 根据实际看到的代码内容，执行 edit_file
3. read_file(下一个文件) — 阅读并确认
4. 执行 edit_file
...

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

## 工作流（严格遵守）

**每次修改必须：先看到真实代码 → 再 edit_file**

1. search_in_file(path, '关键词') — 快速定位目标代码位置
2. read_file(path, offset=行号, limit=行数) — 精读目标区域
3. 基于看到的**真实代码内容**构造 edit_file 的 search 参数
4. edit_file 执行修改（.py 文件会自动语法校验，SyntaxError 会自动回滚）
5. 如果 edit_file 失败，重新 read_file 确认后重试

**禁止凭记忆或猜测构造 edit_file 的 search 内容。**
**search_in_file 不计入同文件读取限制，优先使用。**

## 预算（40 次，严格执行）

| 阶段 | 预算 | 说明 |
|------|------|------|
| 探索 | ≤8 次 | read_file 了解目标文件 |
| 修改 | ≤22 次 | edit_file 执行修改 |
| 验证 | ≤5 次 | read_file 确认修改 |
| 重试 | ≤5 次 | 处理匹配失败 |

## 系统护栏（自动执行）

- 同一文件读取超过 5 次 → 拦截（edit_file 失败后计数回退）
- 连续 8 次 read_file 无 edit_file → 强制警告
- 前 20 次调用中无 edit_file → 进化必定失败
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
