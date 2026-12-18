"""US-004: WebSocket bus and its security criteria (T-004-F01..F08, S01..S05, T-011-S04).

Expected behaviour: websocket-events.md v0.2.2, ADR-028 D3 (denial body) and D4 (ui.activity overflow).
"""

from __future__ import annotations

import json
import random
import re
import time
from datetime import datetime
from typing import Any

import jsonschema
import pytest

from qa_support import (
    HOST,
    ORIGIN,
    Backend,
    drain,
    problem_code,
    raw_ws_handshake,
    recv_json,
    recv_until,
    ws_connect,
)

pytestmark = [pytest.mark.integration]
ULID = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")
CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"


def frame(type_: str, payload: dict[str, Any]) -> str:
    return json.dumps(
        {
            "v": 1,
            "type": type_,
            "id": "".join(random.choice(CROCKFORD) for _ in range(26)),  # noqa: S311
            "ts": datetime.now().astimezone().isoformat(),
            "payload": payload,
        }
    )


def assert_envelope(f: dict[str, Any]) -> None:
    assert f["v"] == 1
    assert re.fullmatch(r"[a-z_]+\.[a-z_.]+|ping|pong|hello", f["type"]), f["type"]
    assert ULID.match(f["id"]), f["id"]
    assert isinstance(f["seq"], int) and f["seq"] >= 0
    assert f["boot_id"]
    datetime.fromisoformat(f["ts"].replace("Z", "+00:00"))
    assert isinstance(f["payload"], dict)


def snapshot_validator(contract: dict[str, Any]) -> jsonschema.Draft202012Validator:
    schema = {"$ref": "#/components/schemas/StateSnapshot", "components": contract["components"]}
    return jsonschema.Draft202012Validator(schema)


# ----------------------------------------------------------------------- F01 / F02
@pytest.mark.offline
def test_t004_f02_first_frame_is_snapshot_matching_rest(
    reset_dev: Backend, contract: dict[str, Any]
) -> None:
    b = reset_dev
    assert b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"}).status_code == 200
    with ws_connect(b) as ws:
        first = recv_json(ws)
    assert first["type"] == "state.snapshot"
    assert_envelope(first)
    snapshot_validator(contract).validate(first["payload"])
    assert first["payload"]["mode"]["mode"] == "music"
    rest = b.kiosk("GET", "/api/v1/state").json()
    assert rest["mode"]["mode"] == first["payload"]["mode"]["mode"]
    assert rest["boot_id"] == first["payload"]["boot_id"] == first["boot_id"]
    assert set(rest) == set(first["payload"])


@pytest.mark.offline
def test_t004_f02_snapshot_on_every_reconnect_with_new_mode(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        assert recv_json(ws)["type"] == "state.snapshot"
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "video"})
    with ws_connect(b) as ws:
        first = recv_json(ws)
    assert first["type"] == "state.snapshot" and first["payload"]["mode"]["mode"] == "video"


