"""Tests for evolver — unit tests that don't require LLM calls."""

from __future__ import annotations

import json
from unittest.mock import patch

from pano.core.evolver import (
    _build_evolution_messages,
    _build_repair_prompt,
    _next_generation,
    _read_genome_source,
)


def test_next_generation_no_log(tmp_path):
    log = tmp_path / "evolution.jsonl"
    with patch("pano.core.evolver.EVOLUTION_LOG", log):
        assert _next_generation() == 1


def test_next_generation_with_entries(tmp_path):
    log = tmp_path / "evolution.jsonl"
    log.write_text(
        json.dumps({"generation": 1})
        + "\n"
        + json.dumps({"generation": 2})
        + "\n"
    )
    with patch("pano.core.evolver.EVOLUTION_LOG", log):
        assert _next_generation() == 3


def test_read_genome_source():
    """v2.96: reads full src/pano/ not just genome/."""
    source = _read_genome_source()
    assert "agent.py" in source
    assert "tools.py" in source
    assert "memory.py" in source
    assert "config.toml" in source
    assert "cli.py" in source


def test_build_repair_prompt():
    prompt = _build_repair_prompt(["铁律2: pytest 未全绿"], 2)
    assert "第 1 次修改" in prompt
    assert "pytest" in prompt
    assert "修复" in prompt


def test_build_evolution_messages_with_hint():
    system, task = _build_evolution_messages(
        genome_source="source code",
        recent_evo_log="log",
        recent_work_log="work log",
        hint="improve compression",
    )
    assert "Pano" in system
    assert "improve compression" in task
    assert "source code" in task


def test_build_evolution_messages_no_hint():
    system, task = _build_evolution_messages(
        genome_source="src",
        recent_evo_log="log",
        recent_work_log="wlog",
        hint="",
    )
    assert "审阅上方源代码" in task


def test_build_evolution_messages_with_plan():
    system, task = _build_evolution_messages(
        genome_source="src",
        recent_evo_log="log",
        recent_work_log="wlog",
        hint="improve X",
        task_plan="### 改进目标\n优化 X\n### 修改方案\n...",
    )
    assert "Planner 制定的任务计划" in task
    assert "严格按照" in task
    assert "改进目标" in task
