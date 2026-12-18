"""voice.service stub: sd_notify READY/WATCHDOG, hello, reconnect backoff (US-007 hook, US-011)."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import AsyncIterator
from typing import Any

import pytest

from backend.app.systemd import RecordingNotifier, watchdog_interval_seconds
from backend.services.voice import __main__ as voice

pytestmark = [pytest.mark.unit, pytest.mark.offline]


class FakeConn:
    def __init__(self, incoming: list[str]) -> None:
        self.sent: list[dict[str, Any]] = []
        self._incoming = incoming

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    async def recv(self) -> str:
        if not self._incoming:
            raise ConnectionError("closed")
        return self._incoming.pop(0)


def test_backoff_doubles_to_cap() -> None:
    value, seen = voice.BACKOFF_START, []
    for _ in range(7):
        seen.append(value)
        value = voice.next_backoff(value)
    assert seen[:3] == [0.25, 0.5, 1.0]
    assert max(seen) == voice.BACKOFF_CAP


def test_reply_for_ping_only() -> None:
    assert json.loads(voice.reply_for('{"type":"ping","ts":"x"}') or "")["type"] == "pong"
    assert voice.reply_for('{"type":"mute.set"}') is None
    assert voice.reply_for("not json") is None


def test_hello_frame_names_service() -> None:
    assert json.loads(voice.hello_frame())["payload"]["service"] == "voice"


async def test_run_notifies_and_retries_with_backoff() -> None:
    notifier = RecordingNotifier()
    stop = asyncio.Event()
    conns: list[FakeConn] = []
    delays: list[float] = []
    seen: dict[str, Any] = {}

    @contextlib.asynccontextmanager
    async def connector(url: str, token: str) -> AsyncIterator[FakeConn]:
        seen["token"] = token
        conn = FakeConn(['{"type":"ping","ts":"t"}'])
        conns.append(conn)
        yield conn

    async def fake_sleep(delay: float) -> None:
        delays.append(delay)
        if len(conns) >= 2:
            stop.set()
        await asyncio.sleep(0)

    await voice.run(notifier, "tok", connector=connector, sleep=fake_sleep, stop=stop)
    assert notifier.messages[0] == "READY=1"
    assert "WATCHDOG=1" in notifier.messages
    assert [m["type"] for m in conns[0].sent] == ["hello", "pong"]
    assert seen["token"] == "tok"
    assert len(conns) >= 2
    assert delays[0] == voice.BACKOFF_START


def test_watchdog_interval(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("WATCHDOG_USEC", "30000000")
    assert watchdog_interval_seconds() == 15.0
    monkeypatch.delenv("WATCHDOG_USEC")
    assert watchdog_interval_seconds(7.0) == 7.0


def test_main_refuses_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FC_INTERNAL_TOKEN", raising=False)
    assert voice.main() == 78
