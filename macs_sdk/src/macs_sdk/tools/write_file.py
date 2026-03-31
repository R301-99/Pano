"""write_file 工具 — 写入文件内容，记录写入模式。"""

from __future__ import annotations

import shutil

from macs_sdk.tools.base import ToolResult, validate_path_in_workspace


async def write_file_tool(
    path: str,
    content: str,
    *,
    workspace: str,
) -> ToolResult:
    """写入文件内容（全文重写模式）。

    安全机制：
    - 路径必须在 workspace 内
    - 写入前备份原文件（.bak）

    metadata 记录：
    - write_mode: "create" | "overwrite"
    - original_lines: 原文件行数（0 = 新建）
    - new_lines: 新文件行数
    - changed_ratio: 变更比例
    """
    try:
        target = validate_path_in_workspace(path, workspace)
    except ValueError as e:
        return ToolResult(success=False, output="", error=str(e))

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
        return ToolResult(success=False, output="", error=f"写入失败：{e}")

    new_lines = len(content.splitlines())
    changed_ratio = 1.0
    if original_lines > 0:
        changed_ratio = abs(new_lines - original_lines) / max(original_lines, 1)
        changed_ratio = min(changed_ratio, 1.0)

    return ToolResult(
        success=True,
        output=f"已写入 {path}（{new_lines} 行）",
        metadata={
            "write_mode": write_mode,
            "original_lines": original_lines,
            "new_lines": new_lines,
            "changed_ratio": round(changed_ratio, 3),
        },
    )
