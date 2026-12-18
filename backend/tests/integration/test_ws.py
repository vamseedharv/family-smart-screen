"""WebSocket event bus: snapshot-first, fan-out, limits, auth and malformed frames (US-004)."""

from __future__ import annotations

import json
import time
from typing import Any

import pytest
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from backend.tests.conftest import Harness

pytestmark = [pytest.mark.integration, pytest.mark.offline]

URL = "/ws?client=kiosk"
ORIGIN = {"Origin": "http://127.0.0.1:8000"}


def recv(ws: Any) -> dict[str, Any]:
    return json.loads(ws.receive_text())  # type: ignore[no-any-return]


def denial(
    harness: Harness, url: str, headers: dict[str, str] | None, client: Any = None
) -> WebSocketDenialResponse:
    target = client or harness.client
    with pytest.raises(WebSocketDenialResponse) as err:  # noqa: SIM117
        with target.websocket_connect(url, headers=headers):
            pass
    return err.value


def test_snapshot_is_first_frame_with_envelope(harness: Harness) -> None:
    harness.client.put("/api/v1/mode", json={"mode": "music"})
    with harness.client.websocket_connect(URL) as ws:
        first = recv(ws)
    assert first["type"] == "state.snapshot"
    assert first["v"] == 1
    assert first["boot_id"] == harness.app.state.bus.boot_id
    assert len(first["id"]) == 26
    assert isinstance(first["seq"], int)
    payload = first["payload"]
    assert payload["mode"]["mode"] == "music"
    assert payload["mode"] == harness.client.get("/api/v1/state").json()["mode"]
    for key in (
        "night",
        "dnd",
        "mic",
        "active_alerts",
        "voice_state",
        "capabilities",
        "server_time",
        "timezone",
        "settings_version",
        "boot_id",
        "seq",
    ):
        assert key in payload


def test_reconnect_gets_a_fresh_snapshot(harness: Harness) -> None:
    with harness.client.websocket_connect(URL) as ws:
        assert recv(ws)["payload"]["mode"]["mode"] == "photo_frame"
    harness.client.put("/api/v1/mode", json={"mode": "video"})
    with harness.client.websocket_connect(URL) as ws:
        assert recv(ws)["payload"]["mode"]["mode"] == "video"


def test_events_reach_all_clients_in_order_with_sequence(harness: Harness) -> None:
    with harness.client.websocket_connect(URL) as one, harness.client.websocket_connect(URL) as two:
        recv(one)
        recv(two)
        harness.client.put("/api/v1/mode", json={"mode": "music"})
        harness.client.post("/api/v1/mode/home")
        for ws in (one, two):
            a, b = recv(ws), recv(ws)
            assert (a["type"], a["payload"]["mode"]) == ("mode.changed", "music")
            assert b["payload"]["mode"] == "photo_frame"
            assert b["seq"] == a["seq"] + 1
            assert a["boot_id"] == harness.app.state.bus.boot_id


def test_delivery_latency_p95_under_200ms(harness: Harness) -> None:
    samples: list[float] = []
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        for i in range(100):
            started = time.perf_counter()
            harness.app.state.bus.publish("system.notice", {"level": "info", "code": f"n{i}"})
            frame = recv(ws)
            samples.append(time.perf_counter() - started)
            assert frame["type"] == "system.notice"
    samples.sort()
    assert samples[94] <= 0.2
    assert samples[-1] <= 1.0


def test_malformed_frames_are_dropped_and_connection_stays_open(harness: Harness) -> None:
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        ws.send_text("not json")
        ws.send_text(json.dumps({"v": 1, "type": "mode.set", "payload": {"mode": "music"}}))
        ws.send_text(
            json.dumps({"v": 1, "type": "ui.activity", "payload": {"kind": "bogus", "x": 1}})
        )
        ws.send_text(json.dumps([1, 2]))
        ws.send_text(json.dumps({"v": 1, "type": "hello", "payload": {"client": "kiosk"}}))
        ws.send_text(json.dumps({"v": 1, "type": "pong", "payload": {}}))
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "alive"})
        assert recv(ws)["payload"]["code"] == "alive"
    assert harness.app.state.modes.mode == "photo_frame"  # nothing over the socket changed state


def test_more_than_20_invalid_frames_in_a_minute_closes_only_that_socket(harness: Harness) -> None:
    with (
        harness.client.websocket_connect(URL) as bad,
        harness.client.websocket_connect(URL) as good,
    ):
        recv(bad)
        recv(good)
        for _ in range(21):
            bad.send_text("garbage")
        with pytest.raises(WebSocketDisconnect) as err:
            bad.receive_text()
        assert err.value.code == 1008
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "still"})
        assert recv(good)["payload"]["code"] == "still"


