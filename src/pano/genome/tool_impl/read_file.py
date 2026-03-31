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

    # Auto-truncate large files to prevent context overflow
    # Threshold: 200 lines → return first 195 lines + truncation hint
    MAX_TRUNCATE_LINES = 200
    if len(text.splitlines()) > MAX_TRUNCATE_LINES:
        lines_count = len(text.splitlines())
        if lines_count > MAX_TRUNCATE_LINES:
            # Get first 195 lines with original line endings preserved
            full_lines = text.splitlines(keepends=True)[:195]
            # Strip trailing newlines from each line for numbering
            stripped_lines = [line.rstrip('\r\n') for line in full_lines]
            # Build numbered output with consistent format
            numbered_lines = [f"{i + 1:6d}|{line}" for i, line in enumerate(stripped_lines)]
            # Add truncation hint in machine-readable format
            numbered_lines.append(f"[... truncated: {lines_count} lines total]")
            return ToolResult(
                success=True,
                output="\n".join(numbered_lines),
                metadata={
                    "total_lines": lines_count,
                    "shown_from": 1,
                    "shown_to": 195,
                    "truncated": True,
                },
            )
    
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
