"""edit_file tool — SEARCH/REPLACE with three-level matching.

Strategy (ported from MACS):
1. Exact match
2. Indent-tolerant match (strips leading whitespace)
3. Failure feedback with most-similar snippet
"""

from __future__ import annotations

import difflib
import shutil

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace


def _find_exact_match(content: str, search: str) -> list[int]:
    positions = []
    start = 0
    while True:
        idx = content.find(search, start)
        if idx == -1:
            break
        positions.append(idx)
        start = idx + 1
    return positions


def _find_indent_tolerant_match(
    content_lines: list[str],
    search_lines: list[str],
) -> list[int]:
    if not search_lines:
        return []

    stripped_search = [line.lstrip() for line in search_lines]
    positions = []

    for i in range(len(content_lines) - len(search_lines) + 1):
        window = content_lines[i : i + len(search_lines)]
        stripped_window = [line.lstrip() for line in window]
        if stripped_window == stripped_search:
            positions.append(i)

    return positions


def _find_most_similar_snippet(content: str, search: str) -> str:
    content_lines = content.splitlines()
    search_lines = search.splitlines()
    search_len = len(search_lines)

    if not content_lines or not search_lines:
        return ""

    best_ratio = 0.0
    best_snippet = ""
    best_start = 0

    for i in range(max(1, len(content_lines) - search_len + 1)):
        window = content_lines[i : i + search_len]
        window_text = "\n".join(window)
        ratio = difflib.SequenceMatcher(None, search, window_text).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_snippet = window_text
            best_start = i + 1

    if best_ratio < 0.3:
        return ""

    return f"第 {best_start} 行附近（相似度 {best_ratio:.0%}）:\n{best_snippet}"


async def edit_file_tool(
    path: str,
    search: str,
    replace: str,
    *,
    workspace: str,
) -> ToolResult:
    """Edit a file via SEARCH/REPLACE with three-level matching.

    - Empty search → append to end of file
    - Multiple matches → reject, ask for more context
    """
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not target.exists():
        return ToolResult(
            success=False,
            error=f"文件不存在：{path}。如需新建文件，请使用 write_file。",
        )

    try:
        content = target.read_text(encoding="utf-8")
    except Exception as e:
        return ToolResult(success=False, error=f"读取失败：{e}")

    original_lines = len(content.splitlines())

    # Append mode
    if not search:
        shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
        new_content = content.rstrip("\n") + "\n" + replace
        target.write_text(new_content, encoding="utf-8")
        new_lines = len(new_content.splitlines())
        return ToolResult(
            success=True,
            output=f"已在 {path} 末尾追加内容（{new_lines} 行）",
            metadata={
                "edit_mode": "append",
                "original_lines": original_lines,
                "new_lines": new_lines,
            },
        )

    # Level 1: exact match
    positions = _find_exact_match(content, search)

    if not positions:
        # Level 2: indent-tolerant
        content_lines = content.splitlines()
        search_lines = search.splitlines()
        line_positions = _find_indent_tolerant_match(content_lines, search_lines)

        if line_positions:
            if len(line_positions) > 1:
                return ToolResult(
                    success=False,
                    error=f"缩进容差匹配到 {len(line_positions)} 处，请提供更多上下文以唯一定位。",
                )
            start_line = line_positions[0]
            before = content_lines[:start_line]
            after = content_lines[start_line + len(search_lines) :]
            new_content = "\n".join(before + replace.splitlines() + after)
            if content.endswith("\n"):
                new_content += "\n"

            shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
            target.write_text(new_content, encoding="utf-8")
            new_lines = len(new_content.splitlines())
            return ToolResult(
                success=True,
                output=f"已编辑 {path}（缩进容差匹配，修改 {len(search_lines)} 行）",
                metadata={
                    "edit_mode": "search_replace",
                    "match_strategy": "indent_tolerant",
                    "original_lines": original_lines,
                    "new_lines": new_lines,
                },
            )

        # Level 3: failure with hint
        similar = _find_most_similar_snippet(content, search)
        hint = f"\n\n最相似的片段：\n{similar}" if similar else ""
        return ToolResult(
            success=False,
            error=f"未找到匹配内容。请用 read_file 确认文件当前内容后重试。{hint}",
        )

    if len(positions) > 1:
        return ToolResult(
            success=False,
            error=f"精确匹配到 {len(positions)} 处，请提供更多上下文（前后几行）以唯一定位。",
        )

    # Single exact match
    shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
    new_content = content[: positions[0]] + replace + content[positions[0] + len(search) :]
    target.write_text(new_content, encoding="utf-8")

    new_lines = len(new_content.splitlines())
    return ToolResult(
        success=True,
        output=(
            f"已编辑 {path}（精确匹配，"
            f"替换 {len(search.splitlines())} 行 → {len(replace.splitlines())} 行）"
        ),
        metadata={
            "edit_mode": "search_replace",
            "match_strategy": "exact",
            "original_lines": original_lines,
            "new_lines": new_lines,
        },
    )