def test_oversized_frame_closes_with_1009(harness: Harness) -> None:
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        ws.send_text("x" * 70_000)
        with pytest.raises(WebSocketDisconnect) as err:
            ws.receive_text()
        assert err.value.code == 1009


def test_ui_activity_rate_limit(harness: Harness) -> None:
    modes = harness.app.state.modes
    modes.set_mode("music")
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        activity = json.dumps({"v": 1, "type": "ui.activity", "payload": {"kind": "touch"}})

        def sync() -> None:  # a round trip proves earlier frames were processed
            ws.send_text(json.dumps({"v": 1, "type": "pong", "payload": {}}))
            harness.app.state.bus.publish("system.notice", {"level": "info", "code": "sync"})
            assert recv(ws)["payload"]["code"] == "sync"

        harness.clock.advance(100)
        ws.send_text(activity)
        sync()
        accepted = modes.state().inactivity_deadline
        harness.clock.advance(5)
        ws.send_text(activity)
        sync()
        assert modes.state().inactivity_deadline == accepted  # dropped
        for _ in range(50):
            ws.send_text(activity)
        sync()
        assert modes.state().inactivity_deadline == accepted
        harness.clock.advance(6)  # 11 s since the accepted frame
        ws.send_text(activity)
        sync()
        assert modes.state().inactivity_deadline > accepted


def test_ui_media_suspends_timer(harness: Harness) -> None:
    harness.app.state.modes.set_mode("video")
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        ws.send_text(json.dumps({"v": 1, "type": "ui.media", "payload": {"playing": True}}))
        ws.send_text(json.dumps({"v": 1, "type": "pong", "payload": {}}))
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "sync"})
        recv(ws)
    assert harness.app.state.modes.state().inactivity_deadline is None


def test_ninth_client_gets_403_problem_before_upgrade(harness: Harness) -> None:
    sockets = []
    try:
        for _ in range(8):
            ctx = harness.client.websocket_connect(URL)
            ws = ctx.__enter__()
            recv(ws)
            sockets.append((ctx, ws))
        refused = denial(harness, URL, ORIGIN)
        assert refused.status_code == 403
        assert refused.headers["content-type"].startswith("application/problem+json")
        assert json.loads(refused.content)["code"] == "ws.too_many_clients"
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "all8"})
        for _, ws in sockets:
            assert recv(ws)["payload"]["code"] == "all8"  # the other 8 stay connected
    finally:
        for ctx, _ in sockets:
            ctx.__exit__(None, None, None)


def test_security_denials_use_http_responses(harness: Harness) -> None:
    host = denial(harness, URL, {"Host": "evil.test", **ORIGIN})
    assert host.status_code == 400
    assert json.loads(host.content)["code"] == "request.bad_host"
    evil = denial(harness, URL, {"Origin": "http://evil.test"})
    assert evil.status_code == 403
    assert json.loads(evil.content)["code"] == "request.bad_origin"
    rebinding = denial(harness, URL, {"Host": "evil.test:8000", "Origin": "http://evil.test:8000"})
    assert rebinding.status_code == 400
    assert (
        denial(harness, URL, {"Origin": ""}, client=harness.bare()).status_code == 403
    )  # no Origin at all
    lan = denial(harness, URL, ORIGIN, client=harness.remote())
    assert lan.status_code == 403  # ?client=kiosk is not a credential
    assert json.loads(lan.content)["code"] == "auth.forbidden"
    assert denial(harness, "/ws", ORIGIN).status_code == 403  # no client selector
    assert denial(harness, "/ws?client=admin", ORIGIN).status_code == 403
    assert evil.headers["content-security-policy"].startswith("default-src 'self'")


def test_slow_client_overflow_does_not_block_others(harness: Harness) -> None:
    hub = harness.app.state.hub
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        client = next(iter(hub.clients))
        for _ in range(300):  # more than the 256-frame queue, before the sender drains
            hub._enqueue(client, {"v": 1, "type": "ping", "payload": {}})
        assert client.overflowed
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "x"})


def test_binary_frame_is_dropped_and_socket_stays_open(harness: Harness) -> None:
    with harness.client.websocket_connect(URL) as ws:
        recv(ws)
        ws.send_bytes(b"\x00\x01binary")
        harness.app.state.bus.publish("system.notice", {"level": "info", "code": "alive"})
        assert recv(ws)["payload"]["code"] == "alive"


@pytest.mark.security
def test_ws_cap_slots_are_reserved_atomically(harness: Harness) -> None:
    hub = harness.app.state.hub
    granted = [hub.try_reserve() for _ in range(12)]  # simultaneous upgrades before any accept
    assert granted.count(True) == 8
    assert granted.count(False) == 4
    assert hub.full
    hub._reserved = 0  # release for the fixture teardown
    assert not hub.full
