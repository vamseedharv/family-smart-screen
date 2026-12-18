"""US-005 mode state machine and US-006 inactivity return (black box, dev hooks simClock / simMediaPlaying).

reminder_alert internals (priority, cycle-blocked while alerting, inactivity exemption) are covered
in-process by backend-engineer (ADR-028 D5); QA asserts only what is reachable: setMode(reminder_alert) = 409.
"""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import pytest

from qa_support import MODES, Backend, recv_until, ws_connect

pytestmark = [pytest.mark.integration]
REACHABLE = [m for m in MODES if m != "reminder_alert"]


def dt(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def set_mode(b: Backend, mode: str) -> Any:
    return b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": mode})


# ------------------------------------------------------------------------- US-005
@pytest.mark.offline
def test_t005_f01_boot_state_is_photo_frame(reset_dev: Backend) -> None:
    state = reset_dev.kiosk("GET", "/api/v1/mode").json()
    assert state["mode"] == "photo_frame" and state["base"] == "photo_frame"
    assert state["stack"] == []
    assert state["inactivity_deadline"] is None


@pytest.mark.offline
@pytest.mark.parametrize("mode", REACHABLE)
def test_t005_f09_every_reachable_mode_can_be_set(reset_dev: Backend, mode: str) -> None:
    r = set_mode(reset_dev, mode)
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == mode
    assert reset_dev.kiosk("GET", "/api/v1/mode").json()["mode"] == mode


@pytest.mark.offline
def test_t005_f02_set_music_publishes_mode_changed_quickly(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        t0 = time.perf_counter()
        r = set_mode(b, "music")
        ev = recv_until(ws, "mode.changed", timeout=2)
        elapsed = time.perf_counter() - t0
    assert r.status_code == 200 and r.json()["mode"] == "music"
    assert ev["payload"]["mode"] == "music" and ev["payload"]["previous"] == "photo_frame"
    assert ev["payload"]["reason"] in {"api", "touch"}
    assert elapsed <= 0.5, (
        f"mode.changed took {elapsed:.3f}s (AC: published within 100 ms of the cause)"
    )


@pytest.mark.offline
def test_t005_f03_same_mode_is_a_noop_without_event(reset_dev: Backend) -> None:
    b = reset_dev
    set_mode(b, "music")
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        r = set_mode(b, "music")
        assert r.status_code == 200 and r.json()["mode"] == "music"
        with pytest.raises(TimeoutError):
            recv_until(ws, "mode.changed", timeout=1.0)


@pytest.mark.offline
@pytest.mark.parametrize("bad", ["smart_home", "Music", "", "photo-frame", "../etc"])
def test_t005_f04_unknown_mode_422_names_allowed_modes_state_unchanged(
    reset_dev: Backend, bad: str
) -> None:
    b = reset_dev
    set_mode(b, "music")
    r = set_mode(b, bad)
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "validation.failed"
    text = r.text
    for m in MODES:
        assert m in text, f"422 must name the allowed modes (missing {m})"
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "music"


@pytest.mark.offline
def test_t005_f05_reminder_alert_cannot_be_requested(reset_dev: Backend) -> None:
    b = reset_dev
    set_mode(b, "video")
    r = set_mode(b, "reminder_alert")
    assert r.status_code == 409
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "video"


@pytest.mark.offline
@pytest.mark.parametrize("mode", ["music", "video", "ask", "quiz", "admin"])
def test_t005_f06_go_home_returns_to_photo_frame(reset_dev: Backend, mode: str) -> None:
    b = reset_dev
    set_mode(b, mode)
    r = b.kiosk("POST", "/api/v1/mode/home")
    assert r.status_code == 200 and r.json()["mode"] == "photo_frame"
    again = b.kiosk("POST", "/api/v1/mode/home")
    assert again.status_code == 200 and again.json()["mode"] == "photo_frame", (
        "no-op when already home"
    )


@pytest.mark.offline
def test_t005_f08_cycle_order_and_admin_not_in_cycle(reset_dev: Backend) -> None:
    b = reset_dev
    seen = []
    for _ in range(5):
        r = b.kiosk("POST", "/api/v1/mode/cycle")
        assert r.status_code == 200, r.text
        seen.append(r.json()["mode"])
    assert seen == ["music", "video", "ask", "photo_frame", "music"]
    caps = b.kiosk("GET", "/api/v1/capabilities").json()
    assert caps["mode_cycle"] == ["photo_frame", "music", "video", "ask"]
    assert "admin" not in caps["mode_cycle"] and "reminder_alert" not in caps["mode_cycle"]


@pytest.mark.security
def test_t005_s01_admin_mode_is_not_an_admin_session(
    reset_dev: Backend, contract: dict[str, Any]
) -> None:
    b = reset_dev
    assert set_mode(b, "admin").status_code == 200
    failures = []
    for path, item in contract["paths"].items():
        if not path.startswith("/api/v1/admin/") or path == "/api/v1/admin/session":
            continue
        for method, op in item.items():
            if method not in {"get", "post", "put", "patch", "delete"}:
                continue
            if any("kioskClient" in sec for sec in op.get("security", [])):
                continue  # contract allows the kiosk itself (e.g. adminDiagnostics, metrics only)
            url = (
                path.replace("{member_id}", "1")
                .replace("{reminder_id}", "1")
                .replace("{question_id}", "1")
            )
            url = (
                url.replace("{schedule_id}", "1")
                .replace("{photo_id}", "1")
                .replace("{action}", "x")
            )
            url = url.replace("{media_item_id}", "1").replace("{backup_id}", "1")
            r = b.kiosk(method.upper(), url, json_payload={} if method != "get" else None)
            # 404 is acceptable while the route is not built yet (P3+); anything that answers must refuse.
            if r.status_code not in {401, 403, 404, 405}:
                failures.append(f"{op['operationId']}: {r.status_code}")
    assert not failures, "admin API reachable from Admin mode without a session:\n" + "\n".join(
        failures
    )


@pytest.mark.security
@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("GET", "/api/v1/mode", None),
        ("PUT", "/api/v1/mode", {"mode": "music"}),
        ("POST", "/api/v1/mode/cycle", None),
        ("POST", "/api/v1/mode/home", None),
    ],
)
def test_t005_s02_mode_api_is_kiosk_only(
    remote_client: Any, method: str, path: str, body: Any
) -> None:
    from qa_support import HOST, ORIGIN

    headers = {"Host": HOST, "Origin": ORIGIN, "X-FC-Client": "kiosk"}
    r = remote_client.request(method, path, headers=headers, json=body)
    assert r.status_code in {401, 403}
    r2 = remote_client.request(
        method,
        path,
        headers={**headers, "X-FC-Client": "admin", "Cookie": "fc_admin=forged"},
        json=body,
    )
    assert r2.status_code in {401, 403}, (
        "a phone admin cookie must not reach the mode API (PRD A-21)"
    )


