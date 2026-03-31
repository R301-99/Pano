"""Constitution — iron law enforcement for the evolution loop.

Four iron laws, all code-enforced:
1. Modifications must be revertible (handled by evolver via git snapshot)
2. pytest must pass after modifications
3. Agent must be able to self-check (start + complete a minimal task)
4. Protected area (core/) must not be touched
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from pano.core.git_ops import changed_files_from

PROJECT_ROOT = Path(__file__).parent.parent.parent.parent

PROTECTED_PREFIXES = (
    "src/pano/core/",
    "src/pano/__init__.py",
    "src/pano/__main__.py",
    "src/pano/cli.py",
    "src/pano/config.py",
    "tests/test_core/",
    "pyproject.toml",
    "pano",
)


async def check_all(config: dict[str, Any], snapshot_ref: str) -> tuple[bool, list[str]]:
    """Run all iron law checks. Returns (passed, violations)."""
    violations: list[str] = []

    if not _check_tests_pass():
        violations.append("铁律2: pytest 未全绿")

    if not await _check_agent_can_run(config):
        violations.append("铁律3: agent 无法启动或完成自检任务")

    protected = _check_protected_files(snapshot_ref)
    if protected:
        violations.append(f"铁律4: 修改了保护区文件: {protected}")

    return len(violations) == 0, violations


def _check_tests_pass() -> bool:
    """Iron law 2: pytest must pass."""
    venv_python = PROJECT_ROOT / ".venv" / "bin" / "python"
    python_cmd = str(venv_python) if venv_python.exists() else "python"
    result = subprocess.run(
        [python_cmd, "-m", "pytest", "tests/", "-x", "-q", "--tb=short"],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=PROJECT_ROOT,
    )
    return result.returncode == 0


def _check_protected_files(snapshot_ref: str) -> list[str]:
    """Iron law 4: no changes to protected area."""
    changed = changed_files_from(snapshot_ref)
    return [f for f in changed if any(f.startswith(p) for p in PROTECTED_PREFIXES)]


async def _check_agent_can_run(config: dict[str, Any]) -> bool:
    """Iron law 3: agent can start and complete a minimal task."""
    try:
        from pano.genome.agent import run

        result = await run(
            "回答：1+1等于几？只回答数字。",
            config=config,
            workspace="/tmp/pano_selfcheck",
        )
        return not result.get("abandoned", True)
    except Exception:
        return False
