"""Tests for reviewer — JSON parsing and review result handling."""

from __future__ import annotations

from pano.core.reviewer import _extract_json, _parse_review_response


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
    text = 'Here is my review:\n{"verdict": "rework", "reason": "needs work"}\nDone.'
    data = _extract_json(text)
    assert data is not None
    assert data["verdict"] == "rework"


def test_extract_json_unparseable():
    assert _extract_json("I cannot decide") is None


def test_extract_json_nested():
    text = '{"verdict": "pass", "tweaks": [{"file": "a.py", "search": "x", "replace": "y"}]}'
    data = _extract_json(text)
    assert data is not None
    assert len(data["tweaks"]) == 1


def test_parse_review_pass():
    content = '{"verdict": "pass", "reason": "Good", "tweaks": []}'
    result = _parse_review_response(content, 1)
    assert result.verdict == "pass"
    assert result.reason == "Good"
    assert result.tweaks == []
    assert result.round_num == 1


def test_parse_review_rework():
    content = '{"verdict": "rework", "reason": "needs improvement", "guidance": "fix naming"}'
    result = _parse_review_response(content, 1)
    assert result.verdict == "rework"
    assert result.guidance == "fix naming"


def test_parse_review_reject():
    content = '{"verdict": "reject", "reason": "harmful change"}'
    result = _parse_review_response(content, 1)
    assert result.verdict == "reject"


def test_parse_review_rework_round2_becomes_reject():
    content = '{"verdict": "rework", "reason": "still needs work"}'
    result = _parse_review_response(content, 2)
    assert result.verdict == "reject"


def test_parse_review_unknown_verdict_defaults_pass():
    content = '{"verdict": "maybe", "reason": "unsure"}'
    result = _parse_review_response(content, 1)
    assert result.verdict == "pass"


def test_parse_review_unparseable_defaults_pass():
    result = _parse_review_response("I can't decide", 1)
    assert result.verdict == "pass"
    assert "解析失败" in result.reason


def test_parse_review_with_tweaks():
    content = (
        '{"verdict": "pass", "reason": "minor fix", '
        '"tweaks": [{"file": "a.py", "search": "old", "replace": "new"}]}'
    )
    result = _parse_review_response(content, 1)
    assert result.verdict == "pass"
    assert len(result.tweaks) == 1
    assert result.tweaks[0]["file"] == "a.py"


def test_parse_review_tweaks_as_string_ignored():
    content = '{"verdict": "pass", "reason": "ok", "tweaks": "fix the naming"}'
    result = _parse_review_response(content, 1)
    assert result.verdict == "pass"
    assert result.tweaks == []