@pytest.mark.security
def test_t005_s03_mode_calls_never_change_settings(reset_dev: Backend) -> None:
    b = reset_dev
    before = b.kiosk("GET", "/api/v1/settings").json()
    for mode in ("music", "admin", "video"):
        set_mode(b, mode)
        b.kiosk("POST", "/api/v1/mode/cycle")
        b.kiosk("POST", "/api/v1/mode/home")
        set_mode(b, "reminder_alert")
    assert b.kiosk("GET", "/api/v1/settings").json() == before


def test_t005_s03_privilege_ceiling_is_documented() -> None:
    from qa_support import REPO_ROOT

    arch = (
        (REPO_ROOT / "docs" / "architecture" / "ARCHITECTURE.md")
        .read_text(encoding="utf-8")
        .lower()
    )
    spec = (
        (REPO_ROOT / "docs" / "architecture" / "api" / "openapi.yaml")
        .read_text(encoding="utf-8")
        .lower()
    )
    assert "privilege ceiling" in arch or "adr-023" in arch
    assert "kioskclient" in spec and "phone" in spec


# ------------------------------------------------------------------------- US-006 (simClock)
def shift(b: Backend, seconds: int) -> None:
    r = b.kiosk("PUT", "/api/v1/dev/sim/clock", json_payload={"offset_seconds": seconds})
    assert r.status_code == 200, r.text


