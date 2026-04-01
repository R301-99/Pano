"""Agent loop — step/Session layered architecture for task execution and dialogue.

v2.98: Major hardening —
  - tool_budget: hard limit on total tool calls per run
  - evolution_mode: restricted tool set (no bash/web_search)
  - pattern-based repeat detection (not just identical calls)
  - consecutive error circuit breaker
  - auto path rewriting for src/pano/ prefix
  - session metrics (tool_calls_count, errors_count, elapsed_time)
  - tool output truncation via dispatch layer
"""

from __future__ import annotations

import json
import time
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
        }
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


async def step(session: Session) -> StepResult:
    """Atomic operation: one LLM call -> dispatch tool_calls or return text."""
    config = session.config
    tool_budget = config.get("agent", {}).get(
        "tool_budget", DEFAULT_TOOL_BUDGET
    )
    error_threshold = config.get("agent", {}).get(
        "error_threshold", DEFAULT_ERROR_THRESHOLD
    )

    if session.tool_calls_count >= tool_budget:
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

            # --- Repeat detection (exact + pattern) ---
            call_sig = f"{fn.name}:{json.dumps(args, sort_keys=True)}"
            session._recent_calls.append(call_sig)
            if len(session._recent_calls) > 8:
                session._recent_calls = session._recent_calls[-8:]

            session._recent_tool_names.append(fn.name)
            if len(session._recent_tool_names) > 8:
                session._recent_tool_names = session._recent_tool_names[-8:]

            is_exact_repeat = session._recent_calls.count(call_sig) >= 3
            is_pattern_repeat = (
                len(session._recent_tool_names) >= 5
                and len(set(session._recent_tool_names[-5:])) == 1
                and session._recent_tool_names[-1] == "bash"
            )

            if is_exact_repeat or is_pattern_repeat:
                reason = (
                    "完全相同的调用已执行3次"
                    if is_exact_repeat
                    else f"连续5次调用 {fn.name}"
                )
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
                session.messages.append({
                    "role": "user",
                    "content": (
                        f"[系统] 连续 {error_threshold} 次工具调用失败。"
                        "请停止当前方法，总结已完成的修改并结束。"
                    ),
                })
                break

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
    """Inject cross-dialogue memory into the system prompt if available."""
    try:
        from pano.genome.memory import load_recent

        snippets = load_recent()
    except Exception:
        return

    if not snippets:
        return

    memory_text = "\n\n## 跨对话记忆\n\n"
    for m in snippets:
        memory_text += f"- [{m.get('source', '?')}] {m.get('content', '')}\n"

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
