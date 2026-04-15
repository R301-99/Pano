"""Tests for configuration loading."""

from __future__ import annotations

from pano.config import MODEL_PRESETS, PanoSettings, load_genome_config


def test_default_settings():
    settings = PanoSettings()
    assert "qwen" in settings.model


def test_load_genome_config_defaults():
    config = load_genome_config()
    assert "agent" in config
    assert config["agent"]["max_turns"] == 80


def test_load_genome_config_from_file():
    from pathlib import Path

    config_path = (
        Path(__file__).parent.parent.parent
        / "src"
        / "pano"
        / "genome"
        / "config.toml"
    )
    config = load_genome_config(config_path)
    assert config["tools"]["command_timeout"] == 30


def test_model_presets_exist():
    assert "qwen-flash" in MODEL_PRESETS
    assert "deepseek" in MODEL_PRESETS
    assert "kimi" in MODEL_PRESETS


def test_resolve_model_preset():
    settings = PanoSettings()
    resolved = settings.resolve_model("qwen-flash")
    assert "qwen3.5-flash" in resolved["model"]


def test_evolution_max_attempts():
    config = load_genome_config()
    assert config["evolution"]["max_attempts"] == 3


def test_reviewer_config_defaults():
    config = load_genome_config()
    assert "reviewer" in config
    assert config["reviewer"]["enabled"] is True
    assert config["reviewer"]["model_preset"] == "qwen-plus"
    assert config["reviewer"]["max_rounds"] == 2


def test_tool_budget_config():
    """v2.98: tool_budget and error_threshold in config."""
    config = load_genome_config()
    assert config["agent"]["tool_budget"] == 60
    assert config["agent"]["error_threshold"] == 8


def test_cognitive_guardrail_config():
    """v2.99: Cognitive guardrail thresholds in config."""
    config = load_genome_config()
    assert config["agent"]["read_without_edit_threshold"] == 15
    assert config["agent"]["same_file_read_limit"] == 25
    assert config["agent"]["read_ratio_warn"] == 0.70
