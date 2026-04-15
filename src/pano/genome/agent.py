"""Agent loop — step/run/chat core execution logic.

v3.0: Refactored from 591-line monolith into three modules:
  - session.py: Session state + StepResult + helpers
  - guardrails.py: Eight cognitive detection mechanisms
  - agent.py (this file): Pure loop logic — step(), run(), chat()
"""

from __future__ import annotations

import json
from typing import Any

import litellm

from pano.core.events import bus_emit
from pano.genome.compress import compress_messages
from pano.genome.guardrails import (
    DEFAULT_TOOL_BUDGET,
    check_list_dir_abuse,
    check_repeat_pattern,
    check_same_file_reads,
    collect_post_batch_warnings,
    track_tool_call,
)
from pano.genome.prompts import load_system_prompt
from pano.genome.session import (
    Session,
    StepResult,
    brief_args,
    inject_memory,
    parse_evolve_trigger,
    rewrite_path_arg,
)
from pano.genome.tools import (
    EVOLUTION_TOOL_SCHEMAS,
    TOOL_SCHEMAS,
    dispatch_tool,
)

DEFAULT_ERROR_THRESHOLD = 5
LLM_TIMEOUT = 120

__all__ = [
    "Session",
    "StepResult",
    "step",
    "run",
    "chat",
    "parse_evolve_trigger",
    "rewrite_path_arg",
    "inject_memory",
    "brief_args",
]


