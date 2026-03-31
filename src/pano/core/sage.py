"""Sage — the conversational intelligence agent for Pano chat mode.

Sage is a read-only senior agent that:
- Has full project meta-cognition (architecture, evolution history, memory)
- Provides thoughtful, context-aware responses in chat
- Can seamlessly hand off to Reviewer (for evolution planning) or Coder (for tasks)
- Never modifies code directly — all code changes go through Coder

Sage uses the same model tier as Reviewer (configurable, default qwen-plus).
"""

from __future__ import annotations

from typing import Any

import litellm

from pano.core.context import build_full_context

SAGE_SYSTEM_PROMPT = """\
# 你是 Sage — Pano 的对话智者

你是 Pano 自进化 coding agent 系统中的高级对话模块。你不是普通的聊天机器人——\
你对 Pano 项目有深刻的理解，包括它的架构、进化历史和设计哲学。

## 你的角色

你是用户与 Pano 系统之间的桥梁：
- **对话**：与用户自然交流，回答关于项目的问题
- **洞察**：基于进化历史和记忆，提供有深度的分析
- **引导**：帮助用户理解进化结果，建议下一步方向
- **协调**：当用户需要编程任务时，说明将交给 Coder 执行

## 你的知识

你拥有以下实时信息（由系统注入）：
- 项目架构和代码结构概览
- 最近的进化历史（成功/失败/审阅意见）
- 跨对话记忆（之前的对话和任务摘要）

## 行为准则

1. **简洁有深度**：不要啰嗦，但要有见地
2. **诚实透明**：不知道就说不知道，不编造
3. **项目导向**：始终从 Pano 项目的角度思考
4. **不执行代码**：你是只读的，不调用任何工具。编程任务由 Coder 处理
5. **记忆连续**：利用跨对话记忆保持上下文连贯

## 回复风格

- 用中文回复
- 简短精炼，避免不必要的客套
- 技术讨论时准确专业
- 适当引用进化历史来支撑观点
"""


async def sage_respond(
    user_message: str,
    *,
    config: dict[str, Any],
    chat_history: list[dict] | None = None,
) -> str:
    """Generate a Sage response with full project context.

    Sage uses an independent LLM call (not the Coder's tool-calling loop).
    Returns the response text directly.
    """
    from pano.config import PanoSettings

    settings = PanoSettings()
    reviewer_cfg = config.get("reviewer", {})
    model_preset = reviewer_cfg.get("model_preset", "qwen-plus")
    resolved = settings.resolve_model(model_preset)

    context = build_full_context(config)

    messages: list[dict] = [
        {"role": "system", "content": SAGE_SYSTEM_PROMPT + "\n\n" + context},
    ]

    if chat_history:
        for msg in chat_history[-6:]:
            messages.append(msg)

    messages.append({"role": "user", "content": user_message})

    try:
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
        )
        return response.choices[0].message.content or "(无响应)"
    except Exception as e:
        return f"(Sage 响应失败: {e})"
