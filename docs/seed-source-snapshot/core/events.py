"""EventBus — append-only event stream for observability and UI.

Inspired by OpenHands' event architecture: every internal operation
(LLM call, tool dispatch, guardrail trigger, agent switch, phase change)
emits a typed event that is persisted and broadcast to live listeners.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pano import PROJECT_ROOT

EVENTS_DIR = PROJECT_ROOT / "logs" / "events"


@dataclass(slots=True)
class PanoEvent:
    """Single observable event in the Pano system."""

    type: str
    data: dict[str, Any] = field(default_factory=dict)
    agent: str = ""
    generation: int | None = None
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if d["generation"] is None:
            del d["generation"]
        return d


EventListener = Callable[[PanoEvent], None]


class EventBus:
    """Broadcast + persist events.

    Usage::

        bus = EventBus(generation=36)
        bus.subscribe(my_ws_handler)
        bus.emit("tool_call", {"name": "read_file", ...}, agent="coder")
    """

    def __init__(self, *, generation: int | None = None) -> None:
        self._listeners: list[EventListener] = []
        self._generation = generation
        self._log_file: Path | None = None
        self._buffer: list[PanoEvent] = []

        if generation is not None:
            EVENTS_DIR.mkdir(parents=True, exist_ok=True)
            self._log_file = EVENTS_DIR / f"gen{generation}.jsonl"

    @property
    def generation(self) -> int | None:
        return self._generation

    def subscribe(self, listener: EventListener) -> None:
        self._listeners.append(listener)

    def unsubscribe(self, listener: EventListener) -> None:
        try:
            self._listeners.remove(listener)
        except ValueError:
            pass

    def emit(
        self,
        event_type: str,
        data: dict[str, Any] | None = None,
        *,
        agent: str = "",
    ) -> PanoEvent:
        """Create, persist, broadcast, and return an event."""
        ev = PanoEvent(
            type=event_type,
            data=data or {},
            agent=agent,
            generation=self._generation,
        )
        self._buffer.append(ev)

        if self._log_file:
            with open(self._log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(ev.to_dict(), ensure_ascii=False) + "\n")

        for cb in self._listeners:
            try:
                cb(ev)
            except Exception:
                pass

        return ev

    def replay(self) -> list[dict[str, Any]]:
        """Return all buffered events as dicts (for HTTP endpoint)."""
        return [e.to_dict() for e in self._buffer]

    @staticmethod
    def load_history(generation: int) -> list[dict[str, Any]]:
        """Load persisted events for a past generation."""
        path = EVENTS_DIR / f"gen{generation}.jsonl"
        if not path.exists():
            return []
        events: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line:
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        return events

    @staticmethod
    def list_generations() -> list[int]:
        """Return sorted list of generation numbers with event logs."""
        if not EVENTS_DIR.exists():
            return []
        gens: list[int] = []
        for p in EVENTS_DIR.glob("gen*.jsonl"):
            try:
                gens.append(int(p.stem.replace("gen", "")))
            except ValueError:
                continue
        gens.sort()
        return gens


_global_bus: EventBus | None = None


def get_bus() -> EventBus | None:
    """Get the current global EventBus (may be None outside evolution)."""
    return _global_bus


def set_bus(bus: EventBus | None) -> None:
    """Set the global EventBus for the current evolution/session."""
    global _global_bus
    _global_bus = bus


def bus_emit(
    event_type: str,
    data: dict[str, Any] | None = None,
    *,
    agent: str = "",
) -> None:
    """Convenience: emit on global bus if available, otherwise no-op."""
    if _global_bus is not None:
        _global_bus.emit(event_type, data, agent=agent)
