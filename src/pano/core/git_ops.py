"""Git operations — snapshot, commit, revert, diff for the evolution loop."""

from __future__ import annotations

import subprocess
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent


def _run(cmd: str, *, check: bool = False) -> subprocess.CompletedProcess[str]:
    """Run a git command in the project root."""
    return subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=PROJECT_ROOT,
    )


def snapshot(tag: str) -> str:
    """Create a git snapshot before evolution. Returns the commit SHA."""
    _run("git add -A")
    _run(f'git -c commit.gpgsign=false commit --allow-empty -m "snapshot: {tag}"')
    return _run("git rev-parse HEAD").stdout.strip()


def commit(message: str) -> str:
    """Stage all changes and commit. Returns the new commit SHA."""
    _run("git add -A")
    r = _run(f'git -c commit.gpgsign=false commit -m "{message}"')
    if r.returncode != 0:
        _run('git -c commit.gpgsign=false commit --allow-empty -m "' + message + '"')
    return _run("git rev-parse HEAD").stdout.strip()


def revert(ref: str) -> None:
    """Hard reset to a previous commit ref."""
    _run(f"git reset --hard {ref}")
    _run("git clean -fd")


def diff_summary() -> str:
    """Return git diff --stat from the last commit."""
    r = _run("git diff --stat HEAD~1")
    return r.stdout.strip()


def changed_files() -> list[str]:
    """Return list of files changed since last commit (staged + unstaged)."""
    r = _run("git diff --name-only HEAD")
    staged = _run("git diff --cached --name-only")
    files = set(r.stdout.strip().splitlines() + staged.stdout.strip().splitlines())
    files.discard("")
    return sorted(files)


def changed_files_from(ref: str) -> list[str]:
    """Return list of files changed since a specific ref."""
    r = _run(f"git diff --name-only {ref}")
    files = set(r.stdout.strip().splitlines())
    files.discard("")
    return sorted(files)


def has_uncommitted_changes() -> bool:
    """Check if there are uncommitted changes."""
    r = _run("git status --porcelain")
    return bool(r.stdout.strip())


def diff_from(ref: str) -> str:
    """Return full diff text from a specific ref to current working tree."""
    r = _run(f"git diff {ref}")
    return r.stdout.strip()
