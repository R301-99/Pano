"""list_dir 工具 — 列出目录内容。"""

from __future__ import annotations

from macs_sdk.tools.base import ToolResult, validate_path_in_workspace


async def list_dir_tool(
    path: str = ".",
    *,
    workspace: str,
) -> ToolResult:
    """列出目录内容，含类型和大小。

    安全机制：路径必须在 workspace 内。
    """
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, output="", error=str(e))

    if not target.exists():
        return ToolResult(success=False, output="", error=f"目录不存在：{path}")
    if not target.is_dir():
        return ToolResult(success=False, output="", error=f"不是目录：{path}")

    entries: list[str] = []
    try:
        for item in sorted(target.iterdir()):
            if item.name.startswith("."):
                continue
            if item.is_dir():
                entries.append(f"  [DIR]  {item.name}/")
            else:
                size = item.stat().st_size
                entries.append(f"  [FILE] {item.name} ({_human_size(size)})")
    except OSError as e:
        return ToolResult(success=False, output="", error=str(e))

    if not entries:
        return ToolResult(success=True, output="（空目录）", metadata={"count": 0})

    return ToolResult(
        success=True,
        output="\n".join(entries),
        metadata={"count": len(entries)},
    )


def _human_size(size: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f}{unit}" if unit == "B" else f"{size:.1f}{unit}"
        size /= 1024
    return f"{size:.1f}TB"
