"""Evolver — the evolution loop engine.

Flow:
1. Read genome source + evolution log + work logs → build context
2. Git snapshot (for rollback safety net)
3. Run agent with evolution prompt → agent modifies genome/
4. Quick check (pytest + protected area)
5. Pass → full constitution check (including self-check) → commit + log
6. Fail → feed error back to agent → retry (up to max_attempts)
7. All attempts exhausted → revert to snapshot + log
"""

from __future__ import annotations

import datetime
import json
from pathlib import Path
from typing import Any

from pano.core.constitution import check_quick, check_self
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
    """Execute one round of evolution with multi-attempt retry."""
    generation = _next_generation()
    max_attempts = config.get("evolution", {}).get("max_attempts", 3)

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
    evo_config["agent"]["max_turns"] = config.get("agent", {}).get(
        "max_turns", 30
    )

    all_violations: list[list[str]] = []

    for attempt in range(1, max_attempts + 1):
        if attempt > 1:
            repair_task = _build_repair_prompt(all_violations[-1], attempt)
            if on_text:
                on_text(f"\n[attempt {attempt}/{max_attempts}] 修复中...")

            await run(
                repair_task,
                config=evo_config,
                workspace=str(GENOME_DIR),
                on_text=on_text,
            )
        else:
            await run(
                task,
                config=evo_config,
                workspace=str(GENOME_DIR),
                on_text=on_text,
            )

        passed, violations = check_quick(snapshot_ref)
        if not passed:
            all_violations.append(violations)
            if on_text:
                for v in violations:
                    on_text(f"  [!] {v}")
            continue

        self_ok = await check_self(config)
        if not self_ok:
            all_violations.append(["铁律3: agent 无法启动或完成自检任务"])
            if on_text:
                on_text("  [!] 铁律3: agent 自检失败")
            continue

        diff = diff_summary()
        commit_hash = commit(f"evolve: gen{generation}")
        files = changed_files_from(snapshot_ref)
        record = {
            "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
            "generation": generation,
            "attempt": attempt,
            "diff_summary": diff,
            "files_changed": files,
            "test_passed": True,
            "human_verdict": None,
            "git_commit": commit_hash,
            "hint": hint,
        }
        _append_log(record)
        return {"success": True, "generation": generation, **record}

    revert(snapshot_ref)
    record = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "generation": generation,
        "attempts": max_attempts,
        "all_violations": all_violations,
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
            "审阅上方源代码，找到一个可以改进的点，实现修改。"
            "系统会自动验证你的修改。说明你的改进理由。"
        )

    return "\n\n".join(sections)


def _build_repair_prompt(violations: list[str], attempt: int) -> str:
    """Build a repair prompt from previous violations."""
    lines = [
        f"你的第 {attempt - 1} 次修改未通过验证。以下是失败原因：\n"
    ]
    for v in violations:
        lines.append(f"- {v}")
    lines.append(
        "\n请阅读当前代码状态（你之前的修改仍在），分析错误原因，修复它。"
        "注意：不要重新开始，基于当前状态继续修复。"
    )
    return "\n".join(lines)


def _append_log(record: dict) -> None:
    """Append a record to evolution.jsonl."""
    EVOLUTION_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(EVOLUTION_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
