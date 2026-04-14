"""edit_file tool — SEARCH/REPLACE with three-level matching.

Strategy (ported from MACS):
1. Exact match
2. Indent-tolerant match (strips leading whitespace)
3. Failure feedback with most-similar snippet
"""

from __future__ import annotations

import difflib
import shutil
from pathlib import Path

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace


def _check_python_syntax(target: Path, new_content: str) -> str | None:
    """Compile-check .py content. Returns error message or None if valid."""
    if target.suffix != ".py":
        return None
    try:
        compile(new_content, str(target), "exec")
        return None
    except SyntaxError as e:
        return f"SyntaxError at line {e.lineno}: {e.msg}"


def _write_with_syntax_guard(
    target: Path, new_content: str, bak_path: Path, path: str, metadata: dict,
) -> ToolResult | None:
    """Write content and syntax-check .py files. Returns error ToolResult or None on success."""
    target.write_text(new_content, encoding="utf-8")
    err = _check_python_syntax(target, new_content)
    if err:
        shutil.copy2(bak_path, target)
        return ToolResult(
            success=False,
            error=(
                f"编辑已回滚: {err}。"
                "替换内容导致语法错误，请检查 replace 的完整性（括号、缩进、引号等）。"
            ),
        )
    return None


def _lineno_replace(
    target: Path,
    content: str,
    path: str,
    replace: str,
    start: int,
    end: int,
    original_lines: int,
) -> ToolResult:
    """Replace lines [start, end] (1-indexed, inclusive) with replace text."""
    lines = content.splitlines(keepends=True)
    total = len(lines)

    if start < 1 or end < start or start > total:
        return ToolResult(
            success=False,
            error=(
                f"行号范围无效: start={start}, end={end}, "
                f"文件共 {total} 行。start 必须 >=1 且 <= {total}，end >= start。"
            ),
        )
    end = min(end, total)

    before = lines[: start - 1]
    after = lines[end:]
    replace_lines = replace.splitlines(keepends=True)
    if replace_lines and not replace_lines[-1].endswith("\n"):
        replace_lines[-1] += "\n"

    new_lines = before + replace_lines + after
    new_content = "".join(new_lines)

    bak_path = target.with_suffix(target.suffix + ".bak")
    shutil.copy2(target, bak_path)
    meta = {
        "edit_mode": "lineno_replace",
        "lineno_start": start,
        "lineno_end": end,
        "replaced_lines": end - start + 1,
        "new_lines_count": len(replace_lines),
        "original_lines": original_lines,
        "new_lines": len(new_content.splitlines()),
    }
    err = _write_with_syntax_guard(target, new_content, bak_path, path, meta)
    if err:
        return err
    return ToolResult(
        success=True,
        output=(
            f"已编辑 {path}（行号替换 L{start}-L{end}，"
            f"{end - start + 1} 行 → {len(replace_lines)} 行）"
        ),
        metadata=meta,
    )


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


def _get_context_lines(content_lines: list[str], start_line: int, surrounding: int = 2) -> str:
    """Get surrounding context lines with line numbers."""
    total = len(content_lines)
    first_line = max(0, start_line - surrounding)
    last_line = min(total, start_line + surrounding)
    
    lines = []
    if first_line > 0:
        lines.append(f"    ... (第 {first_line} 行之前的省略)")
    
    for i in range(first_line, last_line):
        # Show current matching line as-is, others indented
        indent = "    *" if i == start_line else "    "
        lines.append(f"{indent}{i + 1}: {content_lines[i].rstrip()}")
    
    if last_line < total:
        lines.append(f"    ... (第 {last_line + 1} 行之后的省略)")
    
    return "\n".join(lines)


def _find_most_similar_snippets(
    content: str, search: str, top_n: int = 3
) -> list[tuple[int, float, str]]:
    """Find top-N most similar code snippets with position and similarity score.

    Returns: List of (line_number, similarity_ratio, snippet_text)
    """
    content_lines = content.splitlines()
    search_lines = search.splitlines()
    search_len = len(search_lines)

    if not content_lines or not search_lines:
        return []

    candidates: list[tuple[float, int, str]] = []

    for i in range(max(1, len(content_lines) - search_len + 1)):
        window = content_lines[i : i + search_len]
        window_text = "\n".join(window)
        ratio = difflib.SequenceMatcher(None, search, window_text).ratio()
        if ratio >= 0.3:  # Minimum threshold
            candidates.append((ratio, i + 1, window_text))

    # Sort by similarity descending
    candidates.sort(key=lambda x: x[0], reverse=True)
    return [(pos, ratio, text) for ratio, pos, text in candidates[:top_n]]


