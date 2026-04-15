"""Cognitive guardrails — runtime detection and circuit-breaking for agent loops.

Eight detection mechanisms that prevent the Coder from wasting its tool budget:
  1. budget_milestone   — warns at 50%/75%/90% budget consumption
  2. read_without_edit  — warns after N consecutive reads with no edit
  3. same_file_read     — blocks reading the same file >N times
  4. final_budget       — urgent warning when <5 calls remain and no edit
  5. read_ratio         — warns when read_file exceeds threshold of budget
  6. exact_repeat       — detects identical tool calls repeated 3+ times
  7. similar_repeat     — detects same file read with different offsets 5+ times
  8. pattern_repeat     — detects 5 consecutive calls of the same tool type
"""

from __future__ import annotations

import json
from typing import Any

from pano.genome import (
    DEFAULT_TOOL_BUDGET,
    READ_RATIO_WARN,
    READ_WITHOUT_EDIT_THRESHOLD,
    SAME_FILE_READ_LIMIT,
    TOOL_BUDGET_MILESTONES,
)
from pano.genome.session import Session

# Use configurable constants imported from genome module
# DEFAULT_TOOL_BUDGET, READ_WITHOUT_EDIT_THRESHOLD, TOOL_BUDGET_MILESTONES


def check_budget_milestone(session: Session, tool_budget: int = DEFAULT_TOOL_BUDGET) -> str | None:
    """Return a warning message if a budget milestone is crossed."""
    ratio = session.tool_calls_count / max(tool_budget, 1)
    for milestone in TOOL_BUDGET_MILESTONES:
        if ratio >= milestone and milestone not in session._budget_warnings_sent:
            session._budget_warnings_sent.add(milestone)
            remaining = tool_budget - session.tool_calls_count
            pct = int(milestone * 100)
            edit_status = (
                "你尚未执行任何 edit_file！" if not session._has_any_edit
                else "已有 edit_file 调用。"
            )
            return (
                f"[预算警告] 已使用 {pct}% 工具预算"
                f"（剩余 {remaining} 次）。{edit_status}"
                f"请立即执行 edit_file 修改代码，不要继续只读文件。"
            )
    return None


def check_read_without_edit(
    session: Session, *, threshold: int = READ_WITHOUT_EDIT_THRESHOLD,
) -> str | None:
    """Warn if too many consecutive reads without any edit."""
    if (
        session.evolution_mode
        and session._consecutive_reads_without_edit >= threshold
        and not session._has_any_edit
    ):
        return (
            f"[认知警告] 你已连续执行 {session._consecutive_reads_without_edit} 次"
            " read_file 但从未执行 edit_file。"
            "你已经有足够的信息了。请立即用 edit_file 修改代码。"
            "继续只读不写将浪费全部预算。"
        )
    return None


def check_same_file_reads(
    session: Session, path: str, *, limit: int = SAME_FILE_READ_LIMIT,
) -> str | None:
    """Block reading the same file too many times."""
    count = session._read_files.get(path, 0)
    if count >= limit:
        return (
            f"ERROR: 文件 '{path}' 已读取 {count} 次。"
            "你已经有该文件的完整信息。"
            "请直接用 edit_file 修改它，不要再读取。"
        )
    return None


def check_final_budget(session: Session, tool_budget: int) -> str | None:
    """If only 5 calls remain and no edit yet, inject urgent warning."""
    remaining = tool_budget - session.tool_calls_count
    if (
        session.evolution_mode
        and 0 < remaining <= 5
        and not session._has_any_edit
    ):
        session._failure_reason = "budget_exhausted_no_edit"
        return (
            f"[紧急] 仅剩 {remaining} 次工具调用且你尚未执行任何 edit_file！"
            "你必须立即执行 edit_file 修改代码，否则本次进化将失败。"
            "不要再读取文件。"
        )
    return None


def check_read_ratio(session: Session, *, threshold: float = READ_RATIO_WARN) -> str | None:
    """Warn when read_file calls exceed threshold percentage of budget."""
    # Use configurable threshold from genome module
    if session.tool_calls_count < READ_WITHOUT_EDIT_THRESHOLD + 2 or session._has_any_edit:
        return None
    read_ratio = (
        session._tool_type_counts.get("read_file", 0)
        / max(session.tool_calls_count, 1)
    )
    if read_ratio > threshold:
        return (
            f"[认知警告] read_file 占比 {read_ratio:.0%}，"
            "严重偏离正常工作流。请立即 edit_file。"
        )
    return None


