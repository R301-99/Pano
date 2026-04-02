"""Tests for agent — evolve trigger parsing, path rewriting, cognitive checks."""

from __future__ import annotations

from pano.genome.agent import (
    Session,
    _check_budget_milestone,
    _check_final_budget,
    _check_read_without_edit,
    _check_same_file_reads,
    _parse_evolve_trigger,
    _rewrite_path_arg,
)


def test_exact_evolve():
    is_trigger, hint = _parse_evolve_trigger("进化")
    assert is_trigger
    assert hint == ""


def test_evolve_with_hint():
    is_trigger, hint = _parse_evolve_trigger("进化 优化压缩策略")
    assert is_trigger
    assert hint == "优化压缩策略"


def test_evolve_english():
    is_trigger, hint = _parse_evolve_trigger("evolve improve tools")
    assert is_trigger
    assert hint == "improve tools"


def test_evolve_exact_english():
    is_trigger, hint = _parse_evolve_trigger("evolve")
    assert is_trigger
    assert hint == ""


def test_not_evolve_substring():
    is_trigger, _ = _parse_evolve_trigger("我的进化论")
    assert not is_trigger


def test_not_evolve_random():
    is_trigger, _ = _parse_evolve_trigger("帮我写个游戏")
    assert not is_trigger


def test_self_evolve_with_hint():
    is_trigger, hint = _parse_evolve_trigger("自我进化 提升匹配能力")
    assert is_trigger
    assert hint == "提升匹配能力"


def test_evolve_strips_whitespace():
    is_trigger, hint = _parse_evolve_trigger("  进化 优化  ")
    assert is_trigger
    assert hint == "优化"


def test_rewrite_path_strips_src_pano():
    args = {"path": "src/pano/cli.py"}
    result = _rewrite_path_arg(args, evolution_mode=True)
    assert result["path"] == "cli.py"


def test_rewrite_path_no_change_normal():
    args = {"path": "src/pano/cli.py"}
    result = _rewrite_path_arg(args, evolution_mode=False)
    assert result["path"] == "src/pano/cli.py"


def test_rewrite_path_already_relative():
    args = {"path": "genome/agent.py"}
    result = _rewrite_path_arg(args, evolution_mode=True)
    assert result["path"] == "genome/agent.py"


def test_session_metrics():
    session = Session(config={}, workspace="/tmp")
    assert session.tool_calls_count == 0
    assert session.errors_count == 0
    result = session.to_result()
    assert "tool_calls_count" in result
    assert "errors_count" in result
    assert "elapsed_seconds" in result
    assert "tool_distribution" in result
    assert "has_edit" in result


def test_session_evolution_mode():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    assert session.evolution_mode is True


def test_session_read_files_tracking():
    """v2.99: Session tracks per-file read counts."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    assert session._read_files == {}
    session._read_files["cli.py"] = 2
    assert session._read_files["cli.py"] == 2


def test_session_tool_type_counts():
    """v2.99: Session tracks tool type distribution."""
    session = Session(config={}, workspace="/tmp")
    session._tool_type_counts["read_file"] += 3
    session._tool_type_counts["edit_file"] += 1
    result = session.to_result()
    assert result["tool_distribution"]["read_file"] == 3
    assert result["tool_distribution"]["edit_file"] == 1


def test_check_same_file_reads_blocks():
    """v2.99: Same file read limit triggers block."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._read_files["agent.py"] = 3
    msg = _check_same_file_reads(session, "agent.py")
    assert msg is not None
    assert "agent.py" in msg
    assert "3" in msg


def test_check_same_file_reads_allows():
    """v2.99: Under limit is fine."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._read_files["agent.py"] = 1
    msg = _check_same_file_reads(session, "agent.py")
    assert msg is None


def test_check_read_without_edit_warns():
    """v2.99: Consecutive reads without edit triggers warning."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._consecutive_reads_without_edit = 8
    session._has_any_edit = False
    msg = _check_read_without_edit(session)
    assert msg is not None
    assert "edit_file" in msg


def test_check_read_without_edit_ok_with_edit():
    """v2.99: No warning if has_any_edit is True."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._consecutive_reads_without_edit = 10
    session._has_any_edit = True
    msg = _check_read_without_edit(session)
    assert msg is None


def test_check_budget_milestone_50pct():
    """v2.99: Budget milestone warning at 50%."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 20
    session._has_any_edit = False
    msg = _check_budget_milestone(session, 40)
    assert msg is not None
    assert "50%" in msg


def test_check_budget_milestone_no_repeat():
    """v2.99: Same milestone not warned twice."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 20
    session._budget_warnings_sent.add(0.50)
    msg = _check_budget_milestone(session, 40)
    assert msg is None or "50%" not in (msg or "")


def test_check_final_budget_urgent():
    """v2.99: Urgent warning when ≤5 calls remain and no edit."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 36
    session._has_any_edit = False
    msg = _check_final_budget(session, 40)
    assert msg is not None
    assert "紧急" in msg


def test_check_final_budget_ok_with_edit():
    """v2.99: No urgent warning if has edit."""
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 36
    session._has_any_edit = True
    msg = _check_final_budget(session, 40)
    assert msg is None


def test_session_failure_reason():
    """v2.99: failure_reason is included in result."""
    session = Session(config={}, workspace="/tmp")
    session._failure_reason = "budget_exhausted_no_edit"
    result = session.to_result()
    assert result["failure_reason"] == "budget_exhausted_no_edit"
