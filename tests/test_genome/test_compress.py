"""Tests for context compression."""

from __future__ import annotations

from pano.genome.compress import (
    _trim_tool_outputs,
    compress_messages,
    estimate_tokens,
)


def _make_config(window: int = 32000, keep_last: int = 3) -> dict:
    return {"agent": {"context_window": window, "keep_last_messages": keep_last}}


def test_estimate_tokens_empty():
    assert estimate_tokens([]) == 0


def test_estimate_tokens_basic():
    msgs = [{"content": "a" * 150}]
    tokens = estimate_tokens(msgs)
    assert 30 < tokens < 200  # flexible: algorithm may evolve


def test_no_compression_under_threshold():
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "hi"},
    ]
    result = compress_messages(msgs, _make_config())
    assert result == msgs


def test_compression_keeps_system_and_recent():
    sys_msg = {"role": "system", "content": "s" * 100}
    old_msgs = [{"role": "user", "content": f"old-{i}"} for i in range(20)]
    recent = [{"role": "user", "content": f"recent-{i}"} for i in range(3)]
    all_msgs = [sys_msg] + old_msgs + recent

    config = _make_config(window=100, keep_last=3)
    result = compress_messages(all_msgs, config)

    assert result[0] == sys_msg
    assert "压缩" in result[1]["content"]
    assert result[-3:] == recent


def test_trim_tool_outputs_preserves_recent():
    """v2.98: Recent tool outputs should not be trimmed."""
    msgs = [
        {"role": "tool", "content": "x" * 5000},
        {"role": "user", "content": "hi"},
        {"role": "tool", "content": "y" * 5000},
    ]
    result = _trim_tool_outputs(msgs, max_chars=100)
    assert len(result[-1]["content"]) == 5000


def test_trim_tool_outputs_trims_old():
    """v2.98: Old large tool outputs should be trimmed."""
    msgs = [
        {"role": "tool", "content": "x" * 5000},
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
        {"role": "user", "content": "c"},
        {"role": "user", "content": "d"},
        {"role": "user", "content": "e"},
    ]
    result = _trim_tool_outputs(msgs, max_chars=100)
    assert len(result[0]["content"]) < 5000
    assert "截断" in result[0]["content"]
