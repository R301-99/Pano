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


def test_evolve_placeholder():
    result = runner.invoke(app, ["evolve"])
    assert result.exit_code == 0
    assert "M3" in result.output


def test_evolve_with_hint():
    result = runner.invoke(app, ["evolve", "--hint", "improve compression"])
    assert result.exit_code == 0
    assert "improve compression" in result.output


def test_log_no_file():
    result = runner.invoke(app, ["log"])
    assert result.exit_code == 0
