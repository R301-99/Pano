"""list_dir tool — list directory contents with modified time info."""

from __future__ import annotations

from datetime import datetime

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace


def _human_size(size: int) -> str:
    """Convert bytes to human-readable format (B/KB/MB only).
    
    Thresholds:
    - < 1024 bytes: "X B"
    - >= 1024 and < 1024^2: "X.X KB"
    - >= 1024^2: "X.X MB"
    - Never show GB+ to avoid excessive output volume
    """
    if size < 1024:
        return f"{size:.0f} B"
    size /= 1024
    if size < 1024:
        return f"{size:.1f} KB"
    size /= 1024
    if size < 1024:
        return f"{size:.1f} MB"
    # Cap at MB to prevent context overflow from large files
    return f"{size:.1f} MB+"


async def list_dir_tool(
    path: str = ".",
    *,
    workspace: str,
) -> ToolResult:
    """List directory contents with type and size info."""
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not target.exists():
        return ToolResult(success=False, error=f"目录不存在：{path}")
    if not target.is_dir():
        return ToolResult(success=False, error=f"不是目录：{path}")

    entries: list[str] = []
    try:
        for item in sorted(target.iterdir()):
            if item.name.startswith("."):
                continue
            if item.is_dir():
                entries.append(f"  [DIR]  {item.name}/")
            else:
                size = item.stat().st_size
                mtime_dt = datetime.fromtimestamp(item.stat().st_mtime)
                mtime_str = mtime_dt.strftime("%Y-%m-%d %H:%M")
                line_info = ""
                # PANO-GEN34-PY-TOML-LINES: enhanced to show actual line count for .py and .toml files
                if item.suffix == ".py":
                    try:
                        line_count = len(
                            item.read_text(encoding="utf-8").splitlines()
                        )
                        line_info = f" {line_count}行 ({_human_size(size)})"
                    except Exception:
                        # Fallback to original behavior on read error
                        line_info = f" ({_human_size(size)})"
                elif item.suffix == ".toml":
                    try:
                        line_count = len(
                            item.read_text(encoding="utf-8").splitlines()
                        )
                        line_info = f" {line_count}行 ({_human_size(size)})"
                    except Exception:
                        line_info = f" ({_human_size(size)})"
                if item.suffix == ".py":
                    # .py files: show line count as primary info with size in parens
                    entries.append(
                        f"  [FILE] {item.name}"
                        f" {line_info}  修改于 {mtime_str}"
                    )
                elif item.suffix == ".toml":
                    # .toml files: same format as .py
                    entries.append(
                        f"  [FILE] {item.name}"
                        f" {line_info}  修改于 {mtime_str}"
                    )
                else:
                    # Other files: original format
                    entries.append(
                        f"  [FILE] {item.name}"
                        f" ({_human_size(size)}{line_info})"
                        f"  修改于 {mtime_str}"
                    )
    except OSError as e:
        return ToolResult(success=False, error=str(e))

    if not entries:
        return ToolResult(success=True, output="（空目录）", metadata={"count": 0})

    return ToolResult(
        success=True,
        output="\n".join(entries),
        metadata={"count": len(entries)},
    )
