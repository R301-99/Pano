"""Agent loop — step/Session layered architecture for task execution and dialogue."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any

import litellm

from pano.genome.compress import compress_messages
from pano.genome.prompts import load_system_prompt
from pano.genome.tools import TOOL_SCHEMAS, dispatch_tool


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
    _recent_calls: list[str] = field(default_factory=list)

    def to_result(self, *, abandoned: bool = False) -> dict[str, Any]:
        """Serialize session state to the standard result dict."""
        d: dict[str, Any] = {
            "output": self.last_response or self.last_error,
            "turns": self.turns,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "abandoned": abandoned,
        }
        if abandoned and self.last_error:
            d["error"] = self.last_error
        return d


async def step(session: Session) -> StepResult:
    """Atomic operation: one LLM call -> dispatch tool_calls or return text."""
    config = session.config

    try:
        response = await litellm.acompletion(
            model=config["model"],
            messages=session.messages,
            tools=TOOL_SCHEMAS if TOOL_SCHEMAS else None,
            api_key=config.get("api_key"),
            api_base=config.get("api_base"),
        )
    except Exception as e:
        session.last_error = f"LLM 调用失败: {e}"
        return StepResult.ERROR

    choice = response.choices[0]
    usage = getattr(response, "usage", None)
    if usage:
        session.input_tokens += getattr(usage, "prompt_tokens", 0) or 0
        session.output_tokens += getattr(usage, "completion_tokens", 0) or 0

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

            if session.on_text:
                session.on_text(f"  → {fn.name}({_brief_args(args)})")

            call_sig = f"{fn.name}:{json.dumps(args, sort_keys=True)}"
            session._recent_calls.append(call_sig)
            if len(session._recent_calls) > 5:
                session._recent_calls = session._recent_calls[-5:]

            if session._recent_calls.count(call_sig) >= 3:
                session.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": (
                        "ERROR: 检测到重复调用（相同命令已执行3次）。"
                        "请停止重复，直接用 edit_file 修改代码。"
                    ),
                })
                continue

            result = await dispatch_tool(
                fn.name,
                args,
                workspace=session.workspace,
                allowed_commands=allowed_commands,
                command_timeout=command_timeout,
            )

            session.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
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
) -> dict[str, Any]:
    """Execute a single task: create Session -> loop step() -> return result."""
    session = Session(config=config, workspace=workspace, on_text=on_text)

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
