"""Tests for agent — evolve trigger parsing and helpers."""

from __future__ import annotations

from pano.genome.agent import _parse_evolve_trigger


def test_exact_evolve():
    is_trigger, hint = _parse_evolve_trigger("进化")
    assert is_trigger
    assert hint == ""


def test_evolve_with_hint():
    is_trigger, hint = _parse_evolve_trigger("进化 优化压缩策略")
    assert is_trigger
    assert hint == "优化压缩策略"


def test_evolve_english():
    is_trigger, hint = _parse_evolve_trigger("evolve improve tools")
    assert is_trigger
    assert hint == "improve tools"


def test_evolve_exact_english():
    is_trigger, hint = _parse_evolve_trigger("evolve")
    assert is_trigger
    assert hint == ""


def test_not_evolve_substring():
    is_trigger, _ = _parse_evolve_trigger("我的进化论")
    assert not is_trigger


def test_not_evolve_random():
    is_trigger, _ = _parse_evolve_trigger("帮我写个游戏")
    assert not is_trigger


def test_self_evolve_with_hint():
    is_trigger, hint = _parse_evolve_trigger("自我进化 提升匹配能力")
    assert is_trigger
    assert hint == "提升匹配能力"


def test_evolve_strips_whitespace():
    is_trigger, hint = _parse_evolve_trigger("  进化 优化  ")
    assert is_trigger
    assert hint == "优化"
