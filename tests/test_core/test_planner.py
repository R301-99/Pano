"""Tests for Planner — prompt structure and module interface."""

from __future__ import annotations

from pano.core.planner import PLANNER_SYSTEM


def test_planner_prompt_contains_role():
    assert "Planner" in PLANNER_SYSTEM
    assert "技术架构师" in PLANNER_SYSTEM


def test_planner_prompt_mentions_coder():
    assert "Coder" in PLANNER_SYSTEM


def test_planner_prompt_has_workspace_paths():
    assert "read_file" in PLANNER_SYSTEM
    assert "edit_file" in PLANNER_SYSTEM


def test_planner_prompt_has_output_format():
    assert "任务理解" in PLANNER_SYSTEM
    assert "步骤" in PLANNER_SYSTEM


def test_planner_prompt_v299_restrictions():
    """v2.99: Planner mentions cognitive guardrails."""
    assert "bash" in PLANNER_SYSTEM.lower()
    assert "预算" in PLANNER_SYSTEM
    assert "3 次" in PLANNER_SYSTEM or "拦截" in PLANNER_SYSTEM


def test_planner_prompt_mentions_read_limits():
    """v2.99: Planner tells Coder about read limits."""
    assert "同一文件最多读取" in PLANNER_SYSTEM or "拦截" in PLANNER_SYSTEM


def test_coder_contract_exists():
    from pano.core.planner import _CODER_CONTRACT
    assert "read_file" in _CODER_CONTRACT
    assert "edit_file" in _CODER_CONTRACT
    assert "bash" in _CODER_CONTRACT
    assert "禁用" in _CODER_CONTRACT


def test_coder_contract_has_guardrails():
    """v2.99: Contract includes cognitive guardrails."""
    from pano.core.planner import _CODER_CONTRACT
    assert "护栏" in _CODER_CONTRACT or "同一文件" in _CODER_CONTRACT
    assert "预算" in _CODER_CONTRACT
