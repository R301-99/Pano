"""Failure pattern memory — extract, persist, and retrieve failure diagnostics.

Turns failed evolutions into reusable knowledge for future attempts.
"""

from __future__ import annotations

import json
from typing import Any

from pano import PROJECT_ROOT

PATTERNS_FILE = PROJECT_ROOT / "logs" / "failure_patterns.jsonl"
MAX_PATTERNS = 50


def save_failure_pattern(
    generation: int,
    hint: str,
    *,
    outcome: str,
    failure_reason: str = "",
    changed_files: list[str] | None = None,
    tool_distribution: dict[str, int] | None = None,
    errors_count: int = 0,
    plan_snippet: str = "",
) -> None:
    """Persist a structured failure diagnostic."""
    PATTERNS_FILE.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "generation": generation,
        "hint": hint[:120],
        "outcome": outcome,
        "failure_reason": failure_reason[:200],
        "changed_files": changed_files or [],
        "tool_distribution": tool_distribution or {},
        "errors_count": errors_count,
        "plan_snippet": plan_snippet[:200],
    }
    with open(PATTERNS_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    _trim_patterns()


def load_recent_patterns(limit: int = 5) -> list[dict[str, Any]]:
    """Load the most recent failure patterns."""
    if not PATTERNS_FILE.exists():
        return []
    lines = PATTERNS_FILE.read_text(encoding="utf-8").strip().splitlines()
    patterns: list[dict[str, Any]] = []
    for line in lines[-limit:]:
        try:
            patterns.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return patterns


def build_failure_context() -> str:
    """Build a text summary of recent failures for Planner injection."""
    patterns = load_recent_patterns()
    if not patterns:
        return ""

    lines = ["## 近期进化失败模式\n"]
    for p in patterns:
        gen = p.get("generation", "?")
        hint = p.get("hint", "?")
        outcome = p.get("outcome", "?")
        reason = p.get("failure_reason", "")
        lines.append(f"- Gen{gen}: {hint} → {outcome}")
        if reason:
            lines.append(f"  原因: {reason}")
        dist = p.get("tool_distribution", {})
        if dist:
            errors = p.get("errors_count", 0)
            lines.append(f"  工具: {dist}, 错误: {errors}")
    lines.append("")
    return "\n".join(lines)


def _trim_patterns() -> None:
    """Keep only the most recent MAX_PATTERNS entries."""
    if not PATTERNS_FILE.exists():
        return
    lines = PATTERNS_FILE.read_text(encoding="utf-8").strip().splitlines()
    if len(lines) > MAX_PATTERNS:
        PATTERNS_FILE.write_text(
            "\n".join(lines[-MAX_PATTERNS:]) + "\n", encoding="utf-8"
        )
