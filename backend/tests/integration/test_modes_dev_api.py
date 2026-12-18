"""Mode API and dev simulator over REST (US-005, US-006, US-009)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from backend.tests.conftest import Harness

pytestmark = [pytest.mark.integration, pytest.mark.offline]


def events(harness: Harness, kind: str) -> list[dict[str, Any]]:
    log: list[dict[str, Any]] = harness.app.state.test_events
    return [e["payload"] for e in log if e["type"] == kind]


@pytest.fixture(autouse=True)
def capture(harness: Harness) -> None:
    harness.app.state.test_events = []
    harness.app.state.bus.subscribe(lambda env: harness.app.state.test_events.append(env.to_dict()))


def test_set_mode_returns_state_and_publishes_event(harness: Harness) -> None:
    response = harness.client.put("/api/v1/mode", json={"mode": "music", "reason": "touch"})
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "music"
    assert body["base"] == "photo_frame"
    assert body["inactivity_deadline"] is not None
    assert events(harness, "mode.changed") == [
        {"mode": "music", "previous": "photo_frame", "reason": "touch", "stack": []}
    ]
    assert harness.client.get("/api/v1/mode").json()["mode"] == "music"


def test_same_mode_no_event_unknown_mode_422_alert_409(harness: Harness) -> None:
    harness.client.put("/api/v1/mode", json={"mode": "music"})
    harness.app.state.test_events.clear()
    assert harness.client.put("/api/v1/mode", json={"mode": "music"}).status_code == 200
    assert events(harness, "mode.changed") == []
    bad = harness.client.put("/api/v1/mode", json={"mode": "smart_home"})
    assert bad.status_code == 422
    assert "photo_frame" in bad.json()["errors"][0]["message"]
    assert harness.client.get("/api/v1/mode").json()["mode"] == "music"
    alert = harness.client.put("/api/v1/mode", json={"mode": "reminder_alert"})
    assert alert.status_code == 409
    assert harness.client.get("/api/v1/mode").json()["mode"] == "music"


def test_home_and_cycle(harness: Harness) -> None:
    seen = [harness.client.post("/api/v1/mode/cycle").json()["mode"] for _ in range(4)]
    assert seen == ["music", "video", "ask", "photo_frame"]
    harness.client.put("/api/v1/mode", json={"mode": "quiz"})
    assert harness.client.post("/api/v1/mode/home").json()["mode"] == "photo_frame"


def test_cycle_blocked_during_alert(harness: Harness) -> None:
    harness.client.put("/api/v1/mode", json={"mode": "video"})
    harness.app.state.modes.enter_alert()
    response = harness.client.post("/api/v1/mode/cycle")
    assert response.status_code == 409
    assert response.json()["code"] == "mode.cycle_blocked"
    assert harness.client.get("/api/v1/mode").json()["stack"] == ["video"]
    changed = harness.client.put("/api/v1/mode", json={"mode": "music"})
    assert changed.status_code == 409
    assert changed.json()["params"] == {"from": "reminder_alert", "to": "music"}
    harness.app.state.modes.resolve_alert()
    assert harness.client.get("/api/v1/mode").json()["mode"] == "video"


def test_mode_api_cannot_change_settings(harness: Harness) -> None:
    before = harness.client.get("/api/v1/settings").json()
    harness.client.put("/api/v1/mode", json={"mode": "admin", "reason": "admin"})
    assert harness.client.get("/api/v1/settings").json() == before
    assert harness.client.get("/api/v1/mode").json()["mode"] == "admin"


def test_inactivity_via_sim_clock_and_media_hook(harness: Harness) -> None:
    harness.app.state.settings.modes.inactivity_timeout_minutes = 2
    harness.client.put("/api/v1/mode", json={"mode": "video"})
    assert (
        harness.client.put("/api/v1/dev/sim/media-playing", json={"playing": True}).status_code
        == 204
    )
    state = harness.client.get("/api/v1/mode").json()
    assert state["inactivity_deadline"] is None
    assert state["media_playing"] is True
    harness.clock.advance(600)
    assert harness.app.state.modes.check_inactivity() is False
    harness.client.put("/api/v1/dev/sim/media-playing", json={"playing": False})
    harness.clock.advance(125)
    assert harness.app.state.modes.check_inactivity() is True
    assert harness.client.get("/api/v1/mode").json()["mode"] == "photo_frame"
    assert events(harness, "mode.changed")[-1]["reason"] == "inactivity"


def test_get_requests_are_not_activity_but_writes_are(harness: Harness) -> None:
    harness.client.put("/api/v1/mode", json={"mode": "music"})
    first = harness.client.get("/api/v1/mode").json()["inactivity_deadline"]
    harness.clock.advance(60)
    assert harness.client.get("/api/v1/mode").json()["inactivity_deadline"] == first
    harness.client.put("/api/v1/mode", json={"mode": "music"})  # no-op change still counts
    assert harness.client.get("/api/v1/mode").json()["inactivity_deadline"] != first


def test_sim_button_publishes_button_pressed(harness: Harness) -> None:
    assert harness.client.post("/api/v1/dev/sim/buttons/mode").status_code == 202
    harness.clock.advance(1)
    assert (
        harness.client.post(
            "/api/v1/dev/sim/buttons/snooze_done", json={"press": "long"}
        ).status_code
        == 202
    )
    first, second = events(harness, "button.pressed")
    assert (first["button"], first["press"], first["source"]) == ("mode", "short", "mock")
    assert (second["button"], second["press"]) == ("snooze_done", "long")
    assert harness.client.get("/api/v1/mode").json()["mode"] == "photo_frame"  # MODE is inert in P1
    assert harness.client.post("/api/v1/dev/sim/buttons/toaster").status_code == 404
    assert (
        harness.client.post(
            "/api/v1/dev/sim/buttons/mode",
            content='{"press":"short"}',
            headers={"Content-Type": "text/plain"},
        ).status_code
        == 415
    )
    assert (
        harness.client.post("/api/v1/dev/sim/buttons/mode", json={"press": "double"}).status_code
        == 422
    )


def test_sim_sensors_flip_health(harness: Harness) -> None:
    assert harness.client.post("/api/v1/dev/sim/sensors", json={}).status_code == 422
    assert (
        harness.client.post(
            "/api/v1/dev/sim/sensors", json={"pir_motion": True, "light_lux": 80}
        ).status_code
        == 202
    )
    subsystems = harness.client.get("/api/v1/health").json()["subsystems"]
    assert subsystems["pir"] == "ok"
    assert subsystems["light"] == "ok"
    assert [e for e in events(harness, "health.changed") if e["subsystem"] == "pir"] == [
        {"subsystem": "pir", "status": "ok"}
    ]
    assert events(harness, "capabilities.changed")
    assert harness.client.post("/api/v1/dev/sim/sensors", json={"light_lux": -1}).status_code == 422
    assert (
        harness.client.post(
            "/api/v1/dev/sim/sensors", content="{}", headers={"Content-Type": "text/plain"}
        ).status_code
        == 415
    )


def test_sim_clock(harness: Harness) -> None:
    response = harness.client.put("/api/v1/dev/sim/clock", json={"offset_seconds": 3600})
    assert response.status_code == 200
    now = datetime.fromisoformat(response.json()["now"].replace("Z", "+00:00"))
    assert abs(now - (datetime.now(UTC) + timedelta(hours=1))) < timedelta(seconds=30)
    target = "2030-01-01T00:00:00Z"
    got = harness.client.put("/api/v1/dev/sim/clock", json={"set_to": target}).json()["now"]
    assert got.startswith("2030-01-01T00:00")
    assert (
        harness.client.put(
            "/api/v1/dev/sim/clock", json={"offset_seconds": 1, "set_to": target}
        ).status_code
        == 422
    )
    assert (
        harness.client.put("/api/v1/dev/sim/clock", json={"set_to": "yesterday"}).status_code == 422
    )
    assert (
        harness.client.put("/api/v1/dev/sim/clock", json={"offset_seconds": 0}).status_code == 200
    )


def test_dev_routes_require_kiosk_and_json(harness: Harness) -> None:
    assert (
        harness.client.put(
            "/api/v1/dev/sim/clock", json={}, headers={"X-FC-Client": ""}
        ).status_code
        == 401
    )
    assert (
        harness.remote()
        .put(
            "/api/v1/dev/sim/clock",
            json={},
            headers={"X-FC-Client": "kiosk", "Origin": "http://127.0.0.1:8000"},
        )
        .status_code
        == 401
    )
    assert (
        harness.client.put(
            "/api/v1/dev/sim/clock", content="{}", headers={"Content-Type": "text/plain"}
        ).status_code
        == 415
    )


@pytest.mark.security
@pytest.mark.parametrize("claimed", ["admin", "voice", "button"])
def test_kiosk_cannot_spoof_privileged_reason(harness: Harness, claimed: str) -> None:
    response = harness.client.put("/api/v1/mode", json={"mode": "music", "reason": claimed})
    assert response.status_code == 200
    assert events(harness, "mode.changed")[-1]["reason"] == "touch"
    harness.client.put("/api/v1/mode", json={"mode": "video", "reason": "api"})
    assert events(harness, "mode.changed")[-1]["reason"] == "api"
