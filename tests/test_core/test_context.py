"""Tests for shared context builder."""

from __future__ import annotations

from pano.core.context import (
    build_evolution_history,
    build_full_context,
    build_genome_summary,
    build_memory_context,
    build_project_meta,
    build_system_health,
)


def test_project_meta_contains_key_concepts():
    meta = build_project_meta()
    assert "Pano" in meta
    assert "Chat Agent" in meta
    assert "Planner" in meta
    assert "Reviewer" in meta
    assert "Coder" in meta
    assert "src/pano/" in meta


def test_genome_summary_lists_files():
    summary = build_genome_summary()
    assert "agent.py" in summary
    assert "tools.py" in summary


def test_genome_summary_includes_core():
    """v2.99: Summary should include core/ directory files."""
    summary = build_genome_summary()
    assert "core/" in summary or "evolver" in summary


def test_evolution_history_empty():
    history = build_evolution_history()
    assert isinstance(history, str)


def test_memory_context_returns_string():
    mem = build_memory_context()
    assert isinstance(mem, str)


def test_full_context_has_sections():
    ctx = build_full_context()
    assert "项目元认知" in ctx
    assert "代码结构" in ctx
    assert "进化历史" in ctx
    assert "系统健康" in ctx


def test_project_meta_v299_features():
    """v2.99: Meta should mention cognitive guardrails."""
    meta = build_project_meta()
    assert "v2.99" in meta
    assert "认知护栏" in meta or "同文件读取" in meta


def test_system_health_returns_string():
    health = build_system_health()
    assert isinstance(health, str)
