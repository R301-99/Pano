"""Context compression — keeps the message list within token budget."""

from __future__ import annotations

import json
from typing import Any


def _estimate_text_tokens(text: str) -> int:
    """Estimate tokens for a text string.

    Estimates based on character composition:
    - ASCII (Latin): ~0.75 tokens/char (~4 chars = 1 token)
    - CJK characters: ~1.3-1.5 tokens/char
    - JSON/code structures add overhead due to special characters
    """
    if not text:
        return 0

    ascii_count = sum(1 for c in text if ord(c) < 128)
    cjk_count = sum(1 for c in text if ord(c) > 127)
    rest = len(text) - ascii_count - cjk_count

    # Base estimates: ASCII ~0.75 t/c, CJK ~1.4 t/c
    tokens = (ascii_count * 0.75 + cjk_count * 1.4 + rest * 1.2)

    # Add overhead for JSON-like structures (indentation, brackets, etc.)
    json_chars = sum(text.count(c) for c in "{}[],:")
    tokens += json_chars * 0.3

    return int(tokens)


def _count_json_tokens(obj: dict | list | str) -> int:
    """Roughly count tokens from serialized JSON structure."""
    json_str = json.dumps(obj, ensure_ascii=False)
    # Each char has some token cost, plus structural overhead
    base = len(json_str) * 0.8
    # Account for whitespace and structure
    struct_overhead = sum(json_str.count(c) for c in "{}[],\n")
    return int(base + struct_overhead * 0.5)


def estimate_tokens(messages: list[dict]) -> int:
    """Estimate token usage of a message list.

    More accurate than simple char÷1.5. Accounts for:
    - Mixed CJK/English content ratios
    - JSON structures in tool calls
    - Role/content metadata overhead

    Returns: Approximate token count (±15% accuracy is acceptable for compression thresholds).
    """
    total = 0

    for msg in messages:
        # Base overhead per message (role key, content key formatting)
        total += 6  # Rough estimate for "role": "X", "content": "..." structure

        # Content tokens
        if isinstance(msg.get("content"), str):
            total += _estimate_text_tokens(msg["content"])

        # Tool call objects add significant JSON overhead
        if "tool_calls" in msg and msg["tool_calls"]:
            for tc in msg["tool_calls"]:
                total += _count_json_tokens(tc)

        # Tool response results may be large JSON strings
        if msg.get("role") == "tool" and isinstance(msg.get("content"), str):
            # Tool responses are often code/command output - estimate conservatively
            total += _estimate_text_tokens(msg["content"])

    return total


def compress_messages(messages: list[dict], config: dict[str, Any]) -> list[dict]:
    """Compress context: keep system prompt + most recent N messages.

    Preserves tool_call/tool message pairs to avoid LLM API errors.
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

    recent = _ensure_tool_pair_integrity(recent)

    result: list[dict] = []
    if system and system not in recent:
        result.append(system)
    result.append({
        "role": "user",
        "content": "[上下文已压缩：早期对话历史被移除。请基于最近的消息继续。]",
    })
    result.extend(recent)
    return result


def _ensure_tool_pair_integrity(messages: list[dict]) -> list[dict]:
    """Ensure tool responses have their corresponding tool_call messages.

    If the window starts with orphaned tool responses (no preceding
    assistant message with tool_calls), drop them to avoid API errors.
    """
    if not messages:
        return messages

    first_valid = 0
    for i, msg in enumerate(messages):
        if msg.get("role") == "tool":
            first_valid = i + 1
        else:
            break

    return messages[first_valid:] if first_valid > 0 else messages
