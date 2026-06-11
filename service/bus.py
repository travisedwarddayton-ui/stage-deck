"""In-process async pub/sub fan-out for SSE clients.

Background pollers and the /ingest endpoint publish() events; every connected
/events client gets its own queue and receives them. Mirrors the SSE-not-WebSocket
convention used elsewhere in /mnt/projects/dev (proxies, emails).
"""
from __future__ import annotations

import asyncio
import json
from typing import Any


class EventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue] = set()
        # last-known event per "channel" so a freshly connected overlay paints
        # immediately instead of waiting for the next tick.
        self._latest: dict[str, dict[str, Any]] = {}

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._subscribers.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self._subscribers.discard(q)

    def snapshot(self) -> list[dict[str, Any]]:
        """Replay the latest event of each channel to a new subscriber."""
        return list(self._latest.values())

    def publish(self, event: dict[str, Any]) -> None:
        channel = event.get("type", "?")
        # topology/node/done are graph-run events; don't collapse them, they're a stream.
        if channel in ("gpu", "vllm", "system"):
            self._latest[channel] = event
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # slow client: drop oldest, keep newest
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except Exception:
                    pass

    @staticmethod
    def sse(event: dict[str, Any]) -> str:
        return f"data: {json.dumps(event, default=str)}\n\n"


bus = EventBus()
