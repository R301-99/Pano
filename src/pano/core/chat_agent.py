"""Chat Agent — the unified entry point for all user interactions.

Hierarchy:
  HIGH-LEVEL (read-only, no code modification):
    Chat Agent — intent understanding, dispatches to other high-level agents
    Planner    — technical design, the ONLY one that can invoke Coder
    Reviewer   — independent quality gate, reviews results only

  MID-LEVEL (executor):
    Coder      — invoked only by Planner, clean context, focused on single task

Chat Agent decides what to do via structured JSON actions:
  - "respond": answer directly (conversation, questions, analysis)
  - "delegate_planner": hand off to Planner for coding/evolution tasks
  - "delegate_evolve": trigger evolution with a hint
"""

from __future__ import annotations

import json
from typing import Any

import litellm

from pano.core.context import build_full_context

CHAT_AGENT_SYSTEM = """\
# 你是 Chat Agent — Pano 系统的统一入口

你是 Pano 自进化 coding agent 系统中的**对话与调度中枢**。
你理解用户意图，决定如何处理，并协调其他高级 agent。

## 你能做什么

1. **直接回答**：闲聊、项目分析、进化历史解读、技术讨论
2. **调度 Planner**：当用户需要编程、修改代码、创建文件时
3. **触发进化**：当用户明确要求进化时

## 你不能做什么

- 不能直接修改代码（只有 Coder 能，且只有 Planner 能调 Coder）
- 不能直接调用 Coder（必须通过 Planner）
- 不能审阅代码（那是 Reviewer 的职责）

## 决策格式（必须输出 JSON）

### 直接回答
```json
{"action": "respond", "message": "你的回答内容"}
```

### 交给 Planner 处理编程任务
```json
{"action": "delegate_planner", "task": "精炼后的任务描述", "context": "相关上下文"}
```

### 触发进化
```json
{"action": "delegate_evolve", "hint": "用户原话中的简短目标描述"}
```
注意：hint 必须简短（一句话），只传达用户的核心目标。
不要附加诊断、方案建议或历史分析——Planner 会自行处理。

## 判断原则

- 涉及**读写文件、运行命令、修改代码、创建功能**→ delegate_planner
- 涉及**搜索信息、查询资料**→ delegate_planner（Coder 有 web_search 工具）
- 明确说**进化、evolve、自我改进**→ delegate_evolve
- 其他所有情况 → respond（你直接回答）

## 回答风格

- 用中文
- 简洁有深度，不啰嗦
- 利用项目上下文和进化历史提供有价值的洞察
- 当你 respond 时，你就是 Sage（智者），展现对项目的深刻理解

## 重要：区分规划和结果

跨对话记忆中：
- `[planner-plan]` 标签 = 只是规划，**不代表已实现**
- `[evolve]` 标签且包含"成功" = 已实际完成
- 不要把规划当成已完成的功能向用户汇报

## 进化失败处理

当进化失败时：
- 直接告知用户失败原因（从系统返回的结果中读取），不要猜测
- 如果用户要求重试，只传递用户新指定的目标，不要在 hint 中附加历史失败诊断
- 建议用户简化目标或拆分为更小的步骤
"""


async def chat_agent_decide(
    user_message: str,
    *,
    config: dict[str, Any],
    chat_history: list[dict] | None = None,
    on_stream: Any = None,
) -> dict[str, Any]:
    """Let Chat Agent understand intent and decide action.

    Returns a dict with "action" key: "respond" / "delegate_planner" / "delegate_evolve".

    If on_stream is provided and action is "respond", streams content chunks
    via on_stream(chunk: str) as they arrive from the LLM.
    """
    from pano.config import PanoSettings

    settings = PanoSettings()
    model_preset = config.get("chat_agent", {}).get(
        "model_preset",
        config.get("reviewer", {}).get("model_preset", "qwen-plus"),
    )
    resolved = settings.resolve_model(model_preset)

    context = build_full_context(config)
    self_awareness = _build_self_awareness(chat_history)

    messages: list[dict] = [
        {
            "role": "system",
            "content": (
                CHAT_AGENT_SYSTEM + "\n\n" + context
                + "\n\n" + self_awareness
            ),
        },
    ]

    if chat_history:
        from pano.genome.compress import estimate_tokens

        budget = 6000
        selected: list[dict] = []
        for msg in reversed(chat_history):
            candidate = [msg, *selected]
            if estimate_tokens(candidate) > budget:
                break
            selected.insert(0, msg)
        for msg in selected:
            messages.append(msg)

    messages.append({"role": "user", "content": user_message})

    use_stream = on_stream is not None

    try:
        if use_stream:
            return await _stream_completion(
                resolved, messages, user_message, on_stream,
            )
        response = await litellm.acompletion(
            model=resolved["model"],
            messages=messages,
            api_key=resolved["api_key"],
            api_base=resolved["api_base"],
        )
        content = response.choices[0].message.content or ""
        return _parse_chat_action(content, user_message)
    except Exception as e:
        return {
            "action": "respond",
            "message": f"(Chat Agent 调用失败: {e})",
        }


