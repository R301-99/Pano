"""Tests for configuration system."""

from __future__ import annotations

from pathlib import Path

from pano.config import PanoSettings, load_genome_config


def test_default_settings():
    settings = PanoSettings(api_key="test-key")
    assert settings.api_key == "test-key"
    assert "qwen" in settings.model
    assert "dashscope" in settings.api_base


def test_load_genome_config_defaults():
    config = load_genome_config(config_path=Path("/nonexistent/config.toml"))
    assert config["agent"]["max_turns"] == 30
    assert config["agent"]["context_window"] == 32000
    assert "python" in config["tools"]["allowed_commands"]
    assert config["evolution"]["recent_log_count"] == 5


def test_load_genome_config_from_file():
    config_path = Path(__file__).parent.parent.parent / "src" / "pano" / "genome" / "config.toml"
    config = load_genome_config(config_path=config_path)
    assert config["agent"]["max_turns"] == 30
    assert config["tools"]["command_timeout"] == 30