async def step(session: Session) -> StepResult:
    """Atomic operation: one LLM call -> dispatch tool_calls or return text."""
    config = session.config
    agent_cfg = config.get("agent", {})
    tool_budget = agent_cfg.get("tool_budget", DEFAULT_TOOL_BUDGET)
    budget_max = agent_cfg.get("tool_budget_max", tool_budget * 2)
    error_threshold = agent_cfg.get("error_threshold", DEFAULT_ERROR_THRESHOLD)
    same_file_limit = agent_cfg.get("same_file_read_limit", 3)
    read_wo_edit_thresh = agent_cfg.get("read_without_edit_threshold", 8)
    read_ratio_threshold = agent_cfg.get("read_ratio_warn", 0.70)

    extend_threshold = int(tool_budget * 0.75)
    if (
        session.evolution_mode
        and not session._budget_extended
        and session._has_any_edit
        and session.tool_calls_count >= extend_threshold
        and tool_budget < budget_max
    ):
        extension = min(20, budget_max - tool_budget)
        agent_cfg["tool_budget"] = tool_budget + extension
        tool_budget = agent_cfg["tool_budget"]
        session._budget_extended = True
        if session.on_text:
            session.on_text(
                f"  [budget] 检测到活跃工作，预算扩展 +{extension}"
                f" → {tool_budget}"
            )

    budget_step = agent_cfg.get("budget_extend_step", 30)

    if session.tool_calls_count >= tool_budget:
        extend = await session.confirm_with_count(
            f"工具预算已用完 ({session.tool_calls_count}/{tool_budget})，"
            f"追加多少次？(默认{budget_step}, 0=停止)",
            default=budget_step,
        )
        if extend and extend > 0:
            new_budget = min(tool_budget + extend, budget_max)
            agent_cfg["tool_budget"] = new_budget
            tool_budget = new_budget
            if session.on_text:
                session.on_text(f"  [budget] 追加 +{extend} → {tool_budget}")
        else:
            if not session._has_any_edit:
                session._failure_reason = "budget_exhausted_no_edit"
            session.last_response = (
                f"已达到工具调用上限 ({tool_budget})。请总结已完成的修改。"
            )
            return StepResult.RESPONSE

    schemas = EVOLUTION_TOOL_SCHEMAS if session.evolution_mode else TOOL_SCHEMAS

    llm_t0 = __import__("time").monotonic()
    bus_emit("llm_call_start", {
        "model": config["model"],
        "message_count": len(session.messages),
        "turn": session.turns,
    }, agent="coder" if session.evolution_mode else "agent")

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
        bus_emit("llm_call_error", {"error": str(e)})
        return StepResult.ERROR

    llm_latency = round((__import__("time").monotonic() - llm_t0) * 1000)
    choice = response.choices[0]
    usage = getattr(response, "usage", None)
    prompt_tok = 0
    comp_tok = 0
    if usage:
        prompt_tok = getattr(usage, "prompt_tokens", 0) or 0
        comp_tok = getattr(usage, "completion_tokens", 0) or 0
        session.input_tokens += prompt_tok
        session.output_tokens += comp_tok

    bus_emit("llm_call_end", {
        "model": config["model"],
        "latency_ms": llm_latency,
        "prompt_tokens": prompt_tok,
        "completion_tokens": comp_tok,
    })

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

            args = rewrite_path_arg(args, session.evolution_mode)

            if session.on_text:
                session.on_text(f"  → {fn.name}({brief_args(args)})")

            tool_path = args.get("path", "")
            track_tool_call(session, fn.name, tool_path)

            read_limit_step = agent_cfg.get("read_limit_extend_step", 15)

            if fn.name == "read_file" and session.evolution_mode:
                block_msg = check_same_file_reads(
                    session, tool_path, limit=same_file_limit
                )
                if block_msg:
                    extra = await session.confirm_with_count(
                        f"文件 '{tool_path}' 已读取 "
                        f"{session._read_files.get(tool_path, 0)} 次，"
                        f"追加多少次读取额度？(默认{read_limit_step}, 0=阻止)",
                        default=read_limit_step,
                    )
                    if extra and extra > 0:
                        same_file_limit += extra
                        agent_cfg["same_file_read_limit"] = same_file_limit
                    else:
                        session.messages.append({
                            "role": "tool",
                            "tool_call_id": tool_call.id,
                            "content": block_msg,
                        })
                        session.errors_count += 1
                        session._consecutive_errors += 1
                        continue

            if fn.name == "list_dir":
                listdir_msg = check_list_dir_abuse(
                    session, tool_path, limit=3,
                )
                if listdir_msg:
                    session.messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": listdir_msg,
                    })
                    session.errors_count += 1
                    session._consecutive_errors += 1
                    continue

            # Repeat detection
            repeat_msg = check_repeat_pattern(session, fn.name, args, tool_path)
            if repeat_msg:
                session.messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": repeat_msg,
                })
                session.errors_count += 1
                session._consecutive_errors += 1
                continue

            # Budget exhaustion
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

            tool_t0 = __import__("time").monotonic()
            bus_emit("tool_call", {
                "name": fn.name,
                "args": {k: (v[:80] if isinstance(v, str) and len(v) > 80 else v)
                         for k, v in args.items()},
                "call_index": session.tool_calls_count,
                "budget": tool_budget,
            }, agent="coder" if session.evolution_mode else "agent")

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

            tool_dur = round((__import__("time").monotonic() - tool_t0) * 1000)
            is_error = result.startswith("ERROR:")

            bus_emit("tool_result", {
                "name": fn.name,
                "success": not is_error,
                "duration_ms": tool_dur,
                "result_preview": result[:200],
            }, agent="coder" if session.evolution_mode else "agent")

            if is_error:
                session.errors_count += 1
                session._consecutive_errors += 1
                if fn.name == "edit_file" and tool_path:
                    prev = session._read_files.get(tool_path, 0)
                    if prev > 0:
                        session._read_files[tool_path] = max(prev - 2, 0)
            else:
                session._consecutive_errors = 0

            session.messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": result,
            })

            # Error circuit breaker — soft limit with confirm
            if session._consecutive_errors >= error_threshold:
                bus_emit("guardrail", {
                    "type": "consecutive_errors",
                    "count": session._consecutive_errors,
                })
                keep_going = await session.confirm(
                    f"连续 {session._consecutive_errors} 次工具调用失败，"
                    "是否继续尝试？",
                    default=False,
                )
                if keep_going:
                    session._consecutive_errors = 0
                else:
                    session._failure_reason = "consecutive_errors"
                    session.messages.append({
                        "role": "user",
                        "content": (
                            f"[系统] 连续 {error_threshold} 次工具调用失败。"
                            "请停止当前方法，总结已完成的修改并结束。"
                        ),
                    })
                    break

        # Post-batch cognitive checks (evolution mode)
        if session.evolution_mode:
            warnings = collect_post_batch_warnings(
                session,
                tool_budget,
                read_wo_edit_thresh=read_wo_edit_thresh,
                read_ratio_threshold=read_ratio_threshold,
            )
            if warnings:
                bus_emit("guardrail", {
                    "type": "cognitive_warnings",
                    "warnings": warnings,
                })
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
    confirm_callback: Any = None,
) -> dict[str, Any]:
    """Execute a single task: create Session -> loop step() -> return result."""
    session = Session(
        config=config,
        workspace=workspace,
        on_text=on_text,
        confirm_callback=confirm_callback,
        evolution_mode=evolution_mode,
    )

    sp = system_prompt or load_system_prompt()
    session.messages = [
        {"role": "system", "content": sp},
        {"role": "user", "content": task},
    ]
    inject_memory(session)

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
    """Multi-turn dialogue: Session persists across user exchanges."""
    session = Session(config=config, workspace=workspace, on_text=on_text)

    session.messages = [{"role": "system", "content": load_system_prompt()}]
    inject_memory(session)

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

        is_trigger, hint = parse_evolve_trigger(user_msg)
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
