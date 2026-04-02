"""Cross-dialogue memory — append-only JSONL persistence across sessions."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
MEMORY_LOG = PROJECT_ROOT / "logs" / "memory.jsonl"


def load_recent(n: int = 10, *, source: str | None = None) -> list[dict]:
    """Load the most recent N memory entries, optionally filtered by source tag."""
    if not MEMORY_LOG.exists():
        return []
    lines = MEMORY_LOG.read_text(encoding="utf-8").strip().splitlines()
    entries: list[dict] = []
    for line in reversed(lines):
        if len(entries) >= n:
            break
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if source is None or entry.get("source") == source:
            entries.append(entry)
    entries.reverse()
    return entries


MAX_CONTENT_LENGTH = 500


def save(source: str, content: str) -> None:
    """Append a memory entry, skipping near-duplicates of recent entries."""
    MEMORY_LOG.parent.mkdir(parents=True, exist_ok=True)

    content = content[:MAX_CONTENT_LENGTH]

    if _is_duplicate(content):
        return

    entry = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "source": source,
        "content": content,
    }
    with open(MEMORY_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def _is_duplicate(content: str, threshold: float = 0.85) -> bool:
    """Check if content is too similar to any of the last 5 entries."""
    recent = load_recent(5)
    if not recent:
        return False
    content_lower = content.lower().strip()
    for entry in recent:
        existing = entry.get("content", "").lower().strip()
        if not existing:
            continue
        shorter = min(len(content_lower), len(existing))
        if shorter == 0:
            continue
        common = sum(
            1 for a, b in zip(content_lower, existing) if a == b
        )
        similarity = common / max(len(content_lower), len(existing))
        if similarity >= threshold:
            return True
    return False