def check_repeat_pattern(
    session: Session, fn_name: str, args: dict[str, Any], tool_path: str,
) -> str | None:
    """Detect exact repeats, similar reads, and tool-type patterns.

    Returns an error message if a repeat pattern is detected, None otherwise.
    Updates session._recent_calls and _recent_tool_names as a side effect.
    """
    call_sig = f"{fn_name}:{json.dumps(args, sort_keys=True)}"
    call_sig_no_offset = (
        f"{fn_name}:{tool_path}" if fn_name == "read_file" else call_sig
    )

    HISTORY_WINDOW = 10

    session._recent_calls.append(call_sig)
    if len(session._recent_calls) > HISTORY_WINDOW:
        session._recent_calls = session._recent_calls[-HISTORY_WINDOW:]

    session._recent_tool_names.append(fn_name)
    if len(session._recent_tool_names) > HISTORY_WINDOW:
        session._recent_tool_names = session._recent_tool_names[-HISTORY_WINDOW:]

    is_exact_repeat = session._recent_calls.count(call_sig) >= 3

    recent_same_file = (
        sum(
            1 for c in session._recent_calls[-8:]
            if c.startswith(call_sig_no_offset)
        )
        if fn_name == "read_file"
        else 0
    )
    is_similar_repeat = recent_same_file >= 5

    is_pattern_repeat = (
        len(session._recent_tool_names) >= 5
        and len(set(session._recent_tool_names[-5:])) == 1
        and fn_name in ("bash", "read_file", "list_dir")
    )

    if not (is_exact_repeat or is_similar_repeat or is_pattern_repeat):
        return None

    if is_exact_repeat:
        reason = "完全相同的调用已执行3次"
    elif is_similar_repeat:
        reason = f"同一文件 '{tool_path}' 的近似读取已执行5次"
    else:
        reason = f"连续5次调用 {fn_name}"

    return (
        f"ERROR: 检测到重复模式（{reason}）。"
        "请停止重复，直接用 edit_file 修改代码。"
        "如果你已完成修改，请输出总结。"
    )


def track_tool_call(session: Session, fn_name: str, tool_path: str) -> None:
    """Update session tracking state after a tool call."""
    session.tool_calls_count += 1
    session._tool_type_counts[fn_name] += 1

    if fn_name == "read_file":
        session._read_files[tool_path] = (
            session._read_files.get(tool_path, 0) + 1
        )
        session._consecutive_reads_without_edit += 1
    elif fn_name == "list_dir":
        key = f"_listdir:{tool_path}"
        session._read_files[key] = session._read_files.get(key, 0) + 1
    elif fn_name in ("edit_file", "write_file"):
        session._has_any_edit = True
        session._consecutive_reads_without_edit = 0


def check_list_dir_abuse(
    session: Session, path: str, *, limit: int = 3
) -> str | None:
    """Block listing the same directory too many times."""
    key = f"_listdir:{path}"
    count = session._read_files.get(key, 0)
    if count >= limit:
        return (
            f"ERROR: 目录 '{path}' 已列出 {count} 次。"
            "你已经知道目录结构了。"
            "请使用 search_in_file 定位文件内容，或直接 read_file 目标文件。"
        )
    return None


def collect_post_batch_warnings(
    session: Session,
    tool_budget: int,
    *,
    read_wo_edit_thresh: int = READ_WITHOUT_EDIT_THRESHOLD,
    read_ratio_threshold: float = READ_RATIO_WARN,
) -> list[str]:
    """Collect all post-batch cognitive warnings for injection."""
    warnings: list[str] = []

    w = check_budget_milestone(session, tool_budget)
    if w:
        warnings.append(w)

    w = check_read_without_edit(session, threshold=read_wo_edit_thresh)
    if w:
        warnings.append(w)

    w = check_final_budget(session, tool_budget)
    if w:
        warnings.append(w)

    w = check_read_ratio(session, threshold=read_ratio_threshold)
    if w:
        warnings.append(w)

    return warnings
