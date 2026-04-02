"""Agent loop — step/Session layered architecture for task execution and dialogue.

v2.99: Cognitive self-awareness + loop-boundary hardening —
  - read_without_edit detection: warns after N consecutive reads with no edit
  - tool-type ratio monitoring: warns when read_file exceeds 70% of budget
  - same-file repeat detection: blocks reading the same file >3 times
  - similar-call detection: same tool+path with different offset counts as repeat
  - budget milestone warnings at 50%/75%/90%
  - final-5 edit enforcement: last 5 calls must include edit_file
  - _read_files tracking: per-file read count in Session
  - _tool_type_counts: per-tool-name call distribution
  - enhanced to_result with tool_distribution and failure_reason
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any

import litellm

from pano.genome.compress import compress_messages
from pano.genome.prompts import load_system_prompt
from pano.genome.tools import (
    EVOLUTION_TOOL_SCHEMAS,
    TOOL_SCHEMAS,
    dispatch_tool,
)

DEFAULT_TOOL_BUDGET = 40
DEFAULT_ERROR_THRESHOLD = 5
LLM_TIMEOUT = 120
READ_WITHOUT_EDIT_THRESHOLD = 8
SAME_FILE_READ_LIMIT = 3
READ_RATIO_WARN = 0.70
BUDGET_MILESTONES = (0.50, 0.75, 0.90)


class StepResult(Enum):
    """Outcome of a single agent step."""

    TOOL_CALLS = auto()
    RESPONSE = auto()
    ERROR = auto()


@dataclass
class Session:
    """Mutable state container for an agent session."""

    config: dict[str, Any]
    workspace: str
    messages: list[dict] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    turns: int = 0
    on_text: Callable[[str], None] | None = None
    last_response: str = ""
    last_error: str = ""
    evolution_mode: bool = False

    _recent_calls: list[str] = field(default_factory=list)
    _recent_tool_names: list[str] = field(default_factory=list)
    _consecutive_errors: int = 0
    tool_calls_count: int = 0
    errors_count: int = 0
    _start_time: float = field(default_factory=time.monotonic)

    _read_files: dict[str, int] = field(default_factory=dict)
    _tool_type_counts: Counter = field(default_factory=Counter)
    _consecutive_reads_without_edit: int = 0
    _has_any_edit: bool = False
    _budget_warnings_sent: set[float] = field(default_factory=set)
    _failure_reason: str = ""

    def to_result(self, *, abandoned: bool = False) -> dict[str, Any]:
        """Serialize session state to the standard result dict."""
        elapsed = time.monotonic() - self._start_time
        d: dict[str, Any] = {
            "output": self.last_response or self.last_error,
            "turns": self.turns,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "abandoned": abandoned,
            "tool_calls_count": self.tool_calls_count,
            "errors_count": self.errors_count,
            "elapsed_seconds": round(elapsed, 1),
            "tool_distribution": dict(self._tool_type_counts),
            "has_edit": self._has_any_edit,
        }
        if self._failure_reason:
            d["failure_reason"] = self._failure_reason
        if abandoned and self.last_error:
            d["error"] = self.last_error
        return d


def _rewrite_path_arg(args: dict, evolution_mode: bool) -> dict:
    """Auto-strip src/pano/ prefix from path arguments in evolution mode."""
    if not evolution_mode:
        return args
    path = args.get("path", "")
    if not path:
        return args
    prefixes = ("src/pano/", "/src/pano/", "src\\pano\\")
    for prefix in prefixes:
        if path.startswith(prefix):
            args = dict(args)
            args["path"] = path[len(prefix):]
            break
    return args


def _check_budget_milestone(session: Session, tool_budget: int) -> str | None:
    """Return a warning message if a budget milestone is crossed."""
    ratio = session.tool_calls_count / max(tool_budget, 1)
    for milestone in BUDGET_MILESTONES:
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


def _check_read_without_edit(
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


def _check_same_file_reads(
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


def _check_final_budget(session: Session, tool_budget: int) -> str | None:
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


async def step(session: Session) -> StepResult:
    """Atomic operation: one LLM call -> dispatch tool_calls or return text."""
    config = session.config
    agent_cfg = config.get("agent", {})
    tool_budget = agent_cfg.get("tool_budget", DEFAULT_TOOL_BUDGET)
    error_threshold = agent_cfg.get(
        "error_threshold", DEFAULT_ERROR_THRESHOLD
    )
    read_wo_edit_thresh = agent_cfg.get(
        "read_without_edit_threshold", READ_WITHOUT_EDIT_THRESHOLD
    )
    same_file_limit = agent_cfg.get(
        "same_file_read_limit", SAME_FILE_READ_LIMIT
    )
    read_ratio_threshold = agent_cfg.get(
        "read_ratio_warn", READ_RATIO_WARN
    )

    if session.tool_calls_count >= tool_budget:
        if not session._has_any_edit:
            session._failure_reason = "budget_exhausted_no_edit"
        session.last_response = (
            f"已达到工具调用上限 ({tool_budget})。"
            "请总结已完成的修改。"
        )
        return StepResult.RESPONSE

    schemas = (
        EVOLUTION_TOOL_SCHEMAS
        if session.evolution_mode
        else TOOL_SCHEMAS
    )

    try:
        response = await litellm.acompletion(
            model=config["model"],
            messages=session.messages,
            tools=schemas if schemas else None,
            api_key=config.get("api_key"),
            api_base=config.get("api_base"),
            timeout=LLM_TIMEOUT,
        )
    except Exception as e:
        session.last_error = f"LLM 调用失败: {e}"
        session.errors_count += 1
        return StepResult.ERROR

    choice = response.choices[0]
    usage = getattr(response, "usage", None)
    if usage:
        session.input_tokens += getattr(usage, "prompt_tokens", 0) or 0
        session.output_tokens += (
            getattr(usage, "completion_tokens", 0) or 0
        )

    msg = choice.message

    if hasattr(msg, "tool_calls") and msg.tool_calls:
        session.messages.append(msg.model_dump(exclude_none=True))

        tools_cfg = config.get("tools", {})
        allowed_commands = tools_cfg.get("allowed_commands", [])
        command_timeout = tools_cfg.get("command_timeout", 30)

        for tool_call in msg.tool_calls:
            fn = tool_call.function
            try:
                args = json.loads(fn.arguments) if fn.arguments else {}
            except json.JSONDecodeError:
                args = {}

            args = _rewrite_path_arg(args, session.evolution_mode)

            if session.on_text:
                session.on_text(f"  → {fn.name}({_brief_args(args)})")

            session.tool_calls_count += 1
            session._tool_type_counts[fn.name] += 1

            # --- Track read/edit state ---
            tool_path = args.get("path", "")
            if fn.name == "read_file":
                session._read_files[tool_path] = (
                    session._read_files.get(tool_path, 0) + 1
                )
                session._consecutive_reads_without_edit += 1
            elif fn.name in ("edit_file", "write_file"):
                session._has_any_edit = True
                session._consecutive_reads_without_edit = 0

            # --- Same-file read limit (evolution mode) ---
            if fn.name == "read_file" and session.evolution_mode:
                block_msg = _check_same_file_reads(
                    session, tool_path, limit=same_file_limit
                )
                if block_msg:
                    session.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": block_msg,
                    })
                    session.errors_count += 1
                    session._consecutive_errors += 1
                    continue

            # --- Repeat detection (exact + similar + pattern) ---
            call_sig = f"{fn.name}:{json.dumps(args, sort_keys=True)}"
            call_sig_no_offset = (
                f"{fn.name}:{tool_path}"
                if fn.name == "read_file"
                else call_sig
            )
            session._recent_calls.append(call_sig)
            if len(session._recent_calls) > 10:
                session._recent_calls = session._recent_calls[-10:]

            session._recent_tool_names.append(fn.name)
            if len(session._recent_tool_names) > 10:
                session._recent_tool_names = session._recent_tool_names[-10:]

            is_exact_repeat = session._recent_calls.count(call_sig) >= 3

            recent_same_file = sum(
                1 for c in session._recent_calls[-8:]
                if c.startswith(call_sig_no_offset)
            ) if fn.name == "read_file" else 0
            is_similar_repeat = recent_same_file >= 5

            is_pattern_repeat = (
                len(session._recent_tool_names) >= 5
                and len(set(session._recent_tool_names[-5:])) == 1
                and fn.name in ("bash", "read_file")
            )

            if is_exact_repeat or is_similar_repeat or is_pattern_repeat:
                if is_exact_repeat:
                    reason = "完全相同的调用已执行3次"
                elif is_similar_repeat:
                    reason = f"同一文件 '{tool_path}' 的近似读取已执行5次"
                else:
                    reason = f"连续5次调用 {fn.name}"
                session.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": (
                        f"ERROR: 检测到重复模式（{reason}）。"
                        "请停止重复，直接用 edit_file 修改代码。"
                        "如果你已完成修改，请输出总结。"
                    ),
                })
                session.errors_count += 1
                session._consecutive_errors += 1
                continue

            # --- Budget check ---
            if session.tool_calls_count > tool_budget:
                session.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": (
                        f"ERROR: 工具调用预算已耗尽 ({tool_budget})。"
                        "请立即总结你已完成的修改并结束。"
                    ),
                })
                continue

            result = await dispatch_tool(
                fn.name,
                args,
                workspace=session.workspace,
                allowed_commands=allowed_commands,
                command_timeout=command_timeout,
                evolution_mode=session.evolution_mode,
                budget_used=session.tool_calls_count,
                budget_total=tool_budget,
            )

            is_error = result.startswith("ERROR:")
            if is_error:
                session.errors_count += 1
                session._consecutive_errors += 1
            else:
                session._consecutive_errors = 0

            session.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
            })

            # --- Error circuit breaker ---
            if session._consecutive_errors >= error_threshold:
                session._failure_reason = "consecutive_errors"
                session.messages.append({
                    "role": "user",
                    "content": (
                        f"[系统] 连续 {error_threshold} 次工具调用失败。"
                        "请停止当前方法，总结已完成的修改并结束。"
                    ),
                })
                break

        # --- Post-batch cognitive checks (evolution mode) ---
        if session.evolution_mode:
            warnings: list[str] = []
            w = _check_budget_milestone(session, tool_budget)
            if w:
                warnings.append(w)
            w = _check_read_without_edit(
                session, threshold=read_wo_edit_thresh
            )
            if w:
                warnings.append(w)
            w = _check_final_budget(session, tool_budget)
            if w:
                warnings.append(w)

            read_ratio = (
                session._tool_type_counts.get("read_file", 0)
                / max(session.tool_calls_count, 1)
            )
            if (
                read_ratio > read_ratio_threshold
                and session.tool_calls_count >= 10
                and not session._has_any_edit
            ):
                warnings.append(
                    f"[认知警告] read_file 占比 {read_ratio:.0%}，"
                    "严重偏离正常工作流。请立即 edit_file。"
                )

            if warnings:
                session.messages.append({
                    "role": "user",
                    "content": "\n".join(warnings),
                })

        session.messages = compress_messages(session.messages, config)
        session.turns += 1
        return StepResult.TOOL_CALLS

    content = getattr(msg, "content", "") or ""

    if not content.strip():
        session.last_response = "(LLM 返回空内容)"
        session.turns += 1
        return StepResult.RESPONSE

    session.last_response = content
    session.messages.append({"role": "assistant", "content": content})
    session.turns += 1
    if session.on_text:
        session.on_text(content)
    return StepResult.RESPONSE


async def run(
    task: str,
    *,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
    system_prompt: str | None = None,
    evolution_mode: bool = False,
) -> dict[str, Any]:
    """Execute a single task: create Session -> loop step() -> return result."""
    session = Session(
        config=config,
        workspace=workspace,
        on_text=on_text,
        evolution_mode=evolution_mode,
    )

    sp = system_prompt or load_system_prompt()
    session.messages = [
        {"role": "system", "content": sp},
        {"role": "user", "content": task},
    ]
    _inject_memory(session)

    max_turns = config.get("agent", {}).get("max_turns", 30)

    for _ in range(max_turns):
        result = await step(session)
        if result == StepResult.RESPONSE:
            return session.to_result()
        if result == StepResult.ERROR:
            return session.to_result(abandoned=True)

    session.last_response = f"达到最大轮次 ({max_turns})"
    return session.to_result(abandoned=True)


async def chat(
    *,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
    get_input: Any = None,
    on_evolve: Any = None,
) -> list[dict]:
    """Multi-turn dialogue: Session persists across user exchanges.

    on_evolve receives the hint string extracted from the trigger message.
    """
    session = Session(config=config, workspace=workspace, on_text=on_text)

    session.messages = [{"role": "system", "content": load_system_prompt()}]
    _inject_memory(session)

    max_turns = config.get("agent", {}).get("max_turns", 30)

    while True:
        if get_input:
            user_msg = get_input()
        else:
            try:
                user_msg = input("你：").strip()
            except (EOFError, KeyboardInterrupt):
                user_msg = None

        if not user_msg or user_msg.lower() in ("quit", "exit", "bye"):
            break

        is_trigger, hint = _parse_evolve_trigger(user_msg)
        if on_evolve and is_trigger:
            try:
                await on_evolve(hint)
            except Exception as e:
                if session.on_text:
                    session.on_text(f"[进化异常: {e}]")
            continue

        session.messages.append({"role": "user", "content": user_msg})

        for _ in range(max_turns):
            try:
                result = await step(session)
            except Exception as e:
                if session.on_text:
                    session.on_text(f"[异常: {e}]")
                break
            if result in (StepResult.RESPONSE, StepResult.ERROR):
                break

    return session.messages


def _parse_evolve_trigger(text: str) -> tuple[bool, str]:
    """Parse evolution trigger. Returns (is_trigger, hint).

    "进化 优化压缩" -> (True, "优化压缩")
    "evolve" -> (True, "")
    "我的进化论" -> (False, "")
    """
    text = text.strip()
    for prefix in ("进化 ", "evolve ", "自我进化 ", "self-evolve "):
        if text.lower().startswith(prefix):
            return True, text[len(prefix):].strip()
    for exact in ("进化", "evolve", "自我进化", "self-evolve"):
        if text.lower() == exact:
            return True, ""
    return False, ""


def _inject_memory(session: Session) -> None:
    """Inject cross-dialogue memory into the system prompt if available.

    v2.99: Limits injected memory to ~2000 tokens to prevent context bloat.
    """
    try:
        from pano.genome.memory import load_recent

        snippets = load_recent()
    except Exception:
        return

    if not snippets:
        return

    memory_text = "\n\n## 跨对话记忆\n\n"
    char_budget = 3000
    used = 0
    for m in snippets:
        line = f"- [{m.get('source', '?')}] {m.get('content', '')}\n"
        if used + len(line) > char_budget:
            memory_text += f"... (还有 {len(snippets) - snippets.index(m)} 条记忆未显示)\n"
            break
        memory_text += line
        used += len(line)

    if session.messages and session.messages[0]["role"] == "system":
        session.messages[0]["content"] += memory_text


def _brief_args(args: dict) -> str:
    """Short representation of tool args for display."""
    parts = []
    for k, v in args.items():
        s = str(v)
        if len(s) > 60:
            s = s[:57] + "..."
        parts.append(f"{k}={s!r}")
    return ", ".join(parts)
