"""Tests for reviewer — JSON parsing, review result handling, path normalization."""

from __future__ import annotations

import pytest

from pano.core.reviewer import (
    PlanReviewResult,
    _extract_json,
    _normalize_genome_path,
    _parse_review_response,
)


def test_extract_json_plain():
    data = _extract_json('{"verdict": "pass", "reason": "ok"}')
    assert data is not None
    assert data["verdict"] == "pass"


def test_extract_json_markdown():
    text = '```json\n{"verdict": "reject", "reason": "bad"}\n```'
    data = _extract_json(text)
    assert data is not None
    assert data["verdict"] == "reject"


def test_extract_json_with_surrounding_text():
    text = 'Here is my review:\n{"verdict": "tweak", "reason": "needs work"}\nDone.'
    data = _extract_json(text)
    assert data is not None
    assert data["verdict"] == "tweak"


def test_extract_json_unparseable():
    assert _extract_json("I cannot decide") is None


def test_extract_json_nested():
    text = '{"verdict": "pass", "tweaks": [{"file": "a.py", "search": "x", "replace": "y"}]}'
    data = _extract_json(text)
    assert data is not None
    assert len(data["tweaks"]) == 1


def test_parse_review_pass():
    content = '{"verdict": "pass", "reason": "Good", "tweaks": []}'
    result = _parse_review_response(content)
    assert result.verdict == "pass"
    assert result.reason == "Good"
    assert result.tweaks == []


def test_parse_review_tweak():
    content = (
        '{"verdict": "tweak", "reason": "minor fix", '
        '"tweaks": [{"file": "a.py", "search": "old", "replace": "new"}]}'
    )
    result = _parse_review_response(content)
    assert result.verdict == "tweak"
    assert len(result.tweaks) == 1


def test_parse_review_reject():
    content = '{"verdict": "reject", "reason": "harmful change"}'
    result = _parse_review_response(content)
    assert result.verdict == "reject"


def test_parse_review_rework_becomes_reject():
    content = '{"verdict": "rework", "reason": "needs work"}'
    result = _parse_review_response(content)
    assert result.verdict == "reject"


def test_parse_review_unknown_verdict_defaults_pass():
    content = '{"verdict": "maybe", "reason": "unsure"}'
    result = _parse_review_response(content)
    assert result.verdict == "pass"


def test_parse_review_unparseable_defaults_pass():
    result = _parse_review_response("I can't decide")
    assert result.verdict == "pass"
    assert "解析失败" in result.reason


def test_parse_review_pass_with_tweaks_becomes_tweak():
    content = (
        '{"verdict": "pass", "reason": "small fix needed", '
        '"tweaks": [{"file": "a.py", "search": "old", "replace": "new"}]}'
    )
    result = _parse_review_response(content)
    assert result.verdict == "tweak"


def test_parse_review_tweaks_as_string_ignored():
    content = '{"verdict": "pass", "reason": "ok", "tweaks": "fix the naming"}'
    result = _parse_review_response(content)
    assert result.verdict == "pass"
    assert result.tweaks == []


# ---- Path normalization ----


def test_normalize_genome_path_already_relative():
    assert _normalize_genome_path("genome/compress.py") == "genome/compress.py"


def test_normalize_genome_path_strip_src_prefix():
    """v2.96: normalize to relative to src/pano/."""
    assert _normalize_genome_path("src/pano/genome/compress.py") == "genome/compress.py"


def test_normalize_genome_path_cli():
    assert _normalize_genome_path("src/pano/cli.py") == "cli.py"


def test_normalize_genome_path_absolute():
    p = "/Users/dev/Workspace/Pano/src/pano/genome/compress.py"
    assert _normalize_genome_path(p) == "genome/compress.py"


def test_normalize_genome_path_core():
    assert _normalize_genome_path("src/pano/core/context.py") == "core/context.py"


# ---- Plan review result ----


def test_plan_review_result_default():
    r = PlanReviewResult(feasible=True)
    assert r.feasible is True
    assert r.concerns == ""
    assert r.suggestion == ""


def test_plan_review_result_infeasible():
    r = PlanReviewResult(feasible=False, concerns="too risky", suggestion="try another way")
    assert r.feasible is False
    assert "risky" in r.concerns


@pytest.mark.asyncio
async def test_review_plan_disabled():
    from pano.core.reviewer import review_plan

    config = {"reviewer": {"plan_review_enabled": False}}
    result = await review_plan(plan="anything", hint="x", config=config)
    assert result.feasible is True
