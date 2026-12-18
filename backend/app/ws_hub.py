"""WebSocket hub for ``/ws`` and the voice bridge for ``/internal/voice`` (US-004, ADR-005).

The first server frame is always ``state.snapshot``. Server to client only, except ``hello``,
``pong``, ``ui.activity`` (at most 1 per 10 s per client, ADR-028 D4) and ``ui.media``. Each client
has a bounded send queue (256); an overflowing client is disconnected and resyncs from a snapshot.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from fastapi import WebSocket
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.websockets import WebSocketDisconnect, WebSocketState

from backend.app.clock import Clock, to_rfc3339
from backend.app.errors import PROBLEM_MEDIA_TYPE, problem_body
from backend.app.events import ADMIN, KIOSK, Envelope, EventBus
from backend.app.health import HealthService
from backend.app.ids import new_ulid
from backend.app.modes import ModeManager

logger = logging.getLogger("fc.ws")

MAX_CLIENTS = 8
MAX_FRAME_BYTES = 64 * 1024
QUEUE_SIZE = 256
ACTIVITY_WINDOW = timedelta(seconds=10)
INVALID_LIMIT_PER_MINUTE = 20
PING_SECONDS = 20.0
SILENCE_SECONDS = 45.0
WARN_EVERY = timedelta(minutes=1)
CLOSE_POLICY = 1008
CLOSE_TOO_BIG = 1009


class _Hello(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client: str
    last_boot_id: str | None = None
    last_seq: int | None = None


class _UiActivity(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str | None = None


class _UiMedia(BaseModel):
    model_config = ConfigDict(extra="forbid")
    playing: bool
    media_item_id: int | None = None


@dataclass(eq=False)
class WsClient:
    websocket: WebSocket
    kind: str
    queue: asyncio.Queue[dict[str, Any] | None] = field(
        default_factory=lambda: asyncio.Queue(QUEUE_SIZE)
    )
    last_activity: datetime | None = None
    invalid: deque[datetime] = field(default_factory=deque)
    last_warn: datetime | None = None
    overflowed: bool = False


def frame(bus: EventBus, event_type: str, payload: dict[str, Any], clock: Clock) -> dict[str, Any]:
    """A server frame that is not a bus event (snapshot, ping, voice replies): own id, current seq."""  # noqa: E501
    return {
        "v": 1,
        "type": event_type,
        "id": new_ulid(),
        "seq": bus.seq,
        "boot_id": bus.boot_id,
        "ts": to_rfc3339(clock.now()),
        "correlation_id": None,
        "payload": payload,
    }


async def deny_ws(websocket: WebSocket, status: int, code: str, title: str) -> None:
    body = problem_body(status, code, title)
    response = JSONResponse(body, status_code=status, media_type=PROBLEM_MEDIA_TYPE)
    try:
        await websocket.send_denial_response(response)
    except RuntimeError:  # server without the denial extension: fail closed
        await websocket.close(code=CLOSE_POLICY)


class WsHub:
    def __init__(
        self, bus: EventBus, health: HealthService, modes: ModeManager, clock: Clock
    ) -> None:
        self.bus = bus
        self.health = health
        self.modes = modes
        self.clock = clock
        self.clients: set[WsClient] = set()
        self.ping_seconds = PING_SECONDS
        self.silence_seconds = SILENCE_SECONDS
        self._reserved = 0
        bus.subscribe(self._on_event)

    @property
    def full(self) -> bool:
        return len(self.clients) + self._reserved >= MAX_CLIENTS

    def try_reserve(self) -> bool:
        """Claim a slot synchronously, before any await, so concurrent upgrades cannot exceed the cap."""  # noqa: E501
        if self.full:
            return False
        self._reserved += 1
        return True

    def _on_event(self, envelope: Envelope) -> None:
        data = envelope.to_dict()
        for client in list(self.clients):
            if client.kind not in envelope.audience:
                continue
            self._enqueue(client, data)

    def _enqueue(self, client: WsClient, data: dict[str, Any]) -> None:
        try:
            client.queue.put_nowait(data)
        except asyncio.QueueFull:
            client.overflowed = True  # one slow client never blocks the others
            with contextlib.suppress(asyncio.QueueFull):
                client.queue.put_nowait(None)

    def snapshot_frame(self) -> dict[str, Any]:
        return frame(self.bus, "state.snapshot", self.health.snapshot(), self.clock)

    async def serve(self, websocket: WebSocket, kind: str) -> None:
        try:
            await websocket.accept()
        except BaseException:
            self._reserved = max(
                0, self._reserved - 1
            )  # the reserved slot is released if the handshake fails
            raise
        client = WsClient(websocket, kind)
        self.clients.add(client)
        self._reserved = max(0, self._reserved - 1)
        # Registered and snapshotted in one synchronous step: nothing can interleave (no gap).
        client.queue.put_nowait(self.snapshot_frame())
        tasks = [
            asyncio.create_task(self._sender(client)),
            asyncio.create_task(self._pinger(client)),
        ]
        try:
            await self._receiver(client)
        except WebSocketDisconnect:
            pass
        finally:
            self.clients.discard(client)
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError, Exception):
                    await task
            if websocket.application_state != WebSocketState.DISCONNECTED:
                with contextlib.suppress(Exception):
                    await websocket.close()

    async def _sender(self, client: WsClient) -> None:
        ws = client.websocket
        while True:
            item = await client.queue.get()
            if item is None or client.overflowed:
                await ws.close(code=CLOSE_POLICY)
                return
            await ws.send_text(json.dumps(item, separators=(",", ":")))

    async def _pinger(self, client: WsClient) -> None:
        while True:
            await asyncio.sleep(self.ping_seconds)
            self._enqueue(client, frame(self.bus, "ping", {}, self.clock))

    async def _receiver(self, client: WsClient) -> None:
        ws = client.websocket
        while True:
            try:
                message = await asyncio.wait_for(ws.receive(), timeout=self.silence_seconds)
            except TimeoutError:
                await ws.close(code=CLOSE_POLICY)
                return
            if message["type"] == "websocket.disconnect":
                return
            text = message.get("text")
            if text is None:  # binary frame: dropped like any invalid frame, socket stays open
                self._invalid(client)
                if len(client.invalid) > INVALID_LIMIT_PER_MINUTE:
                    await ws.close(code=CLOSE_POLICY)
                    return
                continue
            if len(text.encode()) > MAX_FRAME_BYTES:
                await ws.close(code=CLOSE_TOO_BIG)
                return
            if not self._handle(client, text):
                self._invalid(client)
                if len(client.invalid) > INVALID_LIMIT_PER_MINUTE:
                    await ws.close(code=CLOSE_POLICY)
                    return

    def _invalid(self, client: WsClient) -> None:
        now = self.clock.now()
        client.invalid.append(now)
        while client.invalid and now - client.invalid[0] > timedelta(minutes=1):
            client.invalid.popleft()
        if client.last_warn is None or now - client.last_warn >= WARN_EVERY:
            client.last_warn = now
            logger.warning(
                "invalid client frame dropped", extra={"fields": {"client": client.kind}}
            )

    def _handle(self, client: WsClient, text: str) -> bool:  # noqa: PLR0911
        """Apply one client frame. False = invalid (counts toward the 20 per minute limit)."""
        try:
            message = json.loads(text)
        except ValueError:
            return False
        if not isinstance(message, dict) or message.get("v", 1) != 1:
            return False
        kind = message.get("type")
        payload = message.get("payload", {})
        if not isinstance(payload, dict):
            return False
        try:
            if kind == "pong":
                return True
            if kind == "hello":
                _Hello.model_validate(payload)
                return True
            if kind == "ui.activity":
                _UiActivity.model_validate(payload)
                self._activity(client)
                return True
            if kind == "ui.media":
                media = _UiMedia.model_validate(payload)
                if client.kind == KIOSK:
                    self.modes.set_media_playing(media.playing)
                return True
        except ValidationError:
            return False
        return False

    def _activity(self, client: WsClient) -> None:
        now = self.clock.now()
        if client.last_activity is not None and now - client.last_activity < ACTIVITY_WINDOW:
            logger.debug("ui.activity above rate dropped")  # not invalid, not counted (D4)
            return
        client.last_activity = now
        if client.kind == KIOSK:
            self.modes.touch()


__all__ = ["ADMIN", "KIOSK", "WsHub", "deny_ws", "frame"]
