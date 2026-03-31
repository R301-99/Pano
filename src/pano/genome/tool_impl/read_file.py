"""read_file tool — read file content with line numbers."""

from __future__ import annotations

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace

MAX_LINES = 10000


async def read_file_tool(
    path: str,
    *,
    workspace: str,
    offset: int = 1,
    limit: int | None = None,
) -> ToolResult:
    """Read a file with optional line range. Binary detection + truncation."""
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not target.exists():
        return ToolResult(success=False, error=f"文件不存在：{path}")
    if not target.is_file():
        return ToolResult(success=False, error=f"不是文件：{path}")

    try:
        raw = target.read_bytes()
    except OSError as e:
        return ToolResult(success=False, error=str(e))

    if b"\x00" in raw[:8192]:
        return ToolResult(success=False, error=f"二进制文件，无法读取：{path}")

    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult(success=False, error=f"文件编码不是 UTF-8：{path}")

    lines = text.splitlines(keepends=True)
    total = len(lines)

    start = max(0, offset - 1)
    end = start + (limit or MAX_LINES)
    selected = lines[start:end]
    truncated = end < total

    numbered = "".join(f"{start + i + 1:6d}|{line}" for i, line in enumerate(selected))

    if truncated:
        numbered += (
            f"\n... 文件共 {total} 行，已显示 {start + 1}-{min(end, total)} 行。"
            f"用 offset/limit 参数查看更多。"
        )

    return ToolResult(
        success=True,
        output=numbered,
        metadata={"total_lines": total, "shown_from": start + 1, "shown_to": min(end, total)},
    )
