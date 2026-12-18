"""SEC-40 security suite (run by name: ``pytest -m security backend/tests``)."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.main import __getattr__ as lazy_app
from backend.app.main import create_app
from backend.app.security.routes import (
    RouteInventoryError,
    enforce_route_inventory,
    route_inventory,
)
from backend.config import Settings
from backend.tests.conftest import (
    BASE_URL,
    INTERNAL_TOKEN,
    KIOSK_HEADERS,
    LOOPBACK,
    SECRET_KEY,
    Harness,
)

pytestmark = [pytest.mark.integration, pytest.mark.offline, pytest.mark.security]

REPO = Path(__file__).resolve().parents[3]
CONTRACT = yaml.safe_load((REPO / "docs/architecture/api/openapi.yaml").read_text(encoding="utf-8"))
HTTP_METHODS = {"get", "put", "post", "patch", "delete"}


def contract_scheme(operation: dict[str, Any]) -> tuple[str, ...]:
    if operation.get("x-auth") == "public":
        return ("public",)
    names = sorted(name for req in operation.get("security", []) for name in req)
    assert names, "contract error: operation has neither security nor x-auth: public"
    return tuple(names)


def test_route_inventory_matches_contract(harness: Harness) -> None:
    entries = route_inventory(harness.app)
    http = [e for e in entries if e.path.startswith("/api/")]
    assert http
    for entry in http:
        operation = CONTRACT["paths"][entry.path][entry.method.lower()]
        assert tuple(sorted(entry.scheme)) == contract_scheme(operation), (entry.method, entry.path)
        assert entry.dev_only == bool(operation.get("x-dev-only")), entry.path
    public = {
        (e.method, e.path)
        for e in entries
        if e.scheme == ("public",)
        and e.path != "/openapi.json"
        and not e.path.startswith(("/docs", "/redoc"))
    }
    assert public == {("GET", "/api/v1/health")}
    assert {e.path: e.scheme for e in entries if e.method == "WEBSOCKET"} == {
        "/ws": ("kioskClient",),
        "/internal/voice": ("internalToken",),
    }


def test_every_implemented_route_denies_without_credentials(harness: Harness) -> None:
    anonymous = {"X-FC-Client": "", "Origin": "http://127.0.0.1:8000"}
    for entry in route_inventory(harness.app):
        if entry.method == "WEBSOCKET" or entry.scheme == ("public",):
            continue
        path = entry.path.replace("{button}", "mode")
        response = harness.client.request(entry.method, path, headers=anonymous, json={})
        assert response.status_code in {401, 403}, (entry.method, entry.path)
        lan = harness.remote().request(entry.method, path, headers={**KIOSK_HEADERS}, json={})
        assert lan.status_code in {401, 403}, (entry.method, entry.path)


def test_app_refuses_to_start_with_unauthenticated_route(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    original = enforce_route_inventory

    def with_stray(app: FastAPI) -> Any:
        async def stray() -> dict[str, str]:
            return {}

        app.add_api_route("/stray", stray, methods=["GET"])
        return original(app)

    monkeypatch.setattr("backend.app.main.enforce_route_inventory", with_stray)
    with pytest.raises(RouteInventoryError):
        create_app(make_settings())


def test_json_operations_reject_text_plain_with_415(harness: Harness) -> None:
    """Generated from the contract: every implemented operation that has a requestBody."""
    checked = 0
    for entry in route_inventory(harness.app):
        if entry.method == "WEBSOCKET" or not entry.path.startswith("/api/"):
            continue
        operation = CONTRACT["paths"][entry.path][entry.method.lower()]
        if "requestBody" not in operation:
            continue
        path = entry.path.replace("{button}", "mode")
        response = harness.client.request(
            entry.method, path, content='{"a":1}', headers={"Content-Type": "text/plain"}
        )
        assert response.status_code == 415, (entry.method, entry.path)
        checked += 1
    assert checked >= 5


def test_no_request_schema_in_contract_has_a_path_field() -> None:
    forbidden = re.compile(r"(^|_)(path|file_path|filepath|filename|directory|dir)$")
    for name, schema in CONTRACT["components"]["schemas"].items():
        if not re.search(r"(Create|Write|Patch|Update|Request)$", name):
            continue
        for prop in schema.get("properties") or {}:
            assert not forbidden.search(prop), (name, prop)


def test_log_canary_never_in_logs_or_errors(
    make_settings: Callable[..., Settings],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    canary = "TEST_SECRET_123"
    monkeypatch.setenv("FC_ADMIN_PIN_PEPPER_SECRET", canary)
    app = create_app(
        make_settings(internal_token=canary + "-" + "z" * 40), start_ollama_probe=False
    )
    with TestClient(
        app,
        base_url=BASE_URL,
        client=LOOPBACK,
        headers=KIOSK_HEADERS,
        raise_server_exceptions=False,
    ) as client:
        bodies = [
            client.get("/api/v1/health").text,
            client.put("/api/v1/mode", json={"mode": canary}).text,
            client.put("/api/v1/mode", content=canary, headers={"Content-Type": "text/plain"}).text,
            client.get("/api/v1/health", headers={"Host": canary}).text,
            client.get("/api/v1/state").text,
            client.get("/api/v1/settings").text,
        ]
        with client.websocket_connect("/ws?client=kiosk") as ws:
            bodies.append(ws.receive_text())
    out = capsys.readouterr().out
    assert canary not in out
    assert all(canary not in body for body in bodies)
    assert json.loads(out.splitlines()[0])["level"]  # logs are JSON
    assert "effective config" in out
    assert SECRET_KEY not in out
    assert INTERNAL_TOKEN not in out


def test_request_log_has_no_query_string_or_headers(
    harness: Harness, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO)
    harness.client.get(
        "/api/v1/health?token=SHOULD_NOT_APPEAR", headers={"Authorization": "Bearer abc123456"}
    )
    assert "SHOULD_NOT_APPEAR" not in caplog.text
    assert "abc123456" not in caplog.text


def test_health_never_contains_pin_keys(harness: Harness) -> None:
    for path in ("/api/v1/health", "/api/v1/state", "/api/v1/settings", "/api/v1/capabilities"):
        assert "pin" not in harness.client.get(path).text.lower().replace("pir", "")


def test_bad_configuration_exits_78_naming_the_key(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("FC_BIND_HOST", "0.0.0.0")  # noqa: S104
    monkeypatch.setenv("FC_SECRET_KEY", "VERYSECRETVALUE")
    with pytest.raises(SystemExit) as exit_info:
        lazy_app("app")
    assert exit_info.value.code == 78
    err = capsys.readouterr().err
    assert "FC_BIND_HOST" in err
    assert "FC_SECRET_KEY" in err
    assert "VERYSECRETVALUE" not in err


def test_invalid_yaml_exits_with_file_and_key(
    isolated_env: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (isolated_env / "settings.yaml").write_text("hardware:\n  profile: toaster\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exit_info:
        lazy_app("app")
    assert exit_info.value.code == 78
    err = capsys.readouterr().err
    assert "settings.yaml" in err
    assert "hardware.profile" in err


def test_no_outbound_connection_attempts_during_startup(
    make_settings: Callable[..., Settings], monkeypatch: pytest.MonkeyPatch
) -> None:
    import socket  # noqa: PLC0415

    attempts: list[Any] = []
    real = socket.socket.connect

    def spy(self: socket.socket, address: Any) -> Any:
        attempts.append(address)
        return real(self, address)

    monkeypatch.setattr(socket.socket, "connect", spy)
    app = create_app(make_settings())  # Ollama probe on: loopback only
    with TestClient(app, base_url=BASE_URL, client=LOOPBACK, headers=KIOSK_HEADERS):
        import time  # noqa: PLC0415

        time.sleep(0.3)
    hosts = {a[0] for a in attempts if isinstance(a, tuple)}
    assert hosts <= {"127.0.0.1", "::1", "localhost"}


def test_repo_lint_single_outbound_door_and_no_cloud_adapters() -> None:
    backend = REPO / "backend"
    net = re.compile(
        r"^\s*(import|from)\s+(httpx|requests|urllib3|aiohttp|urllib\.request|http\.client)\b", re.M
    )
    for path in backend.rglob("*.py"):
        if "tests" in path.parts or path.name == "egress.py":
            continue
        assert not net.search(path.read_text(encoding="utf-8")), path
    cloud = re.compile(r"anthropic|openai|googleapis|spotify\.com|open-meteo|api\.anthropic", re.I)
    for path in (backend / "app").rglob("*.py"):
        assert not cloud.search(path.read_text(encoding="utf-8")), path
    assert not any((backend / "services" / "google_photos").glob("[!_]*.py"))


def test_no_audio_write_calls_in_voice_service() -> None:
    forbidden = re.compile(
        r"wave\.open|soundfile|(?<!stderr)(?<!stdout)\.write\(|open\([^)]*['\"]w", re.I
    )
    for path in (REPO / "backend/services/voice").rglob("*.py"):
        assert not forbidden.search(path.read_text(encoding="utf-8")), path
