"""In-memory typed IPC event bus with ring-buffer history and SSE fan-out.

Concept inspired by echo-dot-rea/docs/messaging-lipc.md (AlexaMessaging typed
message bus with handler fan-out) — reimplemented cleanly with Python stdlib
thread-safe queues for local REST/SSE delivery.
"""
from __future__ import annotations

import itertools
import json
import queue
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BusEvent:
    id: int
    topic: str
    payload: dict[str, Any]
    ts: float = field(default_factory=time.time)
    level: str = "info"
    source: str = "core"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "topic": self.topic,
            "level": self.level,
            "source": self.source,
            "ts": round(self.ts, 3),
            "payload": self.payload,
        }

    def to_sse(self) -> str:
        body = json.dumps(self.to_dict(), ensure_ascii=False)
        return f"id: {self.id}\nevent: {self.topic}\ndata: {body}\n\n"


class EventBus:
    """Thread-safe publish/subscribe bus with bounded history and SSE queues."""

    def __init__(self, max_history: int = 300, max_queue_size: int = 128) -> None:
        self._lock = threading.Lock()
        self._seq = itertools.count(1)
        self._history: deque[BusEvent] = deque(maxlen=max_history)
        self._subscribers: dict[int, queue.Queue[BusEvent]] = {}
        self._sub_seq = itertools.count(1)
        self._max_queue_size = max_queue_size

    def publish(
        self,
        topic: str,
        payload: dict[str, Any] | None = None,
        *,
        level: str = "info",
        source: str = "core",
    ) -> BusEvent:
        event = BusEvent(
            id=next(self._seq),
            topic=str(topic),
            payload=dict(payload or {}),
            level=level,
            source=source,
        )
        with self._lock:
            self._history.append(event)
            subs = list(self._subscribers.values())
        for q in subs:
            try:
                q.put_nowait(event)
            except queue.Full:
                # Drop oldest event for slow SSE consumers so producers never block.
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except (queue.Empty, queue.Full):
                    pass
        return event

    def subscribe(self) -> tuple[int, queue.Queue[BusEvent]]:
        q: queue.Queue[BusEvent] = queue.Queue(maxsize=self._max_queue_size)
        with self._lock:
            sub_id = next(self._sub_seq)
            self._subscribers[sub_id] = q
        return sub_id, q

    def unsubscribe(self, sub_id: int) -> None:
        with self._lock:
            self._subscribers.pop(sub_id, None)

    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def history(
        self,
        *,
        limit: int = 100,
        topic_prefix: str | None = None,
        since_id: int = 0,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._history)
        out: list[dict[str, Any]] = []
        for ev in items:
            if ev.id <= since_id:
                continue
            if topic_prefix and not ev.topic.startswith(topic_prefix):
                continue
            out.append(ev.to_dict())
        if limit > 0 and len(out) > limit:
            out = out[-limit:]
        return out
