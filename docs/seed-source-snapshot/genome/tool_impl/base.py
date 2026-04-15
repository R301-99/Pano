"""Base types and utilities for tool implementations."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ToolResult:
    """Standardized tool execution result."""

    success: bool
    output: str = ""
    error: str | None = None
    metadata: dict = field(default_factory=dict)


def validate_path_in_workspace(path: str, workspace: str) -> Path:
    """Resolve and validate that a path is within the workspace.

    Raises ValueError if the resolved path escapes the workspace.
    """
    ws = Path(workspace).resolve()
    target = (ws / path).resolve()
    if not str(target).startswith(str(ws)):
        raise ValueError(f"路径越界：{path} 不在工作区 {workspace} 内")
    return target
