"""edit_file 工具 — SEARCH/REPLACE 精准编辑。

三级匹配策略（参考 Aider flexible_search_and_replace）：
1. 精确匹配：逐字符匹配 search 块
2. 缩进容差：忽略前导空白差异（LLM 常丢失缩进）
3. 失败反馈：返回文件中最相似的片段，帮助 Agent 修正
"""

from __future__ import annotations

import difflib
import shutil

from macs_sdk.tools.base import ToolResult, validate_path_in_workspace


def _strip_leading_whitespace(text: str) -> str:
    """移除每行的前导空白，用于缩进容差匹配。"""
    return "\n".join(line.lstrip() for line in text.splitlines())


def _find_exact_match(content: str, search: str) -> list[int]:
    """精确匹配，返回所有匹配位置的起始索引。"""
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
    content_lines: list[str], search_lines: list[str],
) -> list[int]:
    """缩进容差匹配：忽略前导空白差异。

    返回匹配的起始行号列表。
    """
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


def _find_most_similar_snippet(content: str, search: str, n_lines: int = 5) -> str:
    """找到文件中与 search 最相似的片段，用于失败反馈。"""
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
    """精准编辑文件：用 replace 替换 search 匹配的内容。

    匹配策略：
    1. 精确匹配 search 内容
    2. 如果精确匹配失败，尝试忽略缩进差异
    3. 如果仍然失败，返回最相似的片段帮助修正

    特殊行为：
    - search 为空 → 在文件末尾追加 replace 内容
    - 多处匹配 → 拒绝执行，要求提供更多上下文
    """
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, output="", error=str(e))

    if not target.exists():
        return ToolResult(
            success=False, output="",
            error=f"文件不存在：{path}。如需新建文件，请使用 write_file。",
        )

    try:
        content = target.read_text(encoding="utf-8")
    except Exception as e:
        return ToolResult(success=False, output="", error=f"读取失败：{e}")

    original_lines = len(content.splitlines())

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
                "match_strategy": "append",
            },
        )

    positions = _find_exact_match(content, search)
    match_strategy = "exact"

    if not positions:
        content_lines = content.splitlines()
        search_lines = search.splitlines()
        line_positions = _find_indent_tolerant_match(content_lines, search_lines)

        if line_positions:
            match_strategy = "indent_tolerant"
            if len(line_positions) > 1:
                return ToolResult(
                    success=False, output="",
                    error=(
                        f"缩进容差匹配到 {len(line_positions)} 处，"
                        "请提供更多上下文以唯一定位。"
                    ),
                )
            start_line = line_positions[0]
            before = content_lines[:start_line]
            after = content_lines[start_line + len(search_lines):]
            new_content = "\n".join(before + replace.splitlines() + after)
            if content.endswith("\n"):
                new_content += "\n"

            shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
            target.write_text(new_content, encoding="utf-8")
            new_lines = len(new_content.splitlines())
            changed = len(search_lines)
            return ToolResult(
                success=True,
                output=f"已编辑 {path}（缩进容差匹配，修改 {changed} 行）",
                metadata={
                    "edit_mode": "search_replace",
                    "original_lines": original_lines,
                    "new_lines": new_lines,
                    "match_strategy": match_strategy,
                    "lines_changed": changed,
                },
            )

        similar = _find_most_similar_snippet(content, search)
        hint = ""
        if similar:
            hint = f"\n\n最相似的片段：\n{similar}"
        return ToolResult(
            success=False, output="",
            error=(
                f"未找到匹配内容。请用 read_file 确认文件当前内容后重试。{hint}"
            ),
        )

    if len(positions) > 1:
        return ToolResult(
            success=False, output="",
            error=(
                f"精确匹配到 {len(positions)} 处，"
                "请提供更多上下文（前后几行）以唯一定位。"
            ),
        )

    shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
    new_content = content[:positions[0]] + replace + content[positions[0] + len(search):]
    target.write_text(new_content, encoding="utf-8")

    new_lines = len(new_content.splitlines())
    search_line_count = len(search.splitlines())
    replace_line_count = len(replace.splitlines())

    return ToolResult(
        success=True,
        output=f"已编辑 {path}（精确匹配，替换 {search_line_count} 行 → {replace_line_count} 行）",
        metadata={
            "edit_mode": "search_replace",
            "original_lines": original_lines,
            "new_lines": new_lines,
            "match_strategy": match_strategy,
            "lines_changed": search_line_count,
        },
    )
