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
{"action": "delegate_evolve", "hint": "进化方向提示"}
```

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

## 进化失败诊断

当进化失败时，检查 `自我认知` 部分的系统状态：
- 如果记忆中多次出现"Coder未执行edit"→ 建议用户简化任务或拆分步骤
- 如果失败原因是"budget_exhausted_no_edit"→ Coder 陷入了读取循环
- 如果失败原因是"consecutive_errors"→ Coder 遇到了工具使用错误
- 主动向用户解释失败原因并建议改进方向
"""


async def chat_agent_decide(
    user_message: str,
    *,
    config: dict[str, Any],
    chat_history: list[dict] | None = None,
) -> dict[str, Any]:
    """Let Chat Agent understand intent and decide action.

    Returns a dict with "action" key: "respond" / "delegate_planner" / "delegate_evolve".
    """
    from pano.config import PanoSettings

    settings = PanoSettings()
    reviewer_cfg = config.get("reviewer", {})
    model_preset = reviewer_cfg.get("model_preset", "qwen-plus")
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

    try:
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
            return {
                "action": "delegate_evolve",
                "hint": data.get("hint", original_msg),
            }

    return {"action": "respond", "message": content}


def _extract_json_from_text(text: str) -> dict | None:
    """Extract JSON from text that may contain markdown fences."""
    import re

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    m = re.search(r"```(?:json)?\s*\n(.*?)\n\s*```", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group(1).strip())
        except json.JSONDecodeError:
            pass

    start = text.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start : i + 1])
                    except json.JSONDecodeError:
                        break
    return None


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
        from pathlib import Path
        evo_log = (
            Path(__file__).parent.parent.parent.parent
            / "logs" / "evolution.jsonl"
        )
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
