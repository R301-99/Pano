"""search_in_file tool — grep-like search within a single file.

Returns matching lines with line numbers, enabling Coder to locate code
without repeatedly read_file-ing different offsets.
"""

from __future__ import annotations

import re

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace

MAX_MATCHES = 30


async def search_in_file_tool(
    path: str,
    pattern: str,
    *,
    workspace: str,
) -> ToolResult:
    """Search for a pattern in a file, returning matching lines with numbers."""
    if not pattern:
        return ToolResult(success=False, error="搜索模式不能为空")

    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not target.exists():
        return ToolResult(success=False, error=f"文件不存在：{path}")
    if not target.is_file():
        return ToolResult(success=False, error=f"不是文件：{path}")

    try:
        text = target.read_text(encoding="utf-8")
    except Exception as e:
        return ToolResult(success=False, error=f"读取失败：{e}")

    lines = text.splitlines()
    pattern_lower = pattern.lower()

    try:
        regex = re.compile(pattern, re.IGNORECASE)
        use_regex = True
    except re.error:
        use_regex = False

    matches: list[str] = []
    for i, line in enumerate(lines, 1):
        hit = regex.search(line) if use_regex else (pattern_lower in line.lower())
        if hit:
            matches.append(f"{i:6d}|{line}")
            if len(matches) >= MAX_MATCHES:
                break

    if not matches:
        return ToolResult(
            success=True,
            output=f"在 {path}（{len(lines)} 行）中未找到匹配 '{pattern}' 的内容。",
        )

    header = f"## {path} — 匹配 '{pattern}'（{len(matches)} 处"
    if len(matches) >= MAX_MATCHES:
        header += f"，已截断前 {MAX_MATCHES} 处"
    header += f"，文件共 {len(lines)} 行）\n"

    return ToolResult(
        success=True,
        output=header + "\n".join(matches),
        metadata={"match_count": len(matches), "total_lines": len(lines)},
    )
