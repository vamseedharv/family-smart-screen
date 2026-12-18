"""REST behaviour: health, capabilities, integrations, state, settings, trust boundary, errors
(US-001, US-009, US-010; ADR-017, ADR-028)."""

from __future__ import annotations

import pytest

from backend.tests.conftest import KIOSK_HEADERS, Harness

pytestmark = [pytest.mark.integration, pytest.mark.offline]

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
    "media-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)


def test_health_full_body_for_loopback_degraded_without_ollama(harness: Harness) -> None:
    response = harness.client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["db"] == "ok"
    assert body["hardware_profile"] == "mock"
    assert body["subsystems"]["ollama"] == "absent"
    assert set(body["subsystems"]) == {
        "buttons",
        "audio_out",
        "mic",
        "pir",
        "light",
        "display",
        "voice",
        "ollama",
        "scheduler",
    }
    assert body["subsystems"]["scheduler"] == "ok"
    assert set(body["integrations"].values()) == {"disabled"}
    assert len(body["integrations"]) == 8
    assert body["version"]
    assert body["boot_id"] == harness.app.state.bus.boot_id


def test_health_ok_when_ollama_runs_and_optional_devices_absent(harness: Harness) -> None:
    harness.app.state.health.ollama.status = "ok"
    body = harness.client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["subsystems"]["pir"] == "absent"
    assert body["subsystems"]["voice"] == "absent"


def test_health_degraded_when_a_subsystem_is_degraded(harness: Harness) -> None:
    harness.app.state.health.ollama.status = "ok"
    harness.app.state.hardware.buttons_status = "degraded"
    assert harness.client.get("/api/v1/health").json()["status"] == "degraded"


def test_health_is_trimmed_for_non_loopback_and_ignores_proxy_headers(harness: Harness) -> None:
    remote = harness.remote()
    response = remote.get("/api/v1/health", headers={"X-Forwarded-For": "127.0.0.1"})
    assert response.status_code == 200
    assert set(response.json()) == {"status"}
    assert response.json()["status"] in {"ok", "degraded"}


def test_capabilities_integrations_state_settings(harness: Harness) -> None:
    caps = harness.client.get("/api/v1/capabilities").json()
    assert caps["mode_cycle"] == ["photo_frame", "music", "video", "ask"]
    assert set(caps["integrations"].values()) == {False}
    assert caps["modes"]["admin"] is False
    integrations = harness.client.get("/api/v1/integrations").json()
    assert len(integrations) == 8
    assert integrations[0] == {
        "name": "google_photos",
        "approval_id": "C1",
        "status": "disabled",
        "available": False,
        "reason": "not_approved",
    }
    state = harness.client.get("/api/v1/state").json()
    assert state["mode"]["mode"] == "photo_frame"
    assert state["boot_id"] == harness.app.state.bus.boot_id
    assert state["active_alerts"] == []
    settings = harness.client.get("/api/v1/settings").json()
    assert settings["modes"]["inactivity_timeout_minutes"] == 30
    assert settings["slideshow"]["interval_seconds"] == 10
    assert "secret_key" not in str(settings)
    assert "data_dir" not in settings


def test_kiosk_routes_reject_missing_header_and_non_loopback(harness: Harness) -> None:
    anonymous = harness.client.get("/api/v1/mode", headers={"X-FC-Client": ""})
    assert anonymous.status_code == 401
    assert anonymous.json()["code"] == "auth.required"
    assert anonymous.headers["content-type"].startswith("application/problem+json")
    lan = harness.remote().get("/api/v1/mode", headers=KIOSK_HEADERS)
    assert lan.status_code == 401


def test_host_header_is_checked_first(harness: Harness) -> None:
    for headers in ({"Host": "evil.test"}, {"Host": "evil.test:8000"}):
        response = harness.client.get("/api/v1/health", headers=headers)
        assert response.status_code == 400
        assert response.json()["code"] == "request.bad_host"
    rebinding = harness.client.post(
        "/api/v1/mode/cycle",
        headers={
            "Host": "evil.test:8000",
            "Origin": "http://evil.test:8000",
            "X-FC-Client": "kiosk",
        },
    )
    assert rebinding.status_code == 400


def test_origin_required_on_state_changing_requests(harness: Harness) -> None:
    no_origin = {"X-FC-Client": "kiosk", "Origin": ""}
    for method in ("post", "put", "patch", "delete"):
        response = getattr(harness.client, method)("/api/v1/mode/cycle", headers=no_origin)
        assert response.status_code == 403, method
        assert response.json()["code"] == "request.bad_origin"
    evil = harness.client.post("/api/v1/mode/cycle", headers={"Origin": "http://evil.test"})
    assert evil.status_code == 403
    referer = harness.client.post(
        "/api/v1/mode/cycle", headers={"Origin": "", "Referer": "http://127.0.0.1:8000/page"}
    )
    assert referer.status_code == 200


def test_origin_beats_auth_and_auth_beats_content_type_and_size(harness: Harness) -> None:
    anonymous = {"X-FC-Client": "", "Origin": "http://127.0.0.1:8000"}
    bad = harness.client.put(
        "/api/v1/mode", content=b"x" * 70_000, headers={**anonymous, "Content-Type": "text/plain"}
    )
    assert bad.status_code == 401
    no_origin = harness.client.put(
        "/api/v1/mode", content=b"{}", headers={"Origin": "", "Content-Type": "text/plain"}
    )
    assert no_origin.status_code == 403


