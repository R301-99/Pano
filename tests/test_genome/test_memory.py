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

        topics = [
            "优化压缩算法", "修复CLI换行", "重构agent循环",
            "升级Reviewer逻辑", "添加web搜索", "改进记忆系统",
            "实现流式输出", "修复路径问题", "增强错误处理",
            "优化token估算", "重写进化引擎", "添加dry-run",
            "修复死循环", "改进Planner", "升级工具集",
            "添加熔断机制", "优化上下文", "修复编码问题",
            "重构配置管理", "添加进度回调",
        ]
        for topic in topics:
            save("test", topic)

        entries = load_recent(n=5)
        assert len(entries) == 5
        assert entries[-1]["content"] == topics[-1]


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


def test_save_dedup_skips_similar(tmp_path):
    """v2.98: Near-duplicate entries should be skipped."""
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        save("test", "优化压缩算法的性能")
        save("test", "优化压缩算法的性能")
        entries = load_recent()
        assert len(entries) == 1


def test_save_dedup_allows_different(tmp_path):
    """v2.98: Distinct entries should both be saved."""
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        save("test", "修复CLI换行问题")
        save("test", "重构进化引擎架构")
        entries = load_recent()
        assert len(entries) == 2


def test_load_recent_source_filter(tmp_path):
    """v2.99: load_recent supports source tag filtering."""
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        save("evolve", "Gen1 进化成功")
        save("chat", "用户问了个问题")
        save("evolve", "Gen2 进化失败")
        save("planner-plan", "规划方案A")

        all_entries = load_recent(n=10)
        assert len(all_entries) == 4

        evolve_only = load_recent(n=10, source="evolve")
        assert len(evolve_only) == 2
        assert all(e["source"] == "evolve" for e in evolve_only)

        chat_only = load_recent(n=10, source="chat")
        assert len(chat_only) == 1


def test_save_truncates_long_content(tmp_path):
    """v2.99: Content is truncated to MAX_CONTENT_LENGTH."""
    log = tmp_path / "memory.jsonl"
    with patch("pano.genome.memory.MEMORY_LOG", log):
        from pano.genome.memory import load_recent, save

        long_content = "x" * 1000
        save("test", long_content)
        entries = load_recent()
        assert len(entries) == 1
        assert len(entries[0]["content"]) <= 500
