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
    assert "修改方案" in PLANNER_SYSTEM or "工作流" in PLANNER_SYSTEM


def test_planner_prompt_v299_restrictions():
    """v2.99+: Planner mentions key constraints."""
    assert "禁止" in PLANNER_SYSTEM or "不要" in PLANNER_SYSTEM
    assert "read_file" in PLANNER_SYSTEM
    assert "5 次" in PLANNER_SYSTEM or "同一文件" in PLANNER_SYSTEM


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


def test_build_failure_awareness_empty(tmp_path):
    """v3.0: Returns empty string when no failures exist."""
    from unittest.mock import patch

    from pano.core.planner import _build_failure_awareness

    log = tmp_path / "evolution.jsonl"
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        result = _build_failure_awareness()
    assert result == ""


def test_build_failure_awareness_with_failures(tmp_path):
    """v3.0: Returns failure pattern section when failures exist."""
    import json
    from unittest.mock import patch

    from pano.core.planner import _build_failure_awareness

    log = tmp_path / "evolution.jsonl"
    log.write_text(
        json.dumps({
            "generation": 1, "test_passed": False, "reverted": True,
            "hint": "optimize read_file",
            "coder_diagnostics": {"has_edit": False, "failure_reason": "dead loop"},
        }) + "\n"
    )
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        result = _build_failure_awareness()
    assert "历史进化失败模式" in result
    assert "Gen1" in result
