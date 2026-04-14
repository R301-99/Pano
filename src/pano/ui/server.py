"""Pano UI Server — HTTP static files + WebSocket event stream.

Launch with ``./pano ui`` or ``python -m pano.ui.server``.
"""

from __future__ import annotations

import asyncio
import json
import logging
from functools import partial
from http.server import HTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from threading import Thread
from typing import Any

import websockets
from websockets.asyncio.server import ServerConnection

from pano.core.events import EventBus, PanoEvent, get_bus

_log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).parent / "static"
DEFAULT_HTTP_PORT = 8420
DEFAULT_WS_PORT = 8421

_ws_clients: set[ServerConnection] = set()


async def _ws_handler(ws: ServerConnection) -> None:
    """Handle a WebSocket connection: send history then stream live events."""
    _ws_clients.add(ws)
    try:
        bus = get_bus()
        if bus:
            for ev in bus.replay():
                await ws.send(json.dumps(ev, ensure_ascii=False))

        async for msg in ws:
            try:
                data = json.loads(msg)
            except json.JSONDecodeError:
                continue

            if data.get("action") == "load_history":
                gen = data.get("generation")
                if gen is not None:
                    events = EventBus.load_history(int(gen))
                    await ws.send(json.dumps({
                        "type": "_history",
                        "generation": gen,
                        "events": events,
                    }, ensure_ascii=False))

            elif data.get("action") == "list_generations":
                gens = EventBus.list_generations()
                await ws.send(json.dumps({
                    "type": "_generations",
                    "generations": gens,
                }, ensure_ascii=False))

            elif data.get("action") == "load_trace":
                gen = data.get("generation")
                if gen is not None:
                    trace = _load_trace(int(gen))
                    await ws.send(json.dumps({
                        "type": "_trace",
                        "generation": gen,
                        "trace": trace,
                    }, ensure_ascii=False))

    except websockets.exceptions.ConnectionClosed:
        pass
    finally:
        _ws_clients.discard(ws)


def _broadcast_event(event: PanoEvent) -> None:
    """Push a live event to all connected WebSocket clients."""
    if not _ws_clients:
        return
    payload = json.dumps(event.to_dict(), ensure_ascii=False)
    loop = asyncio.get_event_loop()
    for ws in list(_ws_clients):
        try:
            loop.create_task(ws.send(payload))
        except Exception:
            _ws_clients.discard(ws)


def _load_trace(generation: int) -> dict[str, Any]:
    """Load a trace file for a given generation."""
    from pano import PROJECT_ROOT
    trace_path = PROJECT_ROOT / "logs" / "traces" / f"gen{generation}.json"
    if not trace_path.exists():
        return {}
    try:
        return json.loads(trace_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


class _StaticHandler(SimpleHTTPRequestHandler):
    """Serve static files from the ui/static directory."""

    def log_message(self, fmt: str, *args: Any) -> None:
        _log.debug(fmt, *args)


def _run_http(port: int) -> None:
    """Start the blocking HTTP server in a thread."""
    handler = partial(_StaticHandler, directory=str(STATIC_DIR))
    server = HTTPServer(("0.0.0.0", port), handler)
    _log.info("HTTP server on http://localhost:%d", port)
    server.serve_forever()


async def start_server(
    *, http_port: int = DEFAULT_HTTP_PORT, ws_port: int = DEFAULT_WS_PORT,
) -> None:
    """Launch HTTP + WebSocket servers."""
    http_thread = Thread(target=_run_http, args=(http_port,), daemon=True)
    http_thread.start()

    bus = get_bus()
    if bus:
        bus.subscribe(_broadcast_event)

    _log.info("WebSocket server on ws://localhost:%d", ws_port)
    async with websockets.serve(_ws_handler, "0.0.0.0", ws_port):
        await asyncio.Future()  # run forever


def main(http_port: int = DEFAULT_HTTP_PORT, ws_port: int = DEFAULT_WS_PORT) -> None:
    """Entry point for ``./pano ui``."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    print(f"Pano Dashboard: http://localhost:{http_port}")
    print(f"WebSocket:      ws://localhost:{ws_port}")
    print("Press Ctrl+C to stop.\n")
    try:
        asyncio.run(start_server(http_port=http_port, ws_port=ws_port))
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
