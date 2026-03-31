"""Tests for constitution — iron law checking."""

from __future__ import annotations

from unittest.mock import patch

from pano.core.constitution import PROTECTED_PREFIXES, check_quick


def test_protected_prefixes_cover_core():
    assert any(p.startswith("src/pano/core/") for p in PROTECTED_PREFIXES)
    assert any(p.startswith("tests/test_core/") for p in PROTECTED_PREFIXES)
    assert "pyproject.toml" in PROTECTED_PREFIXES


def test_protected_prefixes_allow_genome():
    """Genome files should NOT be in the protected list."""
    genome_paths = ["src/pano/genome/agent.py", "src/pano/genome/tools.py"]
    for gp in genome_paths:
        assert not any(gp.startswith(p) for p in PROTECTED_PREFIXES), (
            f"{gp} should not be protected"
        )


def test_check_protected_files_detects_core():
    with patch(
        "pano.core.constitution.changed_files_from",
        return_value=["src/pano/core/runner.py", "src/pano/genome/agent.py"],
    ):
        from pano.core.constitution import _check_protected_files
        protected = _check_protected_files("fakeref")
        assert "src/pano/core/runner.py" in protected
        assert "src/pano/genome/agent.py" not in protected


def test_check_quick_detects_protected():
    with patch(
        "pano.core.constitution._check_tests_pass",
        return_value=(True, ""),
    ), patch(
        "pano.core.constitution.changed_files_from",
        return_value=["src/pano/core/runner.py"],
    ):
        ok, violations = check_quick("fakeref")
        assert not ok
        assert any("保护区" in v for v in violations)
