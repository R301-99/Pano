"""Pano configuration — pydantic-settings for .env, tomllib for config.toml.

Supports multiple LLM providers:
  - dashscope/qwen3.5-flash (default, cheapest with existing key)
  - deepseek/deepseek-chat  (needs PANO_DEEPSEEK_KEY)
  - moonshot/kimi-k2.5      (needs PANO_MOONSHOT_KEY)
"""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings

try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

MODEL_PRESETS: dict[str, dict[str, str]] = {
    "qwen-flash": {
        "model": "dashscope/qwen3.5-flash",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_field": "api_key",
    },
    "qwen-plus": {
        "model": "dashscope/qwen-plus",
        "api_base": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_field": "api_key",
    },
    "deepseek": {
        "model": "deepseek/deepseek-chat",
        "api_base": "https://api.deepseek.com",
        "key_field": "deepseek_key",
    },
    "kimi": {
        "model": "moonshot/kimi-k2.5",
        "api_base": "https://api.moonshot.cn/v1",
        "key_field": "moonshot_key",
    },
}


class PanoSettings(BaseSettings):
    """Environment-level settings (secrets, model selection). Loaded from .env."""

    model_config = {
        "env_prefix": "PANO_",
        "env_file": ".env",
        "env_file_encoding": "utf-8",
    }

    api_key: str = ""
    model: str = "dashscope/qwen3.5-flash"
    api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"

    deepseek_key: str = ""
    moonshot_key: str = ""

    def resolve_model(self, preset_name: str = "") -> dict[str, str]:
        """Resolve a model preset or raw model string to {model, api_base, api_key}."""
        if preset_name and preset_name in MODEL_PRESETS:
            p = MODEL_PRESETS[preset_name]
            return {
                "model": p["model"],
                "api_base": p["api_base"],
                "api_key": getattr(self, p["key_field"]),
            }
        return {
            "model": self.model,
            "api_base": self.api_base,
            "api_key": self.api_key,
        }


def load_genome_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load genome runtime config from TOML. Returns merged dict."""
    defaults: dict[str, Any] = {
        "agent": {
            "max_turns": 30,
            "context_window": 32000,
            "keep_last_messages": 10,
            "tool_budget": 40,
        },
        "tools": {
            "allowed_commands": [
                "python", "cat", "ls", "echo", "pip", "pytest", "git",
                "grep", "head", "tail", "wc", "find", "sort", "diff",
                "rm", "mkdir", "cp", "mv", "touch", "chmod",
            ],
            "command_timeout": 30,
        },
        "evolution": {
            "max_attempts": 3,
            "recent_log_count": 5,
            "recent_work_log_count": 3,
        },
        "reviewer": {
            "enabled": True,
            "model_preset": "qwen-plus",
            "max_rounds": 2,
        },
    }

    if config_path is None:
        config_path = Path(__file__).parent / "genome" / "config.toml"

    if config_path.exists():
        with open(config_path, "rb") as f:
            file_config = tomllib.load(f)
        _deep_merge(defaults, file_config)

    return defaults


def _deep_merge(base: dict, override: dict) -> None:
    """Merge override into base in-place (recursive)."""
    for key, val in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(val, dict):
            _deep_merge(base[key], val)
        else:
            base[key] = val
