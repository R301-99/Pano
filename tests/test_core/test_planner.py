"""Tests for Planner — prompt structure and module interface."""

from __future__ import annotations

from pano.core.planner import PLANNER_SYSTEM


def test_planner_prompt_contains_role():
    assert "Planner" in PLANNER_SYSTEM
    assert "技术架构师" in PLANNER_SYSTEM


def test_planner_prompt_mentions_coder():
    assert "Coder" in PLANNER_SYSTEM


def test_planner_prompt_has_workspace_paths():
    """v2.97: Planner must tell Coder exact file paths."""
    assert "cli.py" in PLANNER_SYSTEM
    assert "genome/agent.py" in PLANNER_SYSTEM
    assert "read_file" in PLANNER_SYSTEM
    assert "edit_file" in PLANNER_SYSTEM


def test_planner_prompt_has_output_format():
    assert "任务理解" in PLANNER_SYSTEM
    assert "步骤" in PLANNER_SYSTEM
