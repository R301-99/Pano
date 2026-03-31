"""Tests for cross-dialogue memory."""

from __future__ import annotations

import json
from unittest.mock import patch


def test_load_empty(tmp_path):
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent

        assert load_recent() == []


def test_save_and_load(tmp_path):
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        save("test", "hello world")
        entries = load_recent()
        assert len(entries) == 1
        assert entries[0]["source"] == "test"
        assert entries[0]["content"] == "hello world"
        assert "timestamp" in entries[0]


def test_load_recent_limit(tmp_path):
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        for i in range(20):
            save("test", f"entry-{i}")

        entries = load_recent(n=5)
        assert len(entries) == 5
        assert entries[0]["content"] == "entry-15"
        assert entries[-1]["content"] == "entry-19"


def test_save_creates_parent_dir(tmp_path):
    log = tmp_path / "subdir" / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import save

        save("test", "data")
        assert log.exists()
        data = json.loads(log.read_text().strip())
        assert data["content"] == "data"


def test_load_tolerates_bad_lines(tmp_path):
    log = tmp_path / "memory.jsonl"
    log.write_text(
        json.dumps({"source": "a", "content": "good"})
        + "\n{bad json}\n"
        + json.dumps({"source": "b", "content": "also good"})
        + "\n"
    )
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent

        entries = load_recent()
        assert len(entries) == 2
        assert entries[0]["content"] == "good"
        assert entries[1]["content"] == "also good"
