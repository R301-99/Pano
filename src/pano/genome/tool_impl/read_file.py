"""read_file tool — read file content with line numbers.

v2.99: Smart truncation for large files —
  - Files ≤500 lines: return full content
  - Files >500 lines (no offset/limit): return function-signature index
    + first 80 lines, guiding Coder to use offset/limit for specific sections
  - Explicit offset/limit always honoured regardless of file size
"""

from __future__ import annotations

import re

from pano.genome.tool_impl.base import ToolResult, validate_path_in_workspace

from .list_dir import list_dir_tool

MAX_LINES = 10000
SMART_TRUNCATE_THRESHOLD = 500
SIGNATURE_RE = re.compile(
    r"^( *)(def |async def |class )", re.MULTILINE,
)


def _build_signature_index(text: str) -> str:
    """Extract function/class signatures with line numbers."""
    lines = text.splitlines()
    sigs: list[str] = []
    for i, line in enumerate(lines, 1):
        stripped = line.lstrip()
        if stripped.startswith(("def ", "async def ", "class ")):
            indent = len(line) - len(stripped)
            prefix = "  " * (indent // 4)
            sig = stripped.split(":", 1)[0].rstrip()
            sigs.append(f"  {i:4d} | {prefix}{sig}")
    return "\n".join(sigs) if sigs else "(无函数/类定义)"


async def read_file_tool(
    path: str,
    *,
    workspace: str,
    offset: int = 1,
    limit: int | None = None,
) -> ToolResult:
    """Read a file with optional line range. Binary detection + smart truncation."""
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not target.exists():
        # File not found → list parent directory contents instead
        from pathlib import Path
        dir_path = str(Path(path).parent) or "."
        dir_result = await list_dir_tool(path=dir_path, workspace=workspace)
        if dir_result.success:
            return ToolResult(
                success=False,
                output=f"File not found: {path}\n\nAvailable in {dir_path}:\n" + dir_result.output,
                error=f"文件不存在：{path}",
            )
        else:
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

    has_explicit_range = (offset != 1) or (limit is not None)

    if total > SMART_TRUNCATE_THRESHOLD and not has_explicit_range:
        sig_index = _build_signature_index(text)
        head_count = min(80, total)
        head_lines = lines[:head_count]
        numbered_head = "".join(
            f"{i + 1:6d}|{line}" for i, line in enumerate(head_lines)
        )
        output = (
            f"## {path} — {total} 行（超过 {SMART_TRUNCATE_THRESHOLD} 行阈值，"
            f"已启用智能摘要）\n\n"
            f"### 函数/类索引\n{sig_index}\n\n"
            f"### 前 {head_count} 行\n{numbered_head}\n\n"
            f"[文件共 {total} 行。请用 read_file(path='{path}', "
            f"offset=行号, limit=行数) 读取你需要修改的具体区域。"
            f"不要反复读取整个文件。]"
        )
        return ToolResult(
            success=True,
            output=output,
            metadata={
                "total_lines": total,
                "shown_from": 1,
                "shown_to": head_count,
                "truncated": True,
                "has_index": True,
            },
        )

    # Gen10: validate offset bounds before slicing for clearer errors
    if offset < 1:
        return ToolResult(success=False, error=f"offset {offset} 小于有效值 1")
    if offset > total:
        return ToolResult(
            success=False,
            error=f"offset {offset} 超出文件范围"
            f"（文件共 {total} 行）。有效范围：1 到 {total}",
        )
    
    start = max(0, offset - 1)
    end = start + (limit or MAX_LINES)
    selected = lines[start:end]
    truncated = end < total

    numbered = "".join(
        f"{start + i + 1:6d}|{line}" for i, line in enumerate(selected)
    )

    if truncated:
        numbered += (
            f"\n... 文件共 {total} 行，已显示 {start + 1}-{min(end, total)} 行。"
            f"用 offset/limit 参数查看更多。"
        )

    return ToolResult(
        success=True,
        output=numbered,
        metadata={
            "total_lines": total,
            "shown_from": start + 1,
            "shown_to": min(end, total),
        },
    )