def _generate_similarity_diff(
    line_num: int,
    similarity_ratio: float,
    candidate_text: str,
    search_text: str,
    search_lines: list[str],
) -> str:
    """Generate formatted similarity comparison for a single candidate.

    Returns a structured diff message showing differences between search and candidate.
    """
    lines = [f"\n🔍 找到高度相似的片段 (相似度 {similarity_ratio:.1%})"]
    lines.append(f"   位置：第 {line_num} 行附近")
    
    # Show unified diff
    lines.append("\n💡 差异对比:")
    diff = difflib.unified_diff(
        search_lines,
        candidate_text.splitlines(),
        fromfile="搜索文本",
        tofile=f"文件内容 (第{line_num}行)",
        lineterm="",
    )
    
    has_output = False
    for line in diff:
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
            lines.append(f"   {line}")
            has_output = True
    
    if not has_output:
        lines.append("   (几乎完全匹配，可能仅缩进不同)")
    
    return "\n".join(lines)


def _format_similarity_feedback(
    candidates: list[tuple[int, float, str]],
    search_len: int,
    search_text: str = "",
) -> str:
    """Format top-N matches with diff highlighting.

    If search_text is provided, shows unified diff between search and candidates.
    """
    if not candidates:
        return ""

    lines = ["\n\n可能的候选（按相似度降序）:"]
    search_lines = search_text.splitlines() if search_text else []

    for idx, (start_line, ratio, snippet_text) in enumerate(candidates, 1):
        lines.append(f"\n#{idx}. 第 {start_line} 行附近 (相似度 {ratio:.1%})")

        if search_lines:
            lines.append("差异对比:")
            diff = difflib.unified_diff(
                search_lines,
                snippet_text.splitlines(),
                fromfile="搜索文本",
                tofile=f"候选内容 (第{start_line}行)",
                lineterm="",
            )
            has_output = False
            for line in diff:
                if line.startswith(("+", "-")) and not line.startswith(("+++", "---")):
                    lines.append(f"    {line}")
                    has_output = True
            if not has_output:
                lines.append("    (几乎完全匹配，可能仅缩进不同)")
        else:
            lines.append("上下文:")

        snippet_lines = snippet_text.splitlines()
        if not search_lines or not has_output:
            for i, snip_line in enumerate(snippet_lines[:5]):
                actual_line = start_line + i
                lines.append(f"    ~{actual_line}: {snip_line.rstrip()}")
            if len(snippet_lines) > 5:
                lines.append(f"    ... (还有 {len(snippet_lines) - 5} 行未显示)")
    
    lines.append("\n建议：使用 read_file 确认目标位置的实际内容后重试 edit_file。")
    return "\n".join(lines)


