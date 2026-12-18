"""voice.service stub (P1): connects to ``/internal/voice``, sends ``hello`` and keeps systemd happy.

``python -m backend.services.voice``. It never opens the microphone and never writes audio (the real
pipeline is P5). Type=notify, WatchdogSec=30: READY=1 once started, WATCHDOG=1 on a timer. It reads
only ``FC_INTERNAL_TOKEN`` and ``FC_BACKEND_WS_URL`` (default ``ws://127.0.0.1:8000/internal/voice``).
Without a backend it retries with backoff (250 ms to 5 s) and stays alive.
"""  # noqa: E501

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from backend import __version__
from backend.app.ids import new_ulid
from backend.app.logging import configure_logging
from backend.app.systemd import Notifier, SystemdNotifier, watchdog_interval_seconds

logger = logging.getLogger("fc.voice_stub")
DEFAULT_URL = "ws://127.0.0.1:8000/internal/voice"
BACKOFF_START = 0.25
BACKOFF_CAP = 5.0


class Connection(Protocol):
    async def send(self, message: str) -> None: ...
    async def recv(self) -> str: ...


Connector = Callable[[str, str], contextlib.AbstractAsyncContextManager[Connection]]


def next_backoff(current: float) -> float:
    return min(BACKOFF_CAP, current * 2)


def hello_frame() -> str:
    return json.dumps(
        {
            "v": 1,
            "type": "hello",
            "id": new_ulid(),
            "ts": "1970-01-01T00:00:00.000Z",
            "payload": {"service": "voice", "version": __version__},
        }
    )


def reply_for(raw: str) -> str | None:
    """Answer backend heartbeats; everything else is ignored in the stub."""
    try:
        message: Any = json.loads(raw)
    except ValueError:
        return None
    if isinstance(message, dict) and message.get("type") == "ping":
        return json.dumps(
            {"v": 1, "type": "pong", "id": new_ulid(), "ts": message.get("ts"), "payload": {}}
        )
    return None


@contextlib.asynccontextmanager
async def _websockets_connector(url: str, token: str) -> Any:
    from websockets.asyncio.client import connect  # noqa: PLC0415

    async with connect(url, additional_headers={"Authorization": f"Bearer {token}"}) as ws:
        yield ws


async def session(connector: Connector, url: str, token: str) -> None:
    async with connector(url, token) as conn:
        await conn.send(hello_frame())
        while True:
            reply = reply_for(await conn.recv())
            if reply:
                await conn.send(reply)


async def run(  # noqa: PLR0917
    notifier: Notifier,
    token: str,
    url: str = DEFAULT_URL,
    connector: Connector = _websockets_connector,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    stop: asyncio.Event | None = None,
) -> None:
    stop = stop or asyncio.Event()
    notifier.ready()

    async def heartbeat() -> None:
        interval = watchdog_interval_seconds()
        while not stop.is_set():
            notifier.watchdog()
            await sleep(interval)

    beat = asyncio.create_task(heartbeat())
    backoff = BACKOFF_START
    try:
        while not stop.is_set():
            try:
                await session(connector, url, token)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.info("backend not reachable; retrying")
                await sleep(backoff)
                backoff = next_backoff(backoff)
            else:
                backoff = BACKOFF_START
    finally:
        beat.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await beat


def main() -> int:
    configure_logging(os.environ.get("FC_LOG_LEVEL", "INFO"))
    token = os.environ.get("FC_INTERNAL_TOKEN", "")
    if not token:
        sys.stderr.write("FC_INTERNAL_TOKEN is not set\n")
        return 78
    asyncio.run(run(SystemdNotifier(), token, os.environ.get("FC_BACKEND_WS_URL", DEFAULT_URL)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
