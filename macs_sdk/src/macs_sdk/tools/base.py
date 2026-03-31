"""工具基础设施 — 统一结果模型和安全校验。"""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel


class ToolResult(BaseModel):
    """工具执行结果（Pydantic Model，可序列化）。"""

    success: bool
    output: str
    error: str | None = None
    metadata: dict = {}


def validate_path_in_workspace(path: str, workspace: str) -> Path:
    """校验路径在 workspace 内，防止路径遍历攻击。

    Returns resolved absolute path.
    Raises ValueError if path escapes workspace.
    """
    ws = Path(workspace).resolve()
    target = (ws / path).resolve()
    if not str(target).startswith(str(ws)):
        raise ValueError(f"路径越界：{path} 不在工作区 {workspace} 内")
    return target
