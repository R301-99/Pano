"""上下文压缩模块 — 三层渐进式策略 + Scratchpad 保护。

第一层：prune（修剪旧工具输出）— 零 LLM 成本
第二层：compact（LLM 摘要早期历史）— 1 次 LLM 调用
第三层：truncate（硬截断）— 最后防线

Scratchpad（工作记忆区）在所有压缩层中受到保护，不会被修剪或截断。

通过 PydanticAI 的 history_processors 机制集成到 Agent Loop。
Token 估算方案（B-006 落地）：使用 ctx.usage.total_tokens 累计值。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolReturnPart,
    UserPromptPart,
)

from macs_sdk.prompts import SCRATCHPAD_MARKER

logger = logging.getLogger(__name__)


class CompactionConfig(BaseModel):
    """压缩配置（Pydantic Model，可序列化）。"""

    context_window: int = 32000
    threshold_prune: float = 0.75
    threshold_compact: float = 0.90
    threshold_truncate: float = 0.95
    keep_last_n_full: int = 3
    prune_to_lines: int = 5


@dataclass
class CompactionEvent:
    """压缩事件记录。"""

    layer: str
    tokens_before: int
    tokens_after: int
    messages_before: int
    messages_after: int


@dataclass
class CompactionState:
    """跨调用的压缩状态。"""

    events: list[CompactionEvent] = field(default_factory=list)
    total_prunes: int = 0
    total_compacts: int = 0
    total_truncates: int = 0


def _message_has_scratchpad(msg: ModelMessage) -> bool:
    """检测消息是否包含 Scratchpad 标记。"""
    for part in msg.parts:
        text = ""
        if isinstance(part, (TextPart, UserPromptPart)):
            text = part.content
        elif isinstance(part, ToolReturnPart):
            text = str(part.content)
        if SCRATCHPAD_MARKER in text:
            return True
    return False


def extract_scratchpad(messages: list[ModelMessage]) -> str:
    """从消息历史中提取最新的 Scratchpad 内容。

    从后往前搜索，返回第一个包含 [WORKING MEMORY] 标记的完整块。
    """
    for msg in reversed(messages):
        if not isinstance(msg, ModelResponse):
            continue
        for part in msg.parts:
            if isinstance(part, TextPart) and SCRATCHPAD_MARKER in part.content:
                text = part.content
                idx = text.find(SCRATCHPAD_MARKER)
                if idx >= 0:
                    return text[idx:].strip()
    return ""


def estimate_tokens(messages: list[ModelMessage]) -> int:
    """粗略估算消息列表的 token 数。

    使用 1 token ≈ 1.5 个字符的经验公式（中英文混合场景偏保守）。
    比引入 tiktoken 依赖更轻量，精度足够触发压缩决策。
    """
    total_chars = 0
    for msg in messages:
        for part in msg.parts:
            if isinstance(part, (TextPart, UserPromptPart)):
                total_chars += len(part.content)
            elif isinstance(part, ToolReturnPart):
                total_chars += len(str(part.content))
            elif hasattr(part, "args"):
                total_chars += len(str(getattr(part, "args", "")))
    return int(total_chars / 1.5)


def prune_tool_outputs(
    messages: list[ModelMessage],
    *,
    keep_last_n: int = 3,
    prune_to_lines: int = 5,
) -> list[ModelMessage]:
    """第一层：修剪旧的工具输出。

    保留最近 keep_last_n 个 ModelRequest（含工具返回）的完整输出。
    更早的 ToolReturnPart 截断为前 prune_to_lines 行 + 截断提示。
    包含 Scratchpad 标记的消息不受影响。
    """
    request_indices = [
        i for i, msg in enumerate(messages)
        if isinstance(msg, ModelRequest)
        and any(isinstance(p, ToolReturnPart) for p in msg.parts)
    ]

    if len(request_indices) <= keep_last_n:
        return messages

    cutoff_idx = request_indices[-keep_last_n]
    result: list[ModelMessage] = []

    for i, msg in enumerate(messages):
        if i >= cutoff_idx or not isinstance(msg, ModelRequest):
            result.append(msg)
            continue

        if _message_has_scratchpad(msg):
            result.append(msg)
            continue

        has_tool_return = any(isinstance(p, ToolReturnPart) for p in msg.parts)
        if not has_tool_return:
            result.append(msg)
            continue

        new_parts = []
        for part in msg.parts:
            if isinstance(part, ToolReturnPart):
                content = str(part.content)
                lines = content.splitlines()
                if len(lines) > prune_to_lines:
                    truncated = "\n".join(lines[:prune_to_lines])
                    truncated += f"\n...(已截断，共 {len(lines)} 行)"
                    new_parts.append(ToolReturnPart(
                        tool_name=part.tool_name,
                        content=truncated,
                        tool_call_id=part.tool_call_id,
                        timestamp=part.timestamp,
                    ))
                else:
                    new_parts.append(part)
            else:
                new_parts.append(part)

        result.append(ModelRequest(parts=new_parts, instructions=msg.instructions))

    return result


def _safe_split_index(messages: list[ModelMessage], desired_tail_count: int) -> int:
    """找到安全的分割点，保证 tool_call/tool_return 配对完整。

    如果 tail 首条是 ModelRequest(ToolReturnPart)，向前扩展 tail
    直到包含对应的 ModelResponse(ToolCallPart)。
    """
    idx = max(0, len(messages) - desired_tail_count)
    while idx > 0:
        msg = messages[idx]
        if isinstance(msg, ModelRequest) and any(
            isinstance(p, ToolReturnPart) for p in msg.parts
        ):
            idx -= 1
        else:
            break
    return idx


def truncate_history(
    messages: list[ModelMessage],
    *,
    max_tokens: int,
) -> list[ModelMessage]:
    """第三层：硬截断 — 保留首条 + Scratchpad 消息 + 最近消息，中间丢弃。

    使用 _safe_split_index 保证 tool_call/tool_return 配对完整。
    包含 Scratchpad 的消息始终保留。
    """
    if len(messages) <= 4 or estimate_tokens(messages) <= max_tokens:
        return messages

    split = _safe_split_index(messages, 4)
    first = messages[0] if messages else None
    tail = messages[split:]
    tail_set = set(id(m) for m in tail)

    scratchpad_msgs = [
        m for m in messages
        if _message_has_scratchpad(m)
        and id(m) not in tail_set
        and m is not first
    ]

    result: list[ModelMessage] = []
    if first and id(first) not in tail_set:
        result.append(first)

    if scratchpad_msgs:
        result.extend(scratchpad_msgs)

    notice = ModelRequest(parts=[UserPromptPart(
        content="[上下文已截断：中间的对话历史因超出 token 限制被移除。请基于以下最近的对话继续。]",
    )])
    result.append(notice)
    result.extend(tail)

    return result


def _build_summary_message(summary_text: str) -> ModelMessage:
    """将 LLM 摘要文本包装为 ModelRequest 消息。"""
    return ModelRequest(parts=[UserPromptPart(
        content=f"[以下是之前对话的摘要]\n\n{summary_text}",
    )])


class CompactionProcessor:
    """三层压缩处理器 — 作为 PydanticAI async history_processor 使用。

    Layer 1: prune — 修剪旧工具输出（零成本）
    Layer 2: compact — LLM 摘要早期历史（1 次 LLM 调用）
    Layer 3: truncate — 硬截断（最后防线）

    Scratchpad 消息在所有层中受到保护。
    """

    def __init__(
        self,
        config: CompactionConfig,
        *,
        summarize_agent: Agent | None = None,
    ) -> None:
        self.config = config
        self.state = CompactionState()
        self.summarize_agent = summarize_agent

    async def __call__(self, messages: list[ModelMessage]) -> list[ModelMessage]:
        """PydanticAI async history_processor 入口。"""
        tokens = estimate_tokens(messages)
        window = self.config.context_window
        ratio = tokens / window if window > 0 else 0

        if ratio < self.config.threshold_prune:
            return messages

        original_tokens = tokens
        original_count = len(messages)
        layer = "none"

        if ratio >= self.config.threshold_prune:
            messages = prune_tool_outputs(
                messages,
                keep_last_n=self.config.keep_last_n_full,
                prune_to_lines=self.config.prune_to_lines,
            )
            tokens = estimate_tokens(messages)
            ratio = tokens / window
            layer = "prune"
            self.state.total_prunes += 1

        if ratio >= self.config.threshold_compact and self.summarize_agent is not None:
            messages = await self._compact_with_llm(messages)
            tokens = estimate_tokens(messages)
            ratio = tokens / window
            layer = "compact"
            self.state.total_compacts += 1

        if ratio >= self.config.threshold_truncate:
            max_tokens = int(window * self.config.threshold_compact)
            messages = truncate_history(messages, max_tokens=max_tokens)
            tokens = estimate_tokens(messages)
            layer = "truncate"
            self.state.total_truncates += 1

        event = CompactionEvent(
            layer=layer,
            tokens_before=original_tokens,
            tokens_after=tokens,
            messages_before=original_count,
            messages_after=len(messages),
        )
        self.state.events.append(event)
        logger.info(
            "compaction: layer=%s tokens=%d→%d messages=%d→%d",
            layer, original_tokens, tokens, original_count, len(messages),
        )

        return messages

    async def _compact_with_llm(
        self, messages: list[ModelMessage],
    ) -> list[ModelMessage]:
        """Layer 2: 用 LLM 将早期历史压缩为结构化摘要。

        保留最近 keep_last_n_full 轮完整历史 + 所有 Scratchpad 消息。
        将更早的消息发送给 summarize_agent 生成摘要。
        """
        assert self.summarize_agent is not None

        keep_n = self.config.keep_last_n_full * 2
        if len(messages) <= keep_n + 1:
            return messages

        split = _safe_split_index(messages, keep_n)
        if split <= 1:
            return messages
        tail = messages[split:]
        head = messages[:split]

        protected: list[ModelMessage] = []
        to_summarize: list[ModelMessage] = []
        for msg in head:
            if _message_has_scratchpad(msg):
                protected.append(msg)
            else:
                to_summarize.append(msg)

        if not to_summarize:
            return messages

        try:
            result = await self.summarize_agent.run(
                "请压缩以下对话历史。",
                message_history=to_summarize,
            )
            summary_msg = _build_summary_message(str(result.output))
            logger.info(
                "compact: summarized %d messages into 1",
                len(to_summarize),
            )
        except Exception:
            logger.warning("compact: LLM summary failed, falling through to truncate")
            return messages

        return [summary_msg, *protected, *tail]
