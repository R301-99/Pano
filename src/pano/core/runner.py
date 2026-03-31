"""Runner — loads config, prepares workspace, and executes the agent loop."""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from pano.config import PanoSettings, load_genome_config


def _build_config(
    settings: PanoSettings,
    genome_config: dict[str, Any],
    model_preset: str = "",
) -> dict[str, Any]:
    """Merge env settings into genome config for the agent."""
    config = dict(genome_config)
    resolved = settings.resolve_model(model_preset)
    config["model"] = resolved["model"]
    config["api_key"] = resolved["api_key"]
    config["api_base"] = resolved["api_base"]
    return config


def _ensure_workspace(workspace: str) -> str:
    """Create workspace directory if it doesn't exist. Return absolute path."""
    ws = Path(workspace).resolve()
    ws.mkdir(parents=True, exist_ok=True)
    return str(ws)


def _save_run_log(result: dict[str, Any], task: str) -> Path:
    """Save run result to logs/runs/ as JSONL."""
    logs_dir = Path("logs/runs")
    logs_dir.mkdir(parents=True, exist_ok=True)

    ts = datetime.datetime.now(datetime.UTC).strftime("%Y%m%d_%H%M%S")
    log_path = logs_dir / f"run_{ts}.jsonl"

    record = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "task": task[:500],
        **result,
    }
    with open(log_path, "a") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return log_path


async def run_agent(
    task: str,
    *,
    workspace: str = "workspace",
    on_text: Any = None,
    model_preset: str = "",
) -> dict[str, Any]:
    """Full pipeline: load config -> prepare workspace -> run agent -> save log."""
    settings = PanoSettings()
    genome_config = load_genome_config()
    config = _build_config(settings, genome_config, model_preset)

    ws = _ensure_workspace(workspace)

    from pano.genome.agent import run

    result = await run(task, config=config, workspace=ws, on_text=on_text)

    log_path = _save_run_log(result, task)
    result["log_path"] = str(log_path)

    return result
