"""/internal/voice stub: token, loopback, no Origin, single connection (SEC-06, US-011)."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from starlette.testclient import WebSocketDenialResponse

from backend.tests.conftest import INTERNAL_TOKEN, Harness

pytestmark = [pytest.mark.integration, pytest.mark.offline, pytest.mark.security]

AUTH = {"Authorization": f"Bearer {INTERNAL_TOKEN}"}


def deny(harness: Harness, url: str, headers: dict[str, str], client: Any = None) -> int:
    with pytest.raises(WebSocketDenialResponse) as err:  # noqa: SIM117
        with (client or harness.bare()).websocket_connect(url, headers=headers):
            pass
    return int(err.value.status_code)


def test_rejections(harness: Harness) -> None:
    plain: dict[str, str] = {}
    assert deny(harness, "/internal/voice", plain) == 403  # no token
    assert deny(harness, "/internal/voice", {**plain, "Authorization": "Bearer wrong"}) == 403
    assert deny(harness, "/internal/voice", {**plain, "Authorization": INTERNAL_TOKEN}) == 403
    assert deny(harness, f"/internal/voice?token={INTERNAL_TOKEN}", plain) == 403  # query string
    assert deny(harness, "/internal/voice", {**AUTH, "Origin": "http://127.0.0.1:8000"}) == 403
    assert deny(harness, "/internal/voice", {**AUTH, "Origin": "http://evil.test"}) == 403
    assert deny(harness, "/internal/voice", dict(AUTH), harness.remote()) == 403
    assert deny(harness, "/internal/voice", {**AUTH, "Host": "evil.test"}) == 400


def wait_for(predicate: Any) -> bool:
    deadline = time.time() + 3
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.02)
    return False


def test_hello_gets_mute_then_media_playing_and_health_follows(harness: Harness) -> None:
    health = harness.app.state.health
    headers = dict(AUTH)
    with harness.bare().websocket_connect("/internal/voice", headers=headers) as ws:
        assert wait_for(lambda: health.voice.connected)
        assert harness.client.get("/api/v1/health").json()["subsystems"]["voice"] == "ok"
        ws.send_text(json.dumps({"v": 1, "type": "hello", "payload": {"service": "voice"}}))
        first, second = json.loads(ws.receive_text()), json.loads(ws.receive_text())
        assert (first["type"], first["payload"]) == ("mute.set", {"muted": False})
        assert (second["type"], second["payload"]) == ("media.playing", {"playing": False})
        assert first["boot_id"] == harness.app.state.bus.boot_id
    assert wait_for(lambda: not health.voice.connected)


def test_second_connection_replaces_first_with_warning(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    headers = dict(AUTH)
    caplog.set_level("WARNING")
    health = harness.app.state.health
    with harness.bare().websocket_connect("/internal/voice", headers=headers):
        assert wait_for(lambda: health.voice.connected)
        with harness.bare().websocket_connect("/internal/voice", headers=headers):
            assert wait_for(lambda: "replaced" in caplog.text)
            assert health.voice.connected
    assert wait_for(lambda: not health.voice.connected)
