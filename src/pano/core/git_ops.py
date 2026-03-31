"""Git operations — snapshot, commit, revert, diff (M3)."""

from __future__ import annotations


def snapshot(tag: str) -> str:
    """Create a git snapshot. Placeholder for M3."""
    raise NotImplementedError("Git ops will be implemented in M3.")


def commit(message: str) -> str:
    """Commit staged changes. Placeholder for M3."""
    raise NotImplementedError


def revert(ref: str) -> None:
    """Hard reset to a ref. Placeholder for M3."""
    raise NotImplementedError


def diff_summary() -> str:
    """Return git diff --stat from last commit. Placeholder for M3."""
    raise NotImplementedError
