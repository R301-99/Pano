"""Cross-dialogue memory — append-only JSONL persistence across sessions."""

from __future__ import annotations

import datetime
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent
MEMORY_LOG = PROJECT_ROOT / "logs" / "memory.jsonl"


def load_recent(n: int = 10) -> list[dict]:
    """Load the most recent N memory entries."""
    if not MEMORY_LOG.exists():
        return []
    lines = MEMORY_LOG.read_text(encoding="utf-8").strip().splitlines()
    entries: list[dict] = []
    for line in lines[-n:]:
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def save(source: str, content: str) -> None:
    """Append a memory entry."""
    MEMORY_LOG.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp": datetime.datetime.now(datetime.UTC).isoformat(),
        "source": source,
        "content": content,
    }
    with open(MEMORY_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
