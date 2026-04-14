"""Context compression — keeps the message list within token budget.

v2.99: Aggressive compression of old read_file outputs to metadata-only,
since Coder should already have the information. Preserves last 6 messages.
"""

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

    Examples:
        >>> messages = [{"role": "user", "content": "hello world"}]
        >>> estimate_tokens(messages)
        20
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


def _merge_consecutive_tool_messages(messages: list[dict]) -> list[dict]:
    """Merge consecutive tool messages with same tool_call_id or identical name.

    Strategy:
    - Scan for consecutive role=="tool" segments
    - If same tool_call_id AND JSON-like content, try merging into single object with array
    - If same name AND plain text that can be safely concatenated, join with separator
    - Always preserve tool_call_id/name metadata
    - Add [x merged] hint for transparency

    Conservative design: if merging is unsafe, fall back to keeping original messages.
    """
    if not messages:
        return messages

    result: list[dict] = []
    i = 0
    while i < len(messages):
        msg = messages[i]

        # Not a tool message? Just append
        if msg.get("role") != "tool":
            result.append(msg)
            i += 1
            continue

        # Found a tool message; look ahead for consecutive ones
        merged_group: list[dict] = [msg]
        j = i + 1

        while j < len(messages):
            next_msg = messages[j]
            if next_msg.get("role") != "tool":
                break  # Non-tool message breaks the sequence

            # Check mergeability conditions
            curr_call_id = msg.get("tool_call_id")
            next_call_id = next_msg.get("tool_call_id")

            if curr_call_id and next_call_id and curr_call_id == next_call_id:
                # Safe to merge
                merged_group.append(next_msg)
                msg = next_msg  # Update for subsequent iterations
                j += 1
            else:
                # Different tool_call_id or none; cannot safely merge
                break

        # Perform the actual merge
        if len(merged_group) > 1:
            merged_msg = _attempt_merge_messages(merged_group)
            result.append(merged_msg)
            i = j
        else:
            result.append(msg)
            i += 1

    return result


def _attempt_merge_messages(group: list[dict]) -> dict:
    """Attempt to merge a group of consecutive tool messages.

    Returns a single merged message with:
    - Preserved tool_call_id and name from first message
    - Combined content (JSON array or text concat with hints)
    - Metadata indicating number of merged items
    """
    if not group:
        raise ValueError("Group must contain at least one message")

    first = group[0]
    call_id = first.get("tool_call_id")
    name = first.get("name")
    base_role = first.get("role", "tool")

    contents: list[str] = []
    has_json = False

    for m in group:
        content = m.get("content", "")
        contents.append(content)
        # Detect if content looks like JSON (not empty starts with { or [)
        stripped = content.strip()
        if stripped and (stripped.startswith("{") or stripped.startswith("[")):
            has_json = True

    if has_json:
        # Try to parse all as JSON and merge into an array
        json_objs: list[dict | list] = []
        all_valid = True
        for c in contents:
            try:
                obj = json.loads(c)
                json_objs.append(obj)
            except json.JSONDecodeError:
                all_valid = False
                break

        if all_valid and len(json_objs) >= 2:
            # Merge into array with metadata
            merged_content = json.dumps(
                {"__merged__": True, "count": len(json_objs), "data": json_objs},
                ensure_ascii=False,
            )
        else:
            # Fallback: concatenate with separator
            merged_content = "\n\n--- MERGED SEPARATOR ---\n\n".join(contents)
    else:
        # Plain text: concatenate with separator
        merged_content = "\n\n--- MERGED SEPARATOR ---\n\n".join(contents)

    return {
        "role": base_role,
        "tool_call_id": call_id,
        "name": name,
        "content": merged_content + f"\n\n[Merged {len(group)} tool outputs]",
    }


def _summarize_read_output(content: str) -> str:
    """Aggressively compress old read_file output to just metadata."""
    lines = content.splitlines()
    if not lines:
        return content
    first_line = lines[0]
    if "##" in first_line and "智能摘要" in first_line:
        return first_line + "\n[已压缩：智能摘要内容已移除]"
    numbered_count = sum(
        1 for ln in lines if ln and len(ln) > 6 and ln[:6].strip().isdigit()
    )
    if numbered_count > 5:
        return (
            f"[已读取文件: {numbered_count} 行内容已压缩。"
            "如需重新查看，请再次 read_file。]"
        )
    return content


def _trim_tool_outputs(
    messages: list[dict], max_chars: int = 3000
) -> list[dict]:
    """Trim large tool outputs to head+tail, preserving recent ones in full.

    v2.99: Also aggressively compresses old read_file outputs to metadata-only,
    since the Coder should already have the information it needs.
    Only trims tool messages that are NOT in the last 6 messages.
    """
    if len(messages) <= 6:
        return messages

    result: list[dict] = []
    cutoff = len(messages) - 6

    for i, msg in enumerate(messages):
        if i >= cutoff or msg.get("role") != "tool":
            result.append(msg)
            continue

        content = msg.get("content", "")
        if not isinstance(content, str):
            result.append(msg)
            continue

        is_read_output = (
            any(
                ln and len(ln) > 6 and ln[:6].strip().isdigit()
                for ln in content.splitlines()[:3]
            )
            or "智能摘要" in content[:100]
        )

        if is_read_output and len(content) > 500:
            result.append({
                **msg,
                "content": _summarize_read_output(content),
            })
        elif len(content) > max_chars:
            half = max_chars // 2 - 30
            trimmed = (
                content[:half]
                + f"\n[... 截断 {len(content)} → {max_chars} 字符 ...]\n"
                + content[-half:]
            )
            result.append({**msg, "content": trimmed})
        else:
            result.append(msg)

    return result


def compress_messages(messages: list[dict], config: dict[str, Any]) -> list[dict]:
    """Compress context: trim tool outputs, then drop old messages if needed.

    v2.98: Two-phase compression —
    Phase 1: Trim large tool outputs (keep head+tail)
    Phase 2: If still over budget, drop old messages (keep system + recent N)
    """
    agent_cfg = config.get("agent", {})
    window = agent_cfg.get("context_window", 32000)
    threshold = int(window * 0.8)

    processed = _merge_consecutive_tool_messages(messages)
    processed = _trim_tool_outputs(processed)

    if estimate_tokens(processed) <= threshold:
        return processed

    system = messages[0] if messages and messages[0]["role"] == "system" else None
    keep_last = agent_cfg.get("keep_last_messages", 10)
    recent = processed[-keep_last:]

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

    Drops: leading orphan tool messages, trailing assistant with tool_calls
    that have no corresponding tool responses anywhere after them.
    """
    if not messages:
        return messages

    first_valid = 0
    for i, msg in enumerate(messages):
        if msg.get("role") == "tool":
            first_valid = i + 1
        else:
            break

    result = messages[first_valid:] if first_valid > 0 else list(messages)

    cleaned: list[dict] = []
    for i, msg in enumerate(result):
        if not msg.get("tool_calls"):
            cleaned.append(msg)
            continue
        expected_ids = {
            tc.get("id") or tc.get("tool_call_id", "")
            for tc in msg.get("tool_calls", [])
        }
        expected_ids.discard("")
        following_ids = {
            m.get("tool_call_id", "")
            for m in result[i + 1:]
            if m.get("role") == "tool"
        }
        if expected_ids and expected_ids.intersection(following_ids):
            cleaned.append(msg)

    return cleaned
