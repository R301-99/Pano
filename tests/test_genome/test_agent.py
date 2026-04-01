"""Tests for agent — evolve trigger parsing, path rewriting, and helpers."""

from __future__ import annotations

from pano.genome.agent import Session, _parse_evolve_trigger, _rewrite_path_arg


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


def test_session_evolution_mode():
    session = Session(config={}, workspace="/tmp", evolution_mode=True)
    assert session.evolution_mode is True