def test_json_only_size_and_schema_order(harness: Harness) -> None:
    put = harness.client.put
    assert (
        put(
            "/api/v1/mode", content='{"mode":"music"}', headers={"Content-Type": "text/plain"}
        ).status_code
        == 415
    )
    form = put(
        "/api/v1/mode",
        content="mode=music",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert form.status_code == 415
    assert form.json()["code"] == "request.unsupported_media_type"
    big = put(
        "/api/v1/mode",
        content=b'{"mode":"music","reason":"' + b"a" * 66_000 + b'"}',
        headers={"Content-Type": "application/json"},
    )
    assert big.status_code == 413
    assert big.json()["code"] == "request.too_large"
    extra = put("/api/v1/mode", json={"mode": "music", "evil": 1})
    assert extra.status_code == 422
    assert extra.json()["code"] == "validation.failed"
    broken = put("/api/v1/mode", content="{nope", headers={"Content-Type": "application/json"})
    assert broken.status_code == 422


def test_no_cors_headers_and_security_headers_everywhere(harness: Harness) -> None:
    for response in (
        harness.client.get("/api/v1/health", headers={"Origin": "http://evil.test"}),
        harness.client.options(
            "/api/v1/mode",
            headers={"Origin": "http://evil.test", "Access-Control-Request-Method": "PUT"},
        ),
        harness.client.get("/api/v1/health", headers={"Host": "evil.test"}),
        harness.client.get("/api/v1/nope"),
        harness.client.get("/api/v1/mode", headers={"X-FC-Client": ""}),
    ):
        assert not any(k.lower().startswith("access-control-") for k in response.headers)
        assert response.headers["content-security-policy"] == CSP
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["referrer-policy"] == "no-referrer"
        assert response.headers["permissions-policy"] == (
            "microphone=(), camera=(), geolocation=(), usb=(), payment=()"
        )
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["x-request-id"]


def test_errors_are_problem_documents(harness: Harness) -> None:
    missing = harness.client.get("/api/v1/nothing")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/problem+json")
    assert missing.json()["code"] == "resource.not_found"
    wrong_method = harness.client.delete("/api/v1/health", headers=KIOSK_HEADERS)
    assert wrong_method.status_code == 405


def test_prod_surfaces_are_absent(prod_harness: Harness) -> None:
    client = prod_harness.client
    for path in (
        "/docs",
        "/redoc",
        "/openapi.json",
        "/api/v1/dev/sim/sensors",
        "/api/v1/dev/sim/clock",
    ):
        assert client.get(path).status_code == 404, path
    assert client.post("/api/v1/dev/sim/buttons/mode").status_code == 404
    assert client.put("/api/v1/dev/sim/clock", json={"offset_seconds": 5}).status_code == 404


def test_dev_exposes_docs_but_not_in_prod(harness: Harness) -> None:
    assert harness.client.get("/openapi.json").status_code == 200


def test_unhandled_error_leaks_nothing(harness: Harness) -> None:
    async def boom() -> None:
        raise RuntimeError("SELECT * FROM secrets /home/fc/.env")

    harness.app.add_api_route("/boom", boom, methods=["GET"])
    response = harness.client.get("/boom")
    assert response.status_code == 500
    assert response.json()["code"] == "server.internal_error"
    assert "SELECT" not in response.text
    assert "/home" not in response.text
    assert response.headers["content-security-policy"] == CSP


def test_startup_notifies_systemd_ready_and_watchdog(harness: Harness) -> None:
    assert harness.notifier.messages[:2] == ["STATUS=running", "READY=1"]
    # the watchdog loop pings immediately once the scheduler is running
    import time  # noqa: PLC0415

    deadline = time.time() + 3
    while "WATCHDOG=1" not in harness.notifier.messages and time.time() < deadline:
        time.sleep(0.05)
    assert "WATCHDOG=1" in harness.notifier.messages


def test_hf_offline_is_forced(harness: Harness) -> None:
    import os  # noqa: PLC0415

    assert os.environ["HF_HUB_OFFLINE"] == "1"


def test_diagnostics_is_kiosk_only_metrics(harness: Harness) -> None:
    harness.client.get("/api/v1/health")
    body = harness.client.get("/api/v1/admin/diagnostics").json()
    assert body["uptime_seconds"] >= 0
    assert body["latency_ms"]["http_request"]["count"] >= 1
    assert "counters" in body
    assert (
        harness.remote().get("/api/v1/admin/diagnostics", headers=KIOSK_HEADERS).status_code == 401
    )
    assert (
        harness.client.get("/api/v1/admin/diagnostics", headers={"X-FC-Client": ""}).status_code
        == 401
    )


def test_spa_fallback_never_shadows_api_docs_or_sockets(make_settings, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from fastapi.testclient import TestClient  # noqa: PLC0415

    from backend.app.main import create_app  # noqa: PLC0415
    from backend.tests.conftest import BASE_URL, LOOPBACK  # noqa: PLC0415

    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>shell</html>", encoding="utf-8")
    app = create_app(make_settings(env="prod", frontend_dist=dist), start_ollama_probe=False)
    with TestClient(app, base_url=BASE_URL, client=LOOPBACK, headers=KIOSK_HEADERS) as client:
        assert "shell" in client.get("/").text
        assert "shell" in client.get("/admin").text  # client-side route
        for path in (
            "/docs",
            "/redoc",
            "/openapi.json",
            "/api/v1/nope",
            "/media/x",
            "/ws",
            "/internal/voice",
        ):
            assert client.get(path).status_code == 404, path
        for method in ("post", "put", "delete"):
            assert getattr(client, method)("/api/v1/dev/sim/clock").status_code == 404, method
