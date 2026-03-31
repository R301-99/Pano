"""Tests for constitution — iron law checking (v2.96 open-access)."""

from __future__ import annotations

from unittest.mock import patch

from pano.core.constitution import PROTECTED_PREFIXES, check_quick


def test_protected_prefixes_minimal():
    """v2.96: only tests/ and pyproject.toml are protected."""
    assert "tests/" in PROTECTED_PREFIXES
    assert "pyproject.toml" in PROTECTED_PREFIXES
    assert len(PROTECTED_PREFIXES) == 2


def test_protected_prefixes_allow_core_and_genome():
    """v2.96: core/ and genome/ are both open for evolution."""
    open_paths = [
        "src/pano/core/runner.py",
        "src/pano/genome/agent.py",
        "src/pano/cli.py",
        "src/pano/config.py",
    ]
    for p in open_paths:
        assert not any(p.startswith(pf) for pf in PROTECTED_PREFIXES), (
            f"{p} should NOT be protected in v2.96"
        )


def test_check_protected_files_detects_tests():
    with patch(
        "pano.core.constitution.changed_files_from",
        return_value=["tests/test_core/test_cli.py", "src/pano/cli.py"],
    ):
        from pano.core.constitution import _check_protected_files
        protected = _check_protected_files("fakeref")
        assert "tests/test_core/test_cli.py" in protected
        assert "src/pano/cli.py" not in protected


def test_check_quick_detects_protected():
    with patch(
        "pano.core.constitution._check_tests_pass",
        return_value=(True, ""),
    ), patch(
        "pano.core.constitution.changed_files_from",
        return_value=["tests/test_core/test_cli.py"],
    ):
        ok, violations = check_quick("fakeref")
        assert not ok
        assert any("保护区" in v for v in violations)


def test_check_quick_allows_core():
    """v2.96: modifying core/ should NOT trigger protection."""
    with patch(
        "pano.core.constitution._check_tests_pass",
        return_value=(True, ""),
    ), patch(
        "pano.core.constitution.changed_files_from",
        return_value=["src/pano/core/runner.py"],
    ):
        ok, violations = check_quick("fakeref")
        assert ok
        assert not violations
