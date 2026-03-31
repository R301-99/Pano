"""Tests for Planner — prompt structure and module interface."""

from __future__ import annotations

from pano.core.planner import PLANNER_SYSTEM


def test_planner_prompt_contains_role():
    assert "Planner" in PLANNER_SYSTEM
    assert "技术架构师" in PLANNER_SYSTEM


def test_planner_prompt_mentions_coder():
    assert "Coder" in PLANNER_SYSTEM


def test_planner_prompt_has_reflection():
    assert "自我反思" in PLANNER_SYSTEM


def test_planner_prompt_has_output_format():
    assert "任务理解" in PLANNER_SYSTEM
    assert "技术方案" in PLANNER_SYSTEM
    assert "Coder 指令" in PLANNER_SYSTEM
    assert "风险提示" in PLANNER_SYSTEM