@pytest.mark.offline
def test_t004_f01_events_are_enveloped_and_fast(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        lat = []
        last_seq = 0
        for mode in ["music", "photo_frame"] * 10:
            t0 = time.perf_counter()
            r = b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": mode})
            assert r.status_code == 200, r.text
            ev = recv_until(ws, "mode.changed", timeout=2)
            lat.append(time.perf_counter() - t0)
            assert_envelope(ev)
            assert ev["seq"] > last_seq
            last_seq = ev["seq"]
            assert ev["payload"]["mode"] == mode
            assert set(ev["payload"]) >= {"mode", "previous", "reason", "stack"}
        lat.sort()
        assert lat[int(0.95 * len(lat)) - 1] <= 0.2 * 1.0 + 0.0, f"p95 {lat[18]:.3f}s"
        assert lat[-1] <= 1.0


@pytest.mark.offline
def test_t004_f05_two_clients_receive_identical_frames(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as a, ws_connect(b) as c:
        recv_until(a, "state.snapshot")
        recv_until(c, "state.snapshot")
        b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
        ea, ec = recv_until(a, "mode.changed"), recv_until(c, "mode.changed")
    assert (ea["id"], ea["seq"], ea["boot_id"]) == (ec["id"], ec["seq"], ec["boot_id"])


# ----------------------------------------------------------------------- F06 / F07
@pytest.mark.offline
def test_t004_f06_malformed_frames_are_dropped_connection_survives(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        for bad in [
            "not json",
            "[]",
            "{}",
            '{"v":1,"type":"nope.nope","id":"x","ts":"x","payload":{}}',
            "\x00" * 10,
        ]:
            ws.send(bad)
        ws.send(b"\x01\x02\x03")
        b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
        assert recv_until(ws, "mode.changed")["payload"]["mode"] == "music"
    assert any("warn" in ln.lower() for ln in b.logs().splitlines()[-200:]), (
        "dropped frames log a WARNING"
    )


@pytest.mark.offline
def test_t004_f06_more_than_20_invalid_frames_per_minute_closes_only_that_socket(
    reset_dev: Backend,
) -> None:
    b = reset_dev
    with ws_connect(b) as bad, ws_connect(b) as good:
        recv_until(bad, "state.snapshot")
        recv_until(good, "state.snapshot")
        closed = None
        for _ in range(40):
            try:
                bad.send("garbage")
            except Exception as exc:
                closed = exc
                break
        try:
            while closed is None:
                bad.recv(timeout=3)
        except Exception as exc:
            closed = exc
        rcvd = getattr(closed, "rcvd", None)
        assert rcvd is not None and rcvd.code == 1008, f"expected close 1008, got {closed!r}"
        b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
        assert recv_until(good, "mode.changed")["payload"]["mode"] == "music"


@pytest.mark.offline
@pytest.mark.parametrize("mode", ["music", "video"])
def test_t004_f07_commands_over_ws_have_no_effect(reset_dev: Backend, mode: str) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        for t in ("mode.set", "mode.changed", "setMode", "settings.changed", "reminder.alert"):
            ws.send(frame(t, {"mode": mode}))
        ws.send(
            frame("ui.activity", {"mode": mode})
        )  # unknown field in a known frame: invalid, no effect
        time.sleep(0.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "photo_frame"


@pytest.mark.offline
def test_t004_a2_ui_activity_rate_limit_drop_silently(reset_dev: Backend) -> None:
    """ADR-028 D4: first accepted, then max 1 per 10 s; extras dropped, never counted as invalid."""
    b = reset_dev
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
    d0 = b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"]
    assert d0 is not None
    time.sleep(1.2)
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        ws.send(frame("ui.activity", {"kind": "touch"}))
        time.sleep(0.5)
        d1 = b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"]
        assert d1 > d0, "first ui.activity must reset the timer"
        time.sleep(1.2)
        for _ in range(50):
            ws.send(frame("ui.activity", {"kind": "touch"}))
        time.sleep(0.5)
        d2 = b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"]
        assert d2 == d1, "frames inside the 10 s window must not reset the timer"
        b.kiosk("POST", "/api/v1/mode/home")
        assert recv_until(ws, "mode.changed")["payload"]["mode"] == "photo_frame", (
            "socket still open after 50 extras"
        )
        b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
        time.sleep(11)
        ws.send(frame("ui.activity", {"kind": "touch"}))
        time.sleep(0.5)
        d3 = b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"]
        assert d3 is not None and d3 > d2, "after 10 s the next ui.activity is accepted"


# ----------------------------------------------------------------------- security
@pytest.mark.security
def test_t004_s01_cross_site_origin_refused(dev_backend: Backend) -> None:
    status, _, body = raw_ws_handshake(
        dev_backend.port, "/ws?client=kiosk", {"Origin": "http://evil.test"}
    )
    assert status == 403 and problem_code(body) == "request.bad_origin"


@pytest.mark.security
def test_t004_s05_missing_origin_refused(dev_backend: Backend) -> None:
    status, _, body = raw_ws_handshake(dev_backend.port, "/ws?client=kiosk", {})
    assert status == 403 and problem_code(body) == "request.bad_origin"


@pytest.mark.security
@pytest.mark.parametrize("host", ["evil.test", "evil.test:8000", "127.0.0.1:1"])
def test_t004_s02_wrong_host_refused(dev_backend: Backend, host: str) -> None:
    status, _, body = raw_ws_handshake(
        dev_backend.port, "/ws?client=kiosk", {"Origin": ORIGIN}, host=host
    )
    assert status == 400 and problem_code(body) == "request.bad_host"


@pytest.mark.security
def test_t004_s02_rebinding_shape_refused(dev_backend: Backend) -> None:
    status, _, _ = raw_ws_handshake(
        dev_backend.port,
        "/ws?client=kiosk",
        {"Origin": "http://evil.test:8000"},
        host="evil.test:8000",
    )
    assert status == 400


@pytest.mark.security
@pytest.mark.parametrize("query", ["client=kiosk", "client=admin", "", "client=other"])
def test_t004_s03_non_loopback_peer_refused(remote_client: Any, query: str) -> None:
    from starlette.testclient import WebSocketDenialResponse

    with pytest.raises(WebSocketDenialResponse) as exc:
        with remote_client.websocket_connect(
            f"/ws?{query}", headers={"Origin": ORIGIN, "Host": HOST}
        ):
            pass
    assert exc.value.status_code == 403


@pytest.mark.security
def test_t004_s03_default_deny_without_kiosk_or_admin_credentials(dev_backend: Backend) -> None:
    for q in ("", "?client=admin", "?client=bogus"):
        status, _, body = raw_ws_handshake(dev_backend.port, "/ws" + q, {"Origin": ORIGIN})
        assert status == 403, (q, status)
        assert problem_code(body) == "auth.forbidden"


@pytest.mark.security
def test_t004_s04_oversize_frame_closes_1009(reset_dev: Backend) -> None:
    with ws_connect(reset_dev) as ws:
        recv_until(ws, "state.snapshot")
        ws.send("a" * 70_000)
        with pytest.raises(Exception) as exc:  # noqa: PT011
            for _ in range(5):
                ws.recv(timeout=5)
        assert exc.value.rcvd.code == 1009  # type: ignore[attr-defined]


@pytest.mark.security
def test_t004_s04_ninth_client_refused_at_http_level(reset_dev: Backend) -> None:
    b = reset_dev
    sockets = []
    try:
        for _ in range(8):
            ws = ws_connect(b)
            recv_until(ws, "state.snapshot")
            sockets.append(ws)
        status, headers, body = raw_ws_handshake(b.port, "/ws?client=kiosk", {"Origin": ORIGIN})
        assert status == 403
        assert headers.get("content-type", "").startswith("application/problem+json")
        assert problem_code(body) == "ws.too_many_clients"
        # the 8 stay connected and keep receiving
        b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
        for ws in sockets:
            assert recv_until(ws, "mode.changed")["payload"]["mode"] == "music"
    finally:
        for ws in sockets:
            ws.close()
    time.sleep(0.5)
    with ws_connect(b) as again:  # slot is free again
        assert recv_json(again)["type"] == "state.snapshot"


@pytest.mark.security
def test_t004_unauthenticated_refusal_does_not_reveal_client_count(reset_dev: Backend) -> None:
    """ADR-028 D1: auth is checked before the cap, so a bad Origin gets 403 bad_origin, never too_many_clients."""
    status, _, body = raw_ws_handshake(
        reset_dev.port, "/ws?client=kiosk", {"Origin": "http://evil.test"}
    )
    assert problem_code(body) != "ws.too_many_clients" and status == 403


# ----------------------------------------------------------------------- /internal/voice (T-011-S04)
@pytest.mark.security
def test_t011_s04_internal_voice_trust_rules(dev_backend: Backend) -> None:
    b = dev_backend
    tok = b.internal_token
    path = "/internal/voice"
    assert (
        raw_ws_handshake(b.port, path, {"Authorization": f"Bearer {tok}", "Origin": ORIGIN})[0]
        == 403
    )
    assert raw_ws_handshake(b.port, path, {})[0] == 403
    assert raw_ws_handshake(b.port, path, {"Authorization": "Bearer wrong"})[0] == 403
    assert raw_ws_handshake(b.port, path, {"Authorization": f"Basic {tok}"})[0] == 403
    assert raw_ws_handshake(b.port, f"{path}?token={tok}", {})[0] == 403
    assert raw_ws_handshake(b.port, f"{path}?token={tok}", {"Authorization": f"Bearer {tok}"})[
        0
    ] in {101, 403}
    hdr = {"Authorization": f"Bearer {tok}"}
    with ws_connect(b, path=path, origin=None, additional_headers=hdr) as first:
        with ws_connect(b, path=path, origin=None, additional_headers=hdr):
            with pytest.raises(Exception):  # noqa: B017, PT011
                for _ in range(10):
                    first.recv(timeout=3)  # first connection is replaced -> closed
    assert "WARNING" in b.logs() or "warning" in b.logs().lower()
    assert tok not in b.logs()


def test_t011_s04_constant_time_compare_is_used() -> None:
    from qa_support import REPO_ROOT

    hits = [
        p
        for p in (REPO_ROOT / "backend").rglob("*.py")
        if "compare_digest" in p.read_text(encoding="utf-8")
    ]
    assert hits, "token comparison must use hmac.compare_digest (SEC-06)"
    assert drain  # keep import used for helpers shared with other modules
