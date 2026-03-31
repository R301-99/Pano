"""Pano configuration — pydantic-settings for .env, tomllib for config.toml."""

from __future__ import annotations

import tomllib
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings


class PanoSettings(BaseSettings):
    """Environment-level settings (secrets, model selection). Loaded from .env."""

    model_config = {"env_prefix": "PANO_", "env_file": ".env", "env_file_encoding": "utf-8"}

    api_key: str = ""
    model: str = "openai/qwen-plus"
    api_base: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"


def load_genome_config(config_path: Path | None = None) -> dict[str, Any]:
    """Load genome runtime config from TOML. Returns merged dict."""
    defaults: dict[str, Any] = {
        "agent": {
            "max_turns": 30,
            "context_window": 32000,
            "keep_last_messages": 10,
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
            "recent_log_count": 5,
            "recent_work_log_count": 3,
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
