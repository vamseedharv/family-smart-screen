"""US-001: startup, health, layout, config layering, fail-fast, logs (T-001-F01..F06, S14, S15).

Black box: a real uvicorn subprocess. Expected values: BACKLOG US-001, ADR-028 D8 (health status).
"""

from __future__ import annotations

import json
import re
import sys
import time
from collections.abc import Callable

import psutil
import pytest

from qa_support import (
    HOST,
    INTEGRATIONS,
    REPO_ROOT,
    TIME_FACTOR,
    Backend,
    kiosk_headers,
    wait_exit,
)

pytestmark = [pytest.mark.integration]

SUBSYSTEMS = {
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


# ------------------------------------------------------------------------------- T-001-F01
@pytest.mark.offline
def test_t001_f01_health_loopback_body(dev_backend: Backend) -> None:
    assert dev_backend.healthy_after is not None
    assert dev_backend.healthy_after <= 10 * TIME_FACTOR + 5, (
        f"health took {dev_backend.healthy_after:.1f}s after process start (AC: 10 s, factor {TIME_FACTOR})"
    )
    r = dev_backend.kiosk("GET", "/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] == "ok"
    assert body["hardware_profile"] == "mock"
    assert re.fullmatch(r"\d+\.\d+\.\d+.*", body["version"])
    assert body["boot_id"]
    assert set(body["subsystems"]) == SUBSYSTEMS
    assert set(body["integrations"]) == set(INTEGRATIONS)


@pytest.mark.offline
def test_t001_f01_a11_mock_profile_without_ollama_is_degraded_not_error(
    dev_backend: Backend,
) -> None:
    """ADR-028 D8: (mock, no Ollama) -> HTTP 200, status degraded, subsystems.ollama absent, db ok."""
    r = dev_backend.kiosk("GET", "/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "degraded"
    assert body["subsystems"]["ollama"] == "absent"
    assert body["db"] == "ok"


@pytest.mark.offline
def test_t001_f01_optional_hardware_absent_never_degrades_on_its_own(dev_backend: Backend) -> None:
    """pir/light/mic/voice absent are normal in mock/P1; only ollama absent explains 'degraded'."""
    body = dev_backend.kiosk("GET", "/api/v1/health").json()
    absent = {k for k, v in body["subsystems"].items() if v == "absent"}
    degraded = {k for k, v in body["subsystems"].items() if v == "degraded"}
    assert "ollama" in absent
    assert degraded == set(), f"unexpected degraded subsystems: {degraded}"


# ------------------------------------------------------------------------------- T-001-F02
def test_t001_f02_layout_follows_req_section_10() -> None:
    for pkg in ["app", "routers", "services", "models", "db", "config"]:
        assert (REPO_ROOT / "backend" / pkg / "__init__.py").is_file(), (
            f"backend/{pkg}/ is not a package"
        )
    for svc in [
        "voice",
        "intent",
        "reminders",
        "photos",
        "google_photos",
        "media",
        "quiz",
        "night",
        "llm",
        "tts",
        "gpio",
    ]:
        assert (REPO_ROOT / "backend" / "services" / svc / "__init__.py").is_file(), (
            f"services/{svc} missing"
        )
    for f in ["intents.yaml", "personalities.yaml", "settings.yaml"]:
        assert (REPO_ROOT / "config" / f).is_file(), f"config/{f} missing"


# ------------------------------------------------------------------------------- T-001-F03
@pytest.mark.offline
def test_t001_f03_settings_yaml_then_env_override(
    dev_backend: Backend, fresh_backend: Callable[..., Backend]
) -> None:
    base = dev_backend.kiosk("GET", "/api/v1/settings")
    assert base.status_code == 200
    assert base.json()["modes"]["inactivity_timeout_minutes"] == 30
    override = fresh_backend(env={"FC_MODES__INACTIVITY_TIMEOUT_MINUTES": "1"})
    r = override.kiosk("GET", "/api/v1/settings")
    assert r.json()["modes"]["inactivity_timeout_minutes"] == 1
    logs = override.logs()
    assert "inactivity_timeout_minutes" in logs, "effective value must be logged once at startup"
    for secret in (override.secret_key, override.internal_token):
        assert secret not in logs


# ------------------------------------------------------------------------------- T-001-F04
@pytest.mark.parametrize(
    ("case", "key"),
    [
        ("bad_yaml", "settings.yaml"),
        ("unknown_profile", "profile"),
        ("unknown_key", "bogus"),
    ],
)
def test_t001_f04_invalid_config_fails_fast(
    case: str, key: str, fresh_backend: Callable[..., Backend]
) -> None:
    backend = fresh_backend(start=False)
    backend.workdir.mkdir(parents=True, exist_ok=True)
    backend._prepare_config()
    settings = backend.config_dir / "settings.yaml"
    if case == "bad_yaml":
        settings.write_text("hardware: [unclosed\n  profile: mock: :\n", encoding="utf-8")
    elif case == "unknown_profile":
        settings.write_text("hardware:\n  profile: toaster\n", encoding="utf-8")
    else:
        settings.write_text("bogus: 1\nhardware:\n  profile: mock\n", encoding="utf-8")
    proc = backend.spawn()
    code = wait_exit(proc, 5 * TIME_FACTOR + 25)  # + interpreter start-up on a slow PC
    assert code is not None, "backend must exit on invalid configuration, not keep running"
    assert code != 0
    took = time.monotonic() - backend.started_at
    assert took <= 5 * TIME_FACTOR + 25
    assert key in backend.logs(), (
        f"log must name the offending file or key ({key!r}):\n{backend.logs()}"
    )


# ------------------------------------------------------------------------------- T-001-F05 / S15
@pytest.mark.security
def test_t001_s15_logs_are_structured_and_secret_free(
    fresh_backend: Callable[..., Backend], canary: str
) -> None:
    backend = fresh_backend(
        env={
            "FC_SECRET_KEY": canary,
            "FC_INTERNAL_TOKEN": canary.rstrip("=") + "_T",
            "FC_LOG_LEVEL": "DEBUG",
        }
    )
    # Exercise the surface a leak could hide in: auth failures, bad bodies, odd headers, WS refusal.
    hdr = kiosk_headers(host=backend.host)
    hdr["Origin"] = backend.origin
    hdr["Authorization"] = f"Bearer {canary.rstrip(chr(61))}_T"
    hdr["Cookie"] = f"fc_admin={canary}_session"
    with backend.client() as c:
        c.get("/api/v1/health", headers=hdr)
        c.post("/api/v1/admin/session", headers=hdr, json={"pin": "4821"})
        c.put("/api/v1/mode", headers=hdr, json={"mode": "music", "pin": f"{canary}_PIN"})
        c.get("/api/v1/state")
    logs = backend.logs()
    for needle in (canary, '"pin": "4821"', '"pin":"4821"', "pin=4821", "fc_admin=" + canary):
        assert needle not in logs, f"secret-like value leaked into logs: {needle[:20]}..."
    lines = [ln for ln in logs.splitlines() if ln.strip()]
    json_lines = 0
    for ln in lines:
        if ln.startswith("{"):
            obj = json.loads(ln)
            json_lines += 1
            assert any(k in obj for k in ("level", "levelname", "severity")), ln
    assert json_lines > 0, "logs must be structured (JSON lines) on stdout/stderr"


# ------------------------------------------------------------------------------- T-001-F06
@pytest.mark.offline
@pytest.mark.security
def test_t001_f06_no_outbound_connections_at_startup_and_idle(dev_backend: Backend) -> None:
    assert dev_backend.proc is not None
    proc = psutil.Process(dev_backend.proc.pid)
    time.sleep(3)
    seen: list[str] = []
    for p in [proc, *proc.children(recursive=True)]:
        for conn in p.net_connections(kind="inet"):
            if conn.raddr and conn.raddr.ip not in {"127.0.0.1", "::1"}:
                seen.append(f"{conn.raddr.ip}:{conn.raddr.port}")
    assert seen == [], f"non-loopback connections from the backend: {seen}"


# ------------------------------------------------------------------------------- T-001-S14
@pytest.mark.security
def test_t001_s14_health_minimisation_for_non_loopback(remote_client) -> None:  # type: ignore[no-untyped-def]
    r = remote_client.get("/api/v1/health", headers={"Host": HOST})
    assert r.status_code == 200
    assert set(r.json()) == {"status"}, f"non-loopback health leaks fields: {r.json()}"
    assert r.json()["status"] in {"ok", "degraded"}


@pytest.mark.security
def test_t001_s14_loopback_gets_full_health(dev_backend: Backend) -> None:
    body = dev_backend.kiosk("GET", "/api/v1/health").json()
    assert {"version", "hardware_profile", "integrations", "subsystems"} <= set(body)


# ------------------------------------------------------------------------------- misc
def test_python_version_supported() -> None:
    assert sys.version_info >= (3, 11)
