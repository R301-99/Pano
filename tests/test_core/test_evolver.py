"""Tests for evolver — unit tests that don't require LLM calls."""

from __future__ import annotations

import json
from unittest.mock import patch

from pano.core.evolver import _build_repair_prompt, _next_generation, _read_genome_source


def test_next_generation_no_log(tmp_path):
    log = tmp_path / "evolution.jsonl"
    with patch("pano.core.evolver.EVOLUTION_LOG", log):
        assert _next_generation() == 1


def test_next_generation_with_entries(tmp_path):
    log = tmp_path / "evolution.jsonl"
    log.write_text(
        json.dumps({"generation": 1}) + "\n"
        + json.dumps({"generation": 2}) + "\n"
    )
    with patch("pano.core.evolver.EVOLUTION_LOG", log):
        assert _next_generation() == 3


def test_read_genome_source():
    source = _read_genome_source()
    assert "agent.py" in source
    assert "tools.py" in source
    assert "config.toml" in source


def test_build_repair_prompt():
    prompt = _build_repair_prompt(["铁律2: pytest 未全绿"], 2)
    assert "第 1 次修改" in prompt
    assert "pytest" in prompt
    assert "修复" in prompt
