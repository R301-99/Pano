"""Agent loop — the core async while loop that drives task execution."""

from __future__ import annotations

import json
from typing import Any

import litellm

from pano.genome.compress import compress_messages
from pano.genome.prompts import load_system_prompt
from pano.genome.tools import TOOL_SCHEMAS, dispatch_tool


async def run(
    task: str,
    *,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
) -> dict[str, Any]:
    """Execute a task using the agent loop.

    Args:
        task: The task description.
        config: Merged config dict (settings + genome config).
        workspace: Absolute path to the working directory.
        on_text: Optional callback(text: str) for streaming text to the user.

    Returns:
        A dict with output, turns, token counts, and status.
    """
    system_prompt = load_system_prompt()
    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": task},
    ]

    agent_cfg = config.get("agent", {})
    tools_cfg = config.get("tools", {})
    max_turns = agent_cfg.get("max_turns", 30)
    allowed_commands = tools_cfg.get("allowed_commands", [])
    command_timeout = tools_cfg.get("command_timeout", 30)

    total_input_tokens = 0
    total_output_tokens = 0

    for turn in range(max_turns):
        try:
            response = await litellm.acompletion(
                model=config["model"],
                messages=messages,
                tools=TOOL_SCHEMAS if TOOL_SCHEMAS else None,
                api_key=config.get("api_key"),
                api_base=config.get("api_base"),
            )
        except Exception as e:
            return {
                "output": f"LLM 调用失败: {e}",
                "turns": turn + 1,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "abandoned": True,
                "error": str(e),
            }

        choice = response.choices[0]
        usage = getattr(response, "usage", None)
        if usage:
            total_input_tokens += getattr(usage, "prompt_tokens", 0) or 0
            total_output_tokens += getattr(usage, "completion_tokens", 0) or 0

        msg = choice.message

        if hasattr(msg, "tool_calls") and msg.tool_calls:
            messages.append(msg.model_dump(exclude_none=True))

            for tool_call in msg.tool_calls:
                fn = tool_call.function
                try:
                    args = json.loads(fn.arguments) if fn.arguments else {}
                except json.JSONDecodeError:
                    args = {}

                if on_text:
                    on_text(f"  → {fn.name}({_brief_args(args)})")

                result = await dispatch_tool(
                    fn.name,
                    args,
                    workspace=workspace,
                    allowed_commands=allowed_commands,
                    command_timeout=command_timeout,
                )

                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result,
                })
        else:
            content = getattr(msg, "content", "") or ""
            if on_text:
                on_text(content)
            return {
                "output": content,
                "turns": turn + 1,
                "input_tokens": total_input_tokens,
                "output_tokens": total_output_tokens,
                "abandoned": False,
            }

        messages = compress_messages(messages, config)

    return {
        "output": f"达到最大轮次 ({max_turns})",
        "turns": max_turns,
        "input_tokens": total_input_tokens,
        "output_tokens": total_output_tokens,
        "abandoned": True,
    }


def _brief_args(args: dict) -> str:
    """Short representation of tool args for display."""
    parts = []
    for k, v in args.items():
        s = str(v)
        if len(s) > 60:
            s = s[:57] + "..."
        parts.append(f"{k}={s!r}")
    return ", ".join(parts)


async def chat_loop(
    *,
    config: dict[str, Any],
    workspace: str,
    on_text: Any = None,
    on_user_input: callable | None = None,
) -> list[dict]:
    """Interactive multi-turn conversation loop.

    This enables true dialogue mode where the user can continuously
    provide new inputs and continue the conversation.

    Args:
        config: Merged config dict (settings + genome config).
        workspace: Absolute path to the working directory.
        on_text: Optional callback(text: str) for streaming text to the user.
        on_user_input: Optional callback(prompt: str) -> str for custom input handling.

    Returns:
        List of all message history dicts.
    """
    from pano.genome.prompts import load_system_prompt

    system_prompt = load_system_prompt()
    messages: list[dict] = [
        {"role": "system", "content": system_prompt},
    ]

    agent_cfg = config.get("agent", {})
    tools_cfg = config.get("tools", {})
    max_turns_per_session = agent_cfg.get("max_turns", 30)
    allowed_commands = tools_cfg.get("allowed_commands", [])
    command_timeout = tools_cfg.get("command_timeout", 30)

    session_history: list[dict] = []
    total_turns = 0

    print("\n🤖 Pano 对话模式启动 (输入 'quit' 退出)\n")

    while True:
        # Get user input
        if on_user_input:
            user_message = on_user_input("你：")
        else:
            try:
                user_message = input("你：").strip()
            except EOFError:
                break

        if not user_message or user_message.lower() in ("quit", "exit", "bye"):
            print("\n👋 对话结束。\n")
            break

        # Add user message to history
        messages.append({"role": "user", "content": user_message})
        session_history.append(messages[-1])
        total_turns += 1

        # Process within max turns limit
        for turn in range(max_turns_per_session):
            try:
                response = await litellm.acompletion(
                    model=config["model"],
                    messages=messages,
                    tools=TOOL_SCHEMAS if TOOL_SCHEMAS else None,
                    api_key=config.get("api_key"),
                    api_base=config.get("api_base"),
                )
            except Exception as e:
                error_msg = f"LLM 调用失败：{e}"
                if on_text:
                    on_text(error_msg)
                messages.append({"role": "assistant", "content": error_msg})
                session_history.append(messages[-1])
                break

            choice = response.choices[0]
            usage = getattr(response, "usage", None)
            if usage:
                print(f"\n💰 Tokens: {getattr(usage, 'prompt_tokens', 0)}→{getattr(usage, 'completion_tokens', 0)}")

            msg = choice.message

            if hasattr(msg, "tool_calls") and msg.tool_calls:
                messages.append(msg.model_dump(exclude_none=True))

                for tool_call in msg.tool_calls:
                    fn = tool_call.function
                    try:
                        args = json.loads(fn.arguments) if fn.arguments else {}
                    except json.JSONDecodeError:
                        args = {}

                    if on_text:
                        on_text(f"  → {fn.name}({_brief_args(args)})")

                    result = await dispatch_tool(
                        fn.name,
                        args,
                        workspace=workspace,
                        allowed_commands=allowed_commands,
                        command_timeout=command_timeout,
                    )

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    })
            else:
                content = getattr(msg, "content", "") or ""
                if on_text:
                    on_text(content)
                else:
                    print(f"\nPano:{'' if '\n' in content else ' '}{'\n' if '\n' in content else ''}{content}")

                messages.append({"role": "assistant", "content": content})
                session_history.append(messages[-1])
                break

            messages = compress_messages(messages, config)

        # Check if session reached max turns
        if len([m for m in messages if m["role"] == "assistant"]) >= max_turns_per_session:
            print(f"\n⚠️ 已达到本轮最大轮次 ({max_turns_per_session})，请开始新对话或继续...\n")

    return session_history