async def edit_file_tool(
    path: str,
    search: str,
    replace: str,
    *,
    workspace: str,
    lineno_start: int | None = None,
    lineno_end: int | None = None,
) -> ToolResult:
    """Edit a file via SEARCH/REPLACE or LINE-NUMBER replacement.

    Modes (priority order):
    1. lineno_start + lineno_end set → replace specified line range
    2. search empty → append to end of file
    3. search non-empty → three-level matching (exact / indent-tolerant / fail)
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

    # Line-number replacement mode
    if lineno_start is not None and lineno_end is not None:
        return _lineno_replace(target, content, path, replace,
                               lineno_start, lineno_end, original_lines)

    # Append mode
    if not search:
        bak_path = target.with_suffix(target.suffix + ".bak")
        shutil.copy2(target, bak_path)
        new_content = content.rstrip("\n") + "\n" + replace
        meta = {"edit_mode": "append", "original_lines": original_lines,
                "new_lines": len(new_content.splitlines())}
        err = _write_with_syntax_guard(target, new_content, bak_path, path, meta)
        if err:
            return err
        return ToolResult(
            success=True,
            output=f"已在 {path} 末尾追加内容（{meta['new_lines']} 行）",
            metadata=meta,
        )

    # Level 1: exact match
    positions = _find_exact_match(content, search)

    if not positions:
        # Level 1.5: fuzzy/similarity check (before indented version matching)
        if search.strip():
            content_lines = content.splitlines()
            search_words = set(search.lower().strip().split())
            
            best_similarity = 0
            best_position = -1
            
            for i, line in enumerate(content_lines):
                line_lower = line.lower()
                matching_words = search_words & set(line_lower.split())
                if matching_words:
                    similarity = len(matching_words) / len(search_words)
                    if similarity > best_similarity:
                        best_similarity = similarity
                        best_position = i + 1  # 1-indexed
            
            if best_position > 0 and best_similarity > 0.6:
                # Show intelligent suggestion before giving up
                snippet_start = max(0, best_position - 3)
                snippet_end = min(len(content_lines), best_position + 2)
                context_lines = [f"第 {j+1} 行：{content_lines[j].rstrip()}" 
                               for j in range(snippet_start, snippet_end)]
                
                return ToolResult(
                    success=False,
                    error=(
                        f"未找到精确匹配的文本。\n\n"
                        f"检测到相似的代码在第 {best_position} 行附近:\n"
                        f"{chr(10).join(f'    {line}' for line in context_lines)}\n\n"
                        f"相似度：{best_similarity*100:.0f}%\n\n"
                        f"您是否想要替换此处？请确认搜索词是否完全正确，或提供更多上下文以唯一定位。"
                    ),
                )
        
        # Level 2: indent-tolerant
        content_lines = content.splitlines()
        search_lines = search.splitlines()
        line_positions = _find_indent_tolerant_match(content_lines, search_lines)

        if line_positions:
            if len(line_positions) > 1:
                context = "\n\n候选位置详情:\n"
                for i, line_num in enumerate(line_positions[:5], 1):  # Show up to 5 candidates
                    snippet_start = max(0, line_num - 3)
                    snippet_end = min(len(content_lines), line_num + len(search_lines))
                    lines_block = [
                        f"第 {j+1} 行: {content_lines[j].rstrip()}"
                        for j in range(snippet_start, snippet_end)
                    ]
                    context += f"\n{i}. 第 {line_num} 行附近:\n"
                    context += "\n".join(f"   {ln}" for ln in lines_block)

                if len(line_positions) > 5:
                    extra = len(line_positions) - 5
                    context += f"\n... (还有 {extra} 个匹配未显示)"

                return ToolResult(
                    success=False,
                    error=(
                        f"缩进容差匹配到 {len(line_positions)} 处，"
                        f"请提供更多上下文以唯一定位。{context}"
                    ),
                )
            start_line = line_positions[0]
            before = content_lines[:start_line]
            after = content_lines[start_line + len(search_lines) :]
            new_content = "\n".join(before + replace.splitlines() + after)
            if content.endswith("\n"):
                new_content += "\n"

            bak_path = target.with_suffix(target.suffix + ".bak")
            shutil.copy2(target, bak_path)
            meta = {"edit_mode": "search_replace",
                    "match_strategy": "indent_tolerant",
                    "original_lines": original_lines,
                    "new_lines": len(new_content.splitlines())}
            err = _write_with_syntax_guard(
                target, new_content, bak_path, path, meta,
            )
            if err:
                return err
            return ToolResult(
                success=True,
                output=f"已编辑 {path}（缩进容差匹配，修改 {len(search_lines)} 行）",
                metadata=meta,
            )

        # Level 3: failure with detailed hints + line range suggestion
        candidates = _find_most_similar_snippets(content, search)
        if candidates:
            hint = _format_similarity_feedback(
                candidates, len(search.splitlines()), search_text=search,
            )
            best_line = candidates[0][0]
            hint += (
                f"\n\n💡 建议: read_file(path='{path}', "
                f"offset={max(1, best_line - 5)}, "
                f"limit={len(search_lines) + 10}) "
                f"然后用精确内容重试 edit_file。"
            )
        else:
            hint = (
                "\n未找到相似片段。请确保搜索文本完全正确。"
                f"\n💡 文件共 {len(content_lines)} 行。"
                f"建议: read_file(path='{path}') 查看完整内容。"
            )
        return ToolResult(
            success=False,
            error=f"未找到匹配内容。{hint}",
        )

    if len(positions) > 1:
        content_lines = content.splitlines()

        def _char_offset_to_line(offset: int) -> int:
            return content[:offset].count("\n") + 1

        context = "\n\n候选位置详情:\n"
        for i, char_pos in enumerate(positions[:5], 1):
            line_num = _char_offset_to_line(char_pos)
            snippet_start = max(0, line_num - 2)
            snippet_end = min(
                len(content_lines), line_num + len(search.splitlines()) + 1
            )
            lines_block = [
                f"第 {j + 1} 行: {content_lines[j].rstrip()}"
                for j in range(snippet_start, snippet_end)
            ]
            context += f"\n{i}. 第 {line_num} 行附近:\n"
            context += "\n".join(f"   {ln}" for ln in lines_block)

        if len(positions) > 5:
            context += f"\n... (还有 {len(positions) - 5} 个匹配未显示)"

        return ToolResult(
            success=False,
            error=(
                f"精确匹配到 {len(positions)} 处，"
                f"请提供更多上下文以唯一定位。{context}"
            ),
        )

    # Single exact match
    bak_path = target.with_suffix(target.suffix + ".bak")
    shutil.copy2(target, bak_path)
    new_content = content[: positions[0]] + replace + content[positions[0] + len(search) :]
    meta = {"edit_mode": "search_replace", "match_strategy": "exact",
            "original_lines": original_lines,
            "new_lines": len(new_content.splitlines())}
    err = _write_with_syntax_guard(target, new_content, bak_path, path, meta)
    if err:
        return err
    return ToolResult(
        success=True,
        output=(
            f"已编辑 {path}（精确匹配，"
            f"替换 {len(search.splitlines())} 行 → {len(replace.splitlines())} 行）"
        ),
        metadata=meta,
    )
