"""Tests for CLI commands."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from typer.testing import CliRunner

from pano import __version__
from pano.cli import app

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.output


def test_no_args_shows_help():
    result = runner.invoke(app, [])
    assert "Usage" in result.output


def test_work_no_task():
    result = runner.invoke(app, ["work"])
    assert result.exit_code == 1


def test_work_runs_agent():
    mock_result = {
        "output": "Done.",
        "turns": 1,
        "input_tokens": 10,
        "output_tokens": 20,
        "abandoned": False,
        "log_path": "/tmp/test.jsonl",
    }
    with patch("pano.core.runner.run_agent", new_callable=AsyncMock) as m:
        m.return_value = mock_result
        result = runner.invoke(app, ["work", "hello world"])
    assert result.exit_code == 0
    assert "Turns: 1" in result.output


def test_evolve_runs():
    mock_result = {
        "success": True,
        "generation": 1,
        "diff_summary": "1 file changed",
        "git_commit": "abc123",
    }
    with patch("pano.core.evolver.evolve", new_callable=AsyncMock) as m:
        m.return_value = mock_result
        result = runner.invoke(app, ["evolve"])
    assert result.exit_code == 0
    assert "Gen1" in result.output


def test_evolve_with_hint():
    mock_result = {
        "success": True,
        "generation": 1,
        "diff_summary": "",
        "git_commit": "abc123",
    }
    with patch("pano.core.evolver.evolve", new_callable=AsyncMock) as m:
        m.return_value = mock_result
        result = runner.invoke(app, ["evolve", "--hint", "improve compression"])
    assert result.exit_code == 0
    assert "improve compression" in result.output


def test_evolve_with_reviewer_info():
    mock_result = {
        "success": True,
        "generation": 2,
        "diff_summary": "1 file changed",
        "git_commit": "def456",
        "reviewer": {
            "verdict": "pass",
            "reason": "Good improvement",
            "rounds": 1,
        },
    }
    with patch("pano.core.evolver.evolve", new_callable=AsyncMock) as m:
        m.return_value = mock_result
        result = runner.invoke(app, ["evolve"])
    assert result.exit_code == 0
    assert "Reviewer" in result.output
    assert "pass" in result.output


def test_log_no_file():
    result = runner.invoke(app, ["log"])
    assert result.exit_code == 0


def test_chat_help():
    result = runner.invoke(app, ["chat", "--help"])
    assert result.exit_code == 0
    assert "dialogue" in result.output.lower() or "chat" in result.output.lower()
