"""Session — mutable state container and helpers for agent execution.

Houses Session dataclass, StepResult enum, and utility functions used
across agent_loop, guardrails, and external callers.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Any


class StepResult(Enum):
    """Outcome of a single agent step."""

    TOOL_CALLS = auto()
    RESPONSE = auto()
    ERROR = auto()


@dataclass
class Session:

    """Mutable state container for an agent session."""

    config: dict[str, Any] = field(default_factory=dict)
    workspace: str = ""
    messages: list[dict] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    turns: int = 0
    on_text: Callable[[str], None] | None = None
    on_stream: Callable[[str], None] | None = None
    confirm_callback: Callable[[str], Any] | None = None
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
    _budget_extended: bool = False
    _failure_reason: str = ""

    async def confirm(self, prompt: str, *, default: bool = False) -> bool:
        """Ask for human confirmation. Falls back to default if no callback."""
        if self.confirm_callback is None:
            return default
        result = self.confirm_callback(prompt)
        if asyncio.iscoroutine(result) or asyncio.isfuture(result):
            result = await result
        if isinstance(result, bool):
            return result
        s = str(result).strip().lower()
        return s in ("y", "yes", "是") if s else default

    async def confirm_with_count(
        self, prompt: str, *, default: int = 0,
    ) -> int:
        """Ask human for a count (e.g. how many extra calls to allow).

        Returns: int — the number chosen, 0 means reject.
        """
        if self.confirm_callback is None:
            return default
        result = self.confirm_callback(prompt)
        if asyncio.iscoroutine(result) or asyncio.isfuture(result):
            result = await result
        if isinstance(result, bool):
            return default if result else 0
        if isinstance(result, int):
            return result
        s = str(result).strip()
        if s.isdigit():
            return int(s)
        if s.lower() in ("y", "yes", "是"):
            return default
        return 0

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


def rewrite_path_arg(args: dict, evolution_mode: bool) -> dict:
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


def parse_evolve_trigger(text: str) -> tuple[bool, str]:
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


def inject_memory(session: Session) -> None:
    """Inject cross-dialogue memory into the system prompt if available.

    Limits injected memory to ~2000 tokens to prevent context bloat.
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
    for i, m in enumerate(snippets):
        line = f"- [{m.get('source', '?')}] {m.get('content', '')}\n"
        if used + len(line) > char_budget:
            memory_text += f"... (还有 {len(snippets) - i} 条记忆未显示)\n"
            break
        memory_text += line
        used += len(line)

    if session.messages and session.messages[0]["role"] == "system":
        session.messages[0]["content"] += memory_text


def brief_args(args: dict) -> str:
    """Short representation of tool args for display."""
    parts = []
    for k, v in args.items():
        s = str(v)
        if len(s) > 60:
            s = s[:57] + "..."
        parts.append(f"{k}={s!r}")
    return ", ".join(parts)
