"""Tests for Sage — system prompt and module structure."""

from __future__ import annotations

from pano.core.sage import SAGE_SYSTEM_PROMPT


def test_sage_prompt_contains_role():
    assert "Sage" in SAGE_SYSTEM_PROMPT
    assert "对话智者" in SAGE_SYSTEM_PROMPT


def test_sage_prompt_is_readonly():
    assert "只读" in SAGE_SYSTEM_PROMPT or "不执行代码" in SAGE_SYSTEM_PROMPT
