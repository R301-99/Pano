"""Git operations — snapshot, commit, revert, diff for the evolution loop.

v2.98: Added return code checking and error logging for robustness.
"""

from __future__ import annotations

import logging
import subprocess

from pano import PROJECT_ROOT

_log = logging.getLogger(__name__)


def _run(
    cmd: str, *, check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run a git command string in the project root (shell mode)."""
    result = subprocess.run(
        cmd,
        shell=True,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=PROJECT_ROOT,
    )
    if result.returncode != 0 and check:
        _log.warning("git command failed: %s\nstderr: %s", cmd, result.stderr)
    return result


def _run_list(
    cmd: list[str], *, check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run a git command as list (no shell injection risk)."""
    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=30,
        cwd=PROJECT_ROOT,
    )
    if result.returncode != 0 and check:
        _log.warning("git command failed: %s\nstderr: %s", cmd, result.stderr)
    return result


def snapshot(tag: str) -> str:
    """Create a git snapshot before evolution. Returns the commit SHA."""
    _run("git add -A")
    r = _run(
        f'git -c commit.gpgsign=false commit --allow-empty -m "snapshot: {tag}"'
    )
    if r.returncode != 0:
        _log.warning("snapshot commit failed: %s", r.stderr.strip())
    sha = _run("git rev-parse HEAD").stdout.strip()
    if not sha:
        raise RuntimeError("Failed to get HEAD SHA after snapshot")
    return sha


def commit(message: str) -> str:
    """Stage all changes and commit. Returns the new commit SHA."""
    _run("git add -A")
    r = _run_list(
        ["git", "-c", "commit.gpgsign=false", "commit", "-m", message]
    )
    if r.returncode != 0:
        _run_list(
            ["git", "-c", "commit.gpgsign=false", "commit",
             "--allow-empty", "-m", message]
        )
    sha = _run("git rev-parse HEAD").stdout.strip()
    return sha


def revert(ref: str) -> None:
    """Hard reset to a previous commit ref."""
    if not ref:
        _log.warning("revert called with empty ref, skipping")
        return
    r = _run(f"git reset --hard {ref}")
    if r.returncode != 0:
        _log.warning("revert failed: %s", r.stderr.strip())
    _run("git clean -fd")


def diff_summary() -> str:
    """Return git diff --stat from the last commit."""
    r = _run("git diff --stat HEAD~1")
    return r.stdout.strip()


def changed_files() -> list[str]:
    """Return list of files changed since last commit (staged + unstaged)."""
    r = _run("git diff --name-only HEAD")
    staged = _run("git diff --cached --name-only")
    files = set(
        r.stdout.strip().splitlines() + staged.stdout.strip().splitlines()
    )
    files.discard("")
    return sorted(files)


def changed_files_from(ref: str) -> list[str]:
    """Return list of files changed since a specific ref."""
    if not ref:
        return []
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
    if not ref:
        return ""
    r = _run(f"git diff {ref}")
    return r.stdout.strip()


def stash_save(message: str) -> bool:
    """Stash current changes with a descriptive message. Returns True on success."""
    _run("git add -A")
    r = _run_list(["git", "stash", "push", "-m", message])
    return r.returncode == 0 and "No local changes" not in r.stdout


def stash_pop() -> bool:
    """Pop the most recent stash. Returns True on success."""
    r = _run("git stash pop")
    return r.returncode == 0


def stash_list() -> list[str]:
    """Return list of stash entries."""
    r = _run("git stash list")
    return [line.strip() for line in r.stdout.strip().splitlines() if line.strip()]