@pytest.mark.offline
def test_t006_f01_default_30_minutes_returns_music_to_photo_frame(reset_dev: Backend) -> None:
    b = reset_dev
    set_mode(b, "music")
    deadline = dt(b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"])
    now = dt(
        b.kiosk("PUT", "/api/v1/dev/sim/clock", json_payload={"offset_seconds": 0}).json()["now"]
    )
    assert 29 * 60 <= (deadline - now).total_seconds() <= 30 * 60 + 5
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        shift(b, 29 * 60)
        time.sleep(1.5)
        assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "music", "not before the timeout"
        shift(b, 31 * 60)
        ev = recv_until(ws, "mode.changed", timeout=15)
    assert ev["payload"]["mode"] == "photo_frame" and ev["payload"]["reason"] == "inactivity"
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "photo_frame"


@pytest.mark.offline
def test_t006_f02_activity_resets_timer_and_f05_photo_frame_does_not_return_to_itself(
    fresh_backend: Any,
) -> None:
    b = fresh_backend(env={"FC_MODES__INACTIVITY_TIMEOUT_MINUTES": "2"})
    set_mode(b, "video")
    shift(b, 90)  # touch at 1:30
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "video"})  # kiosk REST call = activity
    shift(b, 180)  # 3:00 since start, 1:30 since the touch
    time.sleep(1.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "video"
    shift(b, 240)  # beyond 1:30 + 2:00
    deadline = time.monotonic() + 15
    while (
        time.monotonic() < deadline
        and b.kiosk("GET", "/api/v1/mode").json()["mode"] != "photo_frame"
    ):
        time.sleep(0.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "photo_frame"
    with ws_connect(b) as ws:  # F05: expiry in the base mode publishes nothing
        recv_until(ws, "state.snapshot")
        shift(b, 3600)
        with pytest.raises(TimeoutError):
            recv_until(ws, "mode.changed", timeout=2)
    assert b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"] is None


@pytest.mark.offline
def test_t006_f06_f07_media_playing_suspends_timer(reset_dev: Backend) -> None:
    b = reset_dev
    set_mode(b, "video")
    assert (
        b.kiosk("PUT", "/api/v1/dev/sim/media-playing", json_payload={"playing": True}).status_code
        == 204
    )
    state = b.kiosk("GET", "/api/v1/mode").json()
    assert state["inactivity_deadline"] is None and state["media_playing"] is True
    shift(b, 600)
    time.sleep(1.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "video", (
        "playing media counts as activity for 10 min"
    )
    b.kiosk("PUT", "/api/v1/dev/sim/media-playing", json_payload={"playing": False})
    state = b.kiosk("GET", "/api/v1/mode").json()
    assert state["inactivity_deadline"] is not None and state["media_playing"] is False
    shift(b, 600 + 31 * 60)
    deadline = time.monotonic() + 15
    while (
        time.monotonic() < deadline
        and b.kiosk("GET", "/api/v1/mode").json()["mode"] != "photo_frame"
    ):
        time.sleep(0.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "photo_frame"


@pytest.mark.offline
def test_t006_f08_admin_mode_times_out_to_photo_frame(reset_dev: Backend) -> None:
    b = reset_dev
    set_mode(b, "admin")
    assert b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"] is not None
    shift(b, 31 * 60)
    deadline = time.monotonic() + 15
    while (
        time.monotonic() < deadline
        and b.kiosk("GET", "/api/v1/mode").json()["mode"] != "photo_frame"
    ):
        time.sleep(0.5)
    assert b.kiosk("GET", "/api/v1/mode").json()["mode"] == "photo_frame"
