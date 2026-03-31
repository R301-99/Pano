"""write_file tool — create or overwrite files with backup."""

from __future__ import annotations

import shutil

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace


async def write_file_tool(
    path: str,
    content: str,
    *,
    workspace: str,
) -> ToolResult:
    """Write content to a file. Backs up existing files before overwrite."""
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    original_lines = 0
    write_mode = "create"

    if target.exists():
        write_mode = "overwrite"
        try:
            original_text = target.read_text(encoding="utf-8")
            original_lines = len(original_text.splitlines())
            shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
        except Exception:
            original_lines = 0

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    except OSError as e:
        return ToolResult(success=False, error=f"写入失败：{e}")

    new_lines = len(content.splitlines())

    return ToolResult(
        success=True,
        output=f"已写入 {path}（{new_lines} 行）",
        metadata={
            "write_mode": write_mode,
            "original_lines": original_lines,
            "new_lines": new_lines,
        },
    )
