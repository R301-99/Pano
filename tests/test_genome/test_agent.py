"""Tests for agent — evolve trigger parsing, path rewriting, cognitive checks."""

from __future__ import annotations

from pano.genome.guardrails import (
    check_budget_milestone,
    check_final_budget,
    check_read_without_edit,
    check_same_file_reads,
)
from pano.genome.session import (
    Session,
    parse_evolve_trigger,
    rewrite_path_arg,
)


def test_exact_evolve():
    is_trigger, hint = parse_evolve_trigger("进化")
    assert is_trigger
    assert hint == ""


def test_evolve_with_hint():
    is_trigger, hint = parse_evolve_trigger("进化 优化压缩策略")
    assert is_trigger
    assert hint == "优化压缩策略"


def test_evolve_english():
    is_trigger, hint = parse_evolve_trigger("evolve improve tools")
    assert is_trigger
    assert hint == "improve tools"


def test_evolve_exact_english():
    is_trigger, hint = parse_evolve_trigger("evolve")
    assert is_trigger
    assert hint == ""


def test_not_evolve_substring():
    is_trigger, _ = parse_evolve_trigger("我的进化论")
    assert not is_trigger


def test_not_evolve_random():
    is_trigger, _ = parse_evolve_trigger("帮我写个游戏")
    assert not is_trigger


def test_self_evolve_with_hint():
    is_trigger, hint = parse_evolve_trigger("自我进化 提升匹配能力")
    assert is_trigger
    assert hint == "提升匹配能力"


def test_evolve_strips_whitespace():
    is_trigger, hint = parse_evolve_trigger("  进化 优化  ")
    assert is_trigger
    assert hint == "优化"


def test_rewrite_path_strips_src_pano():
    args = {"path": "src/pano/cli.py"}
    result = rewrite_path_arg(args, evolution_mode=True)
    assert result["path"] == "cli.py"


def test_rewrite_path_no_change_normal():
    args = {"path": "src/pano/cli.py"}
    result = rewrite_path_arg(args, evolution_mode=False)
    assert result["path"] == "src/pano/cli.py"


def test_rewrite_path_already_relative():
    args = {"path": "genome/agent.py"}
    result = rewrite_path_arg(args, evolution_mode=True)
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
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    assert session._read_files == {}
    session._read_files["cli.py"] = 2
    assert session._read_files["cli.py"] == 2


def test_session_tool_type_counts():
    session = Session(config={}, workspace="/tmp")
    session._tool_type_counts["read_file"] += 3
    session._tool_type_counts["edit_file"] += 1
    result = session.to_result()
    assert result["tool_distribution"]["read_file"] == 3
    assert result["tool_distribution"]["edit_file"] == 1


def test_check_same_file_reads_blocks():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._read_files["agent.py"] = 25
    msg = check_same_file_reads(session, "agent.py")
    assert msg is not None
    assert "agent.py" in msg
    assert "25" in msg


def test_check_same_file_reads_allows():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._read_files["agent.py"] = 1
    msg = check_same_file_reads(session, "agent.py")
    assert msg is None


def test_check_read_without_edit_warns():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._consecutive_reads_without_edit = 15
    session._has_any_edit = False
    msg = check_read_without_edit(session)
    assert msg is not None
    assert "edit_file" in msg


def test_check_read_without_edit_ok_with_edit():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session._consecutive_reads_without_edit = 10
    session._has_any_edit = True
    msg = check_read_without_edit(session)
    assert msg is None


def test_check_budget_milestone_50pct():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 20
    session._has_any_edit = False
    msg = check_budget_milestone(session, 40)
    assert msg is not None
    assert "50%" in msg


def test_check_budget_milestone_no_repeat():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 20
    session._budget_warnings_sent.add(0.50)
    msg = check_budget_milestone(session, 40)
    assert msg is None or "50%" not in (msg or "")


def test_check_final_budget_urgent():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 36
    session._has_any_edit = False
    msg = check_final_budget(session, 40)
    assert msg is not None
    assert "紧急" in msg


def test_check_final_budget_ok_with_edit():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    session.tool_calls_count = 36
    session._has_any_edit = True
    msg = check_final_budget(session, 40)
    assert msg is None


def test_session_failure_reason():
    session = Session(config={}, workspace="/tmp")
    session._failure_reason = "budget_exhausted_no_edit"
    result = session.to_result()
    assert result["failure_reason"] == "budget_exhausted_no_edit"
