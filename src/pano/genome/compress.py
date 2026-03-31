"""Context compression — keeps the message list within token budget (M2)."""

from __future__ import annotations

from typing import Any


def estimate_tokens(messages: list[dict]) -> int:
    """Rough token estimate. ~1.5 chars per token for mixed CJK/English."""
    total = sum(len(str(m.get("content", ""))) for m in messages)
    return int(total / 1.5)


def compress_messages(messages: list[dict], config: dict[str, Any]) -> list[dict]:
    """Compress context: keep system prompt + most recent N messages.

    Intentionally simple. This is a prime evolution target.
    """
    agent_cfg = config.get("agent", {})
    window = agent_cfg.get("context_window", 32000)
    threshold = int(window * 0.8)

    if estimate_tokens(messages) <= threshold:
        return messages

    system = messages[0] if messages and messages[0]["role"] == "system" else None
    keep_last = agent_cfg.get("keep_last_messages", 10)
    recent = messages[-keep_last:]

    result: list[dict] = []
    if system and system not in recent:
        result.append(system)
    result.append({
        "role": "user",
        "content": "[上下文已压缩：早期对话历史被移除。请基于最近的消息继续。]",
    })
    result.extend(recent)
    return result
