"""Tests for Chat Agent — action parsing and decision structure."""

from __future__ import annotations

from pano.core.chat_agent import (
    CHAT_AGENT_SYSTEM,
    _extract_json_from_text,
    _parse_chat_action,
)


def test_chat_agent_prompt_contains_role():
    assert "Chat Agent" in CHAT_AGENT_SYSTEM
    assert "统一入口" in CHAT_AGENT_SYSTEM


def test_chat_agent_prompt_defines_actions():
    assert "respond" in CHAT_AGENT_SYSTEM
    assert "delegate_planner" in CHAT_AGENT_SYSTEM
    assert "delegate_evolve" in CHAT_AGENT_SYSTEM


def test_parse_respond_action():
    content = '{"action": "respond", "message": "你好"}'
    result = _parse_chat_action(content, "原始消息")
    assert result["action"] == "respond"
    assert result["message"] == "你好"


def test_parse_delegate_planner():
    content = '{"action": "delegate_planner", "task": "写代码", "context": "ctx"}'
    result = _parse_chat_action(content, "帮我写代码")
    assert result["action"] == "delegate_planner"
    assert result["task"] == "写代码"


def test_parse_delegate_evolve():
    content = '{"action": "delegate_evolve", "hint": "优化压缩"}'
    result = _parse_chat_action(content, "进化")
    assert result["action"] == "delegate_evolve"
    assert result["hint"] == "优化压缩"


def test_parse_fallback_to_respond():
    result = _parse_chat_action("我不确定怎么回答", "你好")
    assert result["action"] == "respond"
    assert "不确定" in result["message"]


def test_extract_json_plain():
    data = _extract_json_from_text('{"action": "respond", "message": "hi"}')
    assert data is not None
    assert data["action"] == "respond"


def test_extract_json_markdown():
    text = '```json\n{"action": "respond", "message": "hi"}\n```'
    data = _extract_json_from_text(text)
    assert data is not None
    assert data["action"] == "respond"


def test_extract_json_unparseable():
    assert _extract_json_from_text("just text") is None
