"""``/internal/voice``: loopback WebSocket for voice.service (stub in P1, full protocol in P5).

Auth (SEC-06): loopback peer, ``Authorization: Bearer $FC_INTERNAL_TOKEN`` (header only, constant
time), no ``Origin`` header (middleware). One active connection: a new valid one replaces the old
and is logged at WARNING.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging

from fastapi import WebSocket
from starlette.websockets import WebSocketDisconnect, WebSocketState

from backend.app.clock import Clock
from backend.app.events import EventBus
from backend.app.health import HealthService
from backend.app.modes import ModeManager
from backend.app.security.auth import bearer_token_matches
from backend.app.security.trust import is_loopback_peer
from backend.app.ws_hub import MAX_FRAME_BYTES, PING_SECONDS, deny_ws, frame

logger = logging.getLogger("fc.voice")


class VoiceBridge:
    def __init__(
        self, token: str, bus: EventBus, health: HealthService, modes: ModeManager, clock: Clock
    ) -> None:
        self._token = token
        self._bus = bus
        self._health = health
        self._modes = modes
        self._clock = clock
        self._current: WebSocket | None = None

    async def serve(self, websocket: WebSocket) -> None:
        authorised = (
            is_loopback_peer(websocket.scope)
            and "token" not in websocket.query_params  # never accepted in the query string
            and bearer_token_matches(websocket.headers.get("authorization"), self._token)
        )
        if not authorised:
            await deny_ws(websocket, 403, "auth.forbidden", "Forbidden")
            return
        await websocket.accept()
        previous = self._current
        if previous is not None:
            logger.warning("voice connection replaced by a new one")
            with contextlib.suppress(Exception):
                await previous.close(code=1012)
        self._current = websocket
        self._health.voice.set_connected(True)
        ping = asyncio.create_task(self._pinger(websocket))
        try:
            while True:
                text = await websocket.receive_text()
                if len(text.encode()) > MAX_FRAME_BYTES:
                    await websocket.close(code=1009)
                    return
                await self._handle(websocket, text)
        except WebSocketDisconnect:
            pass
        finally:
            ping.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ping
            if self._current is websocket:
                self._current = None
                self._health.voice.set_connected(False)

    async def _handle(self, websocket: WebSocket, text: str) -> None:
        try:
            message = json.loads(text)
        except ValueError:
            return
        if not isinstance(message, dict):
            return
        if message.get("type") == "hello":
            # A restarted voice.service must never start un-muted/un-suppressed (websocket-events 6).  # noqa: E501
            await self._send(websocket, "mute.set", {"muted": False})
            await self._send(websocket, "media.playing", {"playing": self._modes.media_playing})
        # Everything else is P5 and ignored in the P1 stub.

    async def _send(
        self, websocket: WebSocket, event_type: str, payload: dict[str, object]
    ) -> None:
        if websocket.application_state == WebSocketState.CONNECTED:
            await websocket.send_text(
                json.dumps(frame(self._bus, event_type, payload, self._clock))
            )

    async def _pinger(self, websocket: WebSocket) -> None:
        while True:
            await asyncio.sleep(PING_SECONDS)
            await self._send(websocket, "ping", {})
