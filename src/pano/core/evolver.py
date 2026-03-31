"""Evolver — the evolution loop engine.

Flow:
1. Read genome source + evolution log + work logs → build context
2. Git snapshot (for rollback)
3. Run agent with evolution prompt → agent modifies genome/
4. Constitution check (pytest + self-check + protected area)
5. Pass → git commit + log
6. Fail → git revert + log
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from pano.core.constitution import check_all
from pano.core.git_ops import (
    changed_files_from,
    commit,
    diff_summary,
    revert,
    snapshot,
)
from pano.genome.prompts import load_evolution_prompt

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
EVOLUTION_LOG = PROJECT_ROOT / "logs" / "evolution.jsonl"
GENOME_DIR = PROJECT_ROOT / "src" / "pano" / "genome"
WORK_LOGS_DIR = PROJECT_ROOT / "logs" / "runs"


async def evolve(
    *,
    config: dict[str, Any],
    hint: str = "",
    on_text: Any = None,
) -> dict[str, Any]:
    """Execute one round of evolution."""
    generation = _next_generation()

    genome_source = _read_genome_source()
    recent_evo_log = _read_recent_evolution_log(config)
    recent_work_log = _read_recent_work_log(config)

    snapshot_ref = snapshot(f"pre-evolve-gen{generation}")

    task = _build_evolve_prompt(
        genome_source=genome_source,
        recent_evo_log=recent_evo_log,
        recent_work_log=recent_work_log,
        hint=hint,
    )

    from pano.genome.agent import run

    evo_config = dict(config)
    evo_config["agent"] = dict(config.get("agent", {}))
    evo_config["agent"]["max_turns"] = config.get("agent", {}).get("max_turns", 30)

    result = await run(
        task,
        config=evo_config,
        workspace=str(GENOME_DIR),
        on_text=on_text,
    )

    passed, violations = await check_all(config, snapshot_ref)

    if passed:
        diff = diff_summary()
        commit_hash = commit(f"evolve: gen{generation}")
        files = changed_files_from(snapshot_ref)
        record = {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "generation": generation,
            "diff_summary": diff,
            "reasoning": result.get("output", "")[:2000],
            "files_changed": files,
            "test_passed": True,
            "human_verdict": None,
            "git_commit": commit_hash,
            "hint": hint,
            "tokens": {
                "input": result.get("input_tokens", 0),
                "output": result.get("output_tokens", 0),
            },
        }
        _append_log(record)
        return {"success": True, "generation": generation, **record}
    else:
        revert(snapshot_ref)
        record = {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "generation": generation,
            "violations": violations,
            "reasoning": result.get("output", "")[:2000],
            "test_passed": False,
            "reverted": True,
            "hint": hint,
        }
        _append_log(record)
        return {"success": False, "generation": generation, **record}


def _next_generation() -> int:
    """Determine next generation number from evolution log."""
    if not EVOLUTION_LOG.exists():
        return 1
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    if not lines:
        return 1
    try:
        last = json.loads(lines[-1])
        return last.get("generation", 0) + 1
    except (json.JSONDecodeError, KeyError):
        return len(lines) + 1


def _read_genome_source() -> str:
    """Read all Python source files in genome/ into a single string."""
    parts: list[str] = []
    for path in sorted(GENOME_DIR.rglob("*.py")):
        rel = path.relative_to(GENOME_DIR)
        content = path.read_text(encoding="utf-8")
        parts.append(f"### {rel}\n```python\n{content}```")

    toml_path = GENOME_DIR / "config.toml"
    if toml_path.exists():
        content = toml_path.read_text(encoding="utf-8")
        parts.append(f"### config.toml\n```toml\n{content}```")

    return "\n\n".join(parts)


def _read_recent_evolution_log(config: dict) -> str:
    """Read the last N entries from evolution.jsonl."""
    n = config.get("evolution", {}).get("recent_log_count", 5)
    if not EVOLUTION_LOG.exists():
        return "（尚无进化历史）"
    lines = EVOLUTION_LOG.read_text().strip().splitlines()
    recent = lines[-n:]
    if not recent:
        return "（尚无进化历史）"
    return "\n".join(recent)


def _read_recent_work_log(config: dict) -> str:
    """Read the last N work run log files."""
    n = config.get("evolution", {}).get("recent_work_log_count", 3)
    if not WORK_LOGS_DIR.exists():
        return "（尚无工作日志）"
    log_files = sorted(WORK_LOGS_DIR.glob("run_*.jsonl"))
    recent_files = log_files[-n:]
    if not recent_files:
        return "（尚无工作日志）"
    parts = []
    for f in recent_files:
        content = f.read_text().strip()
        parts.append(f"### {f.name}\n{content}")
    return "\n\n".join(parts)


def _build_evolve_prompt(
    *,
    genome_source: str,
    recent_evo_log: str,
    recent_work_log: str,
    hint: str,
) -> str:
    """Construct the evolution task prompt with full context."""
    evolution_system = load_evolution_prompt()

    sections = [evolution_system]

    sections.append("---\n\n## 当前 genome/ 源代码\n\n" + genome_source)

    sections.append("---\n\n## 近期进化日志\n\n" + recent_evo_log)

    sections.append("---\n\n## 近期工作日志\n\n" + recent_work_log)

    if hint:
        sections.append(f"---\n\n## 人类提示\n\n{hint}")
    else:
        sections.append(
            "---\n\n## 任务\n\n"
            "审阅上方源代码，找到一个可以改进的点，实现修改，并运行测试确保没有破坏。"
            "说明你的改进理由。"
        )

    return "\n\n".join(sections)


def _append_log(record: dict) -> None:
    """Append a record to evolution.jsonl."""
    EVOLUTION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(EVOLUTION_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
