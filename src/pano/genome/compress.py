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

    # 计算压缩前的 token 数
    before_tokens = estimate_tokens(messages)

    result: list[dict] = []
    if system and system not in recent:
        result.append(system)
    result.append({
        "role": "user",
        "content": "[上下文已压缩：早期对话历史被移除。请基于最近的消息继续。]",
    })
    result.extend(recent)

    # 计算压缩后的 token 数并添加对比信息
    after_tokens = estimate_tokens(result)
    saved_tokens = before_tokens - after_tokens
    reduction_pct = (saved_tokens / before_tokens * 100) if before_tokens > 0 else 0
    original_content = result[1]["content"] if len(result) > 1 else ""
    result[1]["content"] = (
        f"{original_content} [Token 数对比：压缩前 {before_tokens} tokens → 压缩后 {after_tokens} tokens，"
        f"节省 {saved_tokens} tokens ({reduction_pct:.1f}%)]"
    )

    return result


def count_messages(messages: list[dict]) -> dict[str, int]:
    """Count the number of messages for each role (system/user/assistant/tool).

    Args:
        messages: List of message dictionaries with 'role' key.

    Returns:
        Dictionary mapping role names to their counts.
    """
    counts = {"system": 0, "user": 0, "assistant": 0, "tool": 0}
    for message in messages:
        role = message.get("role", "")
        if role in counts:
            counts[role] += 1
    return counts
