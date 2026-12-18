"""In-process event bus and the versioned WS envelope (ADR-005, websocket-events.md section 2).

``publish`` is synchronous and never blocks: subscribers are plain callables (the WS hub's callback
only does ``put_nowait``), so one slow client can never delay the publisher or other clients.
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from backend.app.clock import Clock, to_rfc3339
from backend.app.ids import new_ulid

logger = logging.getLogger("fc.events")

KIOSK = "kiosk"
ADMIN = "admin"

# Which client types receive which server event (websocket-events.md section 4).
EVENT_AUDIENCE: dict[str, frozenset[str]] = {
    "state.snapshot": frozenset({KIOSK, ADMIN}),
    "ping": frozenset({KIOSK, ADMIN}),
    "mode.changed": frozenset({KIOSK, ADMIN}),
    "settings.changed": frozenset({KIOSK, ADMIN}),
    "capabilities.changed": frozenset({KIOSK, ADMIN}),
    "health.changed": frozenset({KIOSK, ADMIN}),
    "system.notice": frozenset({KIOSK, ADMIN}),
    "button.pressed": frozenset({KIOSK}),
}
DEFAULT_AUDIENCE = frozenset({KIOSK})


@dataclass(frozen=True)
class Envelope:
    """One frame (WsEnvelope). ``seq`` and ``boot_id`` are set by the server only."""

    type: str
    payload: dict[str, Any]
    id: str
    seq: int
    boot_id: str
    ts: datetime
    correlation_id: str | None = None

    def to_dict(self, clock_ts: str | None = None) -> dict[str, Any]:
        return {
            "v": 1,
            "type": self.type,
            "id": self.id,
            "seq": self.seq,
            "boot_id": self.boot_id,
            "ts": clock_ts or to_rfc3339(self.ts),
            "correlation_id": self.correlation_id,
            "payload": self.payload,
        }

    @property
    def audience(self) -> frozenset[str]:
        return EVENT_AUDIENCE.get(self.type, DEFAULT_AUDIENCE)


Subscriber = Callable[[Envelope], None]


class EventBus:
    def __init__(self, clock: Clock, boot_id: str | None = None) -> None:
        self._clock = clock
        self.boot_id = boot_id or str(uuid.uuid4())
        self._seq = 0
        self._subscribers: list[Subscriber] = []

    @property
    def seq(self) -> int:
        """Sequence number of the last published event (0 before the first)."""
        return self._seq

    def subscribe(self, callback: Subscriber) -> Callable[[], None]:
        self._subscribers.append(callback)

        def unsubscribe() -> None:
            if callback in self._subscribers:
                self._subscribers.remove(callback)

        return unsubscribe

    def publish(
        self,
        event_type: str,
        payload: dict[str, Any] | None = None,
        *,
        correlation_id: str | None = None,
    ) -> Envelope:
        self._seq += 1
        envelope = Envelope(
            type=event_type,
            payload=payload or {},
            id=new_ulid(),
            seq=self._seq,
            boot_id=self.boot_id,
            ts=self._clock.now(),
            correlation_id=correlation_id,
        )
        for callback in list(self._subscribers):
            try:
                callback(envelope)
            except Exception:
                logger.exception("event subscriber failed", extra={"fields": {"event": event_type}})
        return envelope
