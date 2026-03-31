"""Tests for git operations."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

from pano.core.git_ops import (
    changed_files_from,
    has_uncommitted_changes,
)


def _git(cmd: str, cwd: Path) -> str:
    r = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, cwd=cwd,
    )
    return r.stdout.strip()


def test_has_uncommitted_changes(tmp_path):
    """Test change detection in a temp git repo."""
    _git("git init", tmp_path)
    _git("git -c commit.gpgsign=false commit --allow-empty -m init", tmp_path)

    with patch("pano.core.git_ops.PROJECT_ROOT", tmp_path):
        assert not has_uncommitted_changes()

        (tmp_path / "new.txt").write_text("hi")
        assert has_uncommitted_changes()


def test_changed_files_from(tmp_path):
    """Test diff detection against a ref."""
    _git("git init", tmp_path)
    _git("git -c commit.gpgsign=false commit --allow-empty -m init", tmp_path)
    ref = _git("git rev-parse HEAD", tmp_path)

    (tmp_path / "a.py").write_text("x")
    _git("git add -A", tmp_path)
    _git('git -c commit.gpgsign=false commit -m "add a"', tmp_path)

    with patch("pano.core.git_ops.PROJECT_ROOT", tmp_path):
        files = changed_files_from(ref)
        assert "a.py" in files