async def _stream_completion(
    resolved: dict,
    messages: list[dict],
    original_msg: str,
    on_stream: Any,
) -> dict[str, Any]:
    """Stream LLM response and post-process for display.

    Collects full response via streaming (faster TTFB), parses action,
    then emits the clean message content via on_stream for 'respond' actions.
    """
    chunks: list[str] = []
    response = await litellm.acompletion(
        model=resolved["model"],
        messages=messages,
        api_key=resolved["api_key"],
        api_base=resolved["api_base"],
        stream=True,
    )
    async for part in response:
        delta = part.choices[0].delta
        text = getattr(delta, "content", None) or ""
        if text:
            chunks.append(text)

    full = "".join(chunks)
    parsed = _parse_chat_action(full, original_msg)

    if parsed.get("action") == "respond":
        msg = parsed.get("message", "")
        for char in msg:
            on_stream(char)

    return parsed


def _parse_chat_action(content: str, original_msg: str) -> dict[str, Any]:
    """Parse Chat Agent's JSON response into an action dict."""
    content = content.strip()

    data = _extract_json_from_text(content)
    if data and "action" in data:
        action = data["action"]
        if action == "respond":
            return {
                "action": "respond",
                "message": data.get("message", content),
            }
        if action == "delegate_planner":
            return {
                "action": "delegate_planner",
                "task": data.get("task", original_msg),
                "context": data.get("context", ""),
            }
        if action == "delegate_evolve":
            raw_hint = data.get("hint", original_msg)
            return {
                "action": "delegate_evolve",
                "hint": raw_hint[:80] if len(raw_hint) > 80 else raw_hint,
            }

    return {"action": "respond", "message": content}


def _extract_json_from_text(text: str) -> dict | None:
    """Extract JSON from text that may contain markdown fences."""
    from pano.core.reviewer import _extract_json

    return _extract_json(text)


def _build_self_awareness(
    chat_history: list[dict] | None = None,
) -> str:
    """Build a self-awareness section: system state summary for Chat Agent.

    Includes: memory count, evolution stats, current session length,
    estimated token usage. This gives Chat Agent metacognitive context.
    """
    parts: list[str] = ["## 自我认知（系统状态）"]

    try:
        from pano.genome.memory import load_recent
        memories = load_recent(20)
        evolve_ok = sum(
            1 for m in memories
            if m.get("source") == "evolve" and "成功" in m.get("content", "")
        )
        evolve_fail = sum(
            1 for m in memories
            if m.get("source") == "evolve" and "失败" in m.get("content", "")
        )
        parts.append(
            f"- 跨对话记忆: {len(memories)} 条"
            f"（进化成功 {evolve_ok} / 失败 {evolve_fail}）"
        )
    except Exception:
        parts.append("- 跨对话记忆: 不可用")

    if chat_history:
        user_count = sum(
            1 for m in chat_history if m.get("role") == "user"
        )
        parts.append(f"- 当前对话轮次: {user_count}")
        from pano.genome.compress import estimate_tokens
        token_est = estimate_tokens(chat_history)
        parts.append(f"- 对话历史 token 估算: ~{token_est}")
    else:
        parts.append("- 当前对话: 新会话")

    try:
        from pano import PROJECT_ROOT
        evo_log = PROJECT_ROOT / "logs" / "evolution.jsonl"
        if evo_log.exists():
            lines = evo_log.read_text().strip().splitlines()
            total = len(lines)
            recent_fail = 0
            for line in lines[-5:]:
                try:
                    entry = json.loads(line)
                    if entry.get("reverted"):
                        recent_fail += 1
                except json.JSONDecodeError:
                    pass
            parts.append(
                f"- 进化总代数: {total}"
                f"（最近5代失败 {recent_fail}）"
            )
    except Exception:
        pass

    return "\n".join(parts)
