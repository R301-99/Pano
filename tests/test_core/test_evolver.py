"""Tests for evolver — unit tests that don't require LLM calls."""

from __future__ import annotations

import json
from unittest.mock import patch

from pano.core.evo_utils import (
    build_evolution_messages,
    build_repair_prompt,
    format_failure_patterns,
    load_failure_patterns,
    load_recent_traces,
    next_generation,
    read_genome_source,
    save_evolution_trace,
)


def test_next_generation_no_log(tmp_path):
    log = tmp_path / "evolution.jsonl"
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        assert next_generation() == 1


def test_next_generation_with_entries(tmp_path):
    log = tmp_path / "evolution.jsonl"
    log.write_text(
        json.dumps({"generation": 1})
        + "\n"
        + json.dumps({"generation": 2})
        + "\n"
    )
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        assert next_generation() == 3


def test_read_genome_source():
    """v2.97: returns project map, not full source."""
    source = read_genome_source()
    assert "agent.py" in source
    assert "cli.py" in source
    assert "config.toml" in source
    assert "lines" in source


def test_build_repair_prompt():
    prompt = build_repair_prompt(["铁律2: pytest 未全绿"], 2)
    assert "第 1 次修改" in prompt
    assert "pytest" in prompt
    assert "修复" in prompt


def test_build_evolution_messages_with_hint():
    system, task = build_evolution_messages(
        genome_source="source code",
        recent_evo_log="log",
        recent_work_log="work log",
        hint="improve compression",
    )
    assert "Pano" in system
    assert "improve compression" in task
    assert "source code" in task


def test_build_evolution_messages_no_hint():
    system, task = build_evolution_messages(
        genome_source="src",
        recent_evo_log="log",
        recent_work_log="wlog",
        hint="",
    )
    assert "审阅上方源代码" in task


def test_build_evolution_messages_with_plan():
    system, task = build_evolution_messages(
        genome_source="src",
        recent_evo_log="log",
        recent_work_log="wlog",
        hint="improve X",
        task_plan="### 改进目标\n优化 X\n### 修改方案\n...",
    )
    assert "Planner 制定的任务计划" in task
    assert "严格按照" in task
    assert "改进目标" in task


# ---- B1: failure pattern loading ----


def test_load_failure_patterns_empty(tmp_path):
    log = tmp_path / "evolution.jsonl"
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        assert load_failure_patterns() == []


def test_load_failure_patterns_filters_failures(tmp_path):
    log = tmp_path / "evolution.jsonl"
    entries = [
        json.dumps({"generation": 1, "test_passed": True, "hint": "ok"}),
        json.dumps({
            "generation": 2, "test_passed": False, "reverted": True,
            "hint": "bad", "all_violations": [["pytest error"]],
            "coder_diagnostics": {"has_edit": False, "failure_reason": "no edit"},
        }),
        json.dumps({
            "generation": 3, "reverted": True, "hint": "also bad",
            "reviewer_verdict": "reject", "reviewer_reason": "低质量",
        }),
    ]
    log.write_text("\n".join(entries) + "\n")
    with patch("pano.core.evo_utils.EVOLUTION_LOG", log):
        patterns = load_failure_patterns(n=10)
    assert len(patterns) == 2
    assert patterns[0]["generation"] == 2
    assert patterns[0]["had_edit"] is False
    assert patterns[1]["reviewer_verdict"] == "reject"


def test_format_failure_patterns_empty():
    assert format_failure_patterns([]) == ""


def test_format_failure_patterns_content():
    patterns = [
        {"generation": 5, "hint": "improve X", "had_edit": False, "failure_reason": ""},
        {"generation": 6, "hint": "fix Y", "had_edit": True, "failure_reason": "timeout",
         "violations": ["pytest failed"]},
    ]
    text = format_failure_patterns(patterns)
    assert "历史进化失败模式" in text
    assert "Gen5" in text
    assert "未执行 edit_file" in text
    assert "Gen6" in text
    assert "timeout" in text
    assert "避免上述失败模式" in text


# ---- B4: evolution trace ----


def test_save_and_load_trace(tmp_path):
    trace_dir = tmp_path / "traces"
    with patch("pano.core.evo_utils.TRACE_DIR", trace_dir):
        save_evolution_trace(
            42, hint="test hint", plan="test plan",
            coder_result={
                "tool_calls_count": 15, "errors_count": 1,
                "has_edit": True, "elapsed_seconds": 30,
                "tool_distribution": {"edit_file": 8, "read_file": 7},
                "output": "done",
            },
            pytest_passed=True,
            reviewer_info={"verdict": "pass", "reason": "good", "accepted": True},
            final_outcome="success", commit_hash="abc123",
        )
        traces = load_recent_traces(n=5)
    assert len(traces) == 1
    t = traces[0]
    assert t["generation"] == 42
    assert t["outcome"] == "success"
    assert t["planner"]["plan"] == "test plan"
    assert t["coder"]["tool_calls_count"] == 15
    assert t["coder"]["has_edit"] is True
    assert t["pytest"]["passed"] is True
    assert t["reviewer"]["verdict"] == "pass"
    assert t["commit"] == "abc123"


def test_load_traces_empty(tmp_path):
    trace_dir = tmp_path / "traces"
    with patch("pano.core.evo_utils.TRACE_DIR", trace_dir):
        assert load_recent_traces() == []


def test_save_trace_plan_rejected(tmp_path):
    trace_dir = tmp_path / "traces"
    with patch("pano.core.evo_utils.TRACE_DIR", trace_dir):
        save_evolution_trace(
            10, hint="bad plan", plan="do something wrong",
            plan_review={"feasible": False, "concerns": "risky"},
            final_outcome="plan_rejected",
        )
        traces = load_recent_traces()
    assert len(traces) == 1
    assert traces[0]["outcome"] == "plan_rejected"
    assert traces[0]["plan_review"]["feasible"] is False
