"""Cross-dialogue memory — append-only JSONL persistence across sessions."""

from __future__ import annotations

import datetime
import json

from pano import PROJECT_ROOT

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


def search(keyword: str, n: int = 10) -> list[dict]:
    """Search recent memory entries by substring match in content (case-insensitive).
    
    Args:
        keyword: substring to search for in entry["content"]
        n: maximum number of matching entries to return
    
    Returns:
        list[dict]: List of matching memory entries.
    
    Examples:
        >>> # Search for specific keywords in memory content
        >>> search("error")
        [{"timestamp": "2026-03-31T09:07:54", "source": "cli", "content": "error occurred during test"}]
        
        >>> # Limit results with n parameter
        >>> search("config", n=1)
        [{"timestamp": "2026-03-31T09:00:00", "source": "core", "content": "loaded configuration from genome/config.toml"}]
    """
    entries = load_recent(n * 5)  # Over-fetch to ensure enough candidates
    results = []
    keyword_lower = keyword.lower()
    for entry in entries:
        if "content" in entry and isinstance(entry["content"], str):
            if keyword_lower in entry["content"].lower():
                results.append(entry)
                if len(results) >= n:
                    break
    return results
