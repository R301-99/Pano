"""Tests that verify the project structure is intact."""

from __future__ import annotations

from pathlib import Path


def test_core_modules_exist(project_root: Path):
    core = project_root / "src" / "pano" / "core"
    assert (core / "__init__.py").exists()
    assert (core / "runner.py").exists()
    assert (core / "evolver.py").exists()
    assert (core / "constitution.py").exists()
    assert (core / "git_ops.py").exists()
    assert (core / "reviewer.py").exists()
    assert (core / "chat_agent.py").exists()
    assert (core / "planner.py").exists()
    assert (core / "context.py").exists()


def test_genome_modules_exist(project_root: Path):
    genome = project_root / "src" / "pano" / "genome"
    assert (genome / "__init__.py").exists()
    assert (genome / "agent.py").exists()
    assert (genome / "prompts.py").exists()
    assert (genome / "tools.py").exists()
    assert (genome / "compress.py").exists()
    assert (genome / "memory.py").exists()
    assert (genome / "config.toml").exists()


def test_tool_impl_modules_exist(project_root: Path):
    impl = project_root / "src" / "pano" / "genome" / "tool_impl"
    assert (impl / "__init__.py").exists()
    assert (impl / "base.py").exists()
    assert (impl / "bash.py").exists()
    assert (impl / "read_file.py").exists()
    assert (impl / "write_file.py").exists()
    assert (impl / "edit_file.py").exists()
    assert (impl / "list_dir.py").exists()
    assert (impl / "web_search.py").exists()


def test_logs_directory_exist(project_root: Path):
    assert (project_root / "logs").is_dir()
    assert (project_root / "logs" / "runs").is_dir()


def test_workspace_directory_exists(project_root: Path):
    assert (project_root / "workspace").is_dir()
