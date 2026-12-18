"""US-009 hardware mocks / dev gating, US-010 integration guardrail, US-011 secrets and exposure baseline."""

from __future__ import annotations

import re
import socket
import sys
import time
from typing import Any

import pytest

from qa_support import (
    INTEGRATIONS,
    REPO_ROOT,
    TIME_FACTOR,
    Backend,
    gen_secret,
    recv_until,
    wait_exit,
    ws_connect,
)

pytestmark = [pytest.mark.integration]


# ------------------------------------------------------------------------- US-009
@pytest.mark.offline
def test_t009_f01_mock_profile_reported(dev_backend: Backend) -> None:
    assert dev_backend.kiosk("GET", "/api/v1/health").json()["hardware_profile"] == "mock"


@pytest.mark.offline
@pytest.mark.parametrize("button", ["snooze_done", "mode", "mute", "ask"])
def test_t009_f02_sim_button_publishes_button_pressed(reset_dev: Backend, button: str) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        r = b.kiosk("POST", f"/api/v1/dev/sim/buttons/{button}", json_payload={"press": "short"})
        assert r.status_code == 202, r.text
        ev = recv_until(ws, "button.pressed", timeout=3)
    assert ev["payload"]["button"] == button and ev["payload"]["press"] == "short"
    assert ev["payload"]["ts"]


@pytest.mark.offline
def test_t009_a7_mode_button_resets_timer_but_does_not_change_mode(reset_dev: Backend) -> None:
    b = reset_dev
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
    d0 = b.kiosk("GET", "/api/v1/mode").json()["inactivity_deadline"]
    time.sleep(1.2)
    assert (
        b.kiosk("POST", "/api/v1/dev/sim/buttons/mode", json_payload={"press": "short"}).status_code
        == 202
    )
    time.sleep(0.5)
    state = b.kiosk("GET", "/api/v1/mode").json()
    assert state["mode"] == "music", "MODE button does not cycle until US-029 (PO answer to QA A-7)"
    assert state["inactivity_deadline"] > d0


@pytest.mark.offline
def test_t009_f02_unknown_button_404_and_bad_press_422(reset_dev: Backend) -> None:
    b = reset_dev
    assert b.kiosk("POST", "/api/v1/dev/sim/buttons/laser", json_payload={}).status_code in {
        404,
        422,
    }
    assert (
        b.kiosk(
            "POST", "/api/v1/dev/sim/buttons/mode", json_payload={"press": "triple"}
        ).status_code
        == 422
    )


@pytest.mark.offline
def test_t009_f03_sensor_simulation_accepted_and_validated(reset_dev: Backend) -> None:
    b = reset_dev
    assert (
        b.kiosk("POST", "/api/v1/dev/sim/sensors", json_payload={"pir_motion": True}).status_code
        == 202
    )
    assert (
        b.kiosk("POST", "/api/v1/dev/sim/sensors", json_payload={"light_lux": 120.5}).status_code
        == 202
    )
    assert b.kiosk("POST", "/api/v1/dev/sim/sensors", json_payload={}).status_code == 422
    assert (
        b.kiosk("POST", "/api/v1/dev/sim/sensors", json_payload={"light_lux": -1}).status_code
        == 422
    )
    assert (
        b.kiosk("POST", "/api/v1/dev/sim/sensors", json_payload={"light_lux": 100001}).status_code
        == 422
    )


@pytest.mark.security
def test_t009_s02_button_rate_limit_max_5_per_second(reset_dev: Backend) -> None:
    b = reset_dev
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        for _ in range(6):
            b.kiosk("POST", "/api/v1/dev/sim/buttons/ask", json_payload={"press": "short"})
        got = 0
        try:
            while True:
                recv_until(ws, "button.pressed", timeout=1.5)
                got += 1
        except (TimeoutError, AssertionError):
            pass
    assert 1 <= got <= 5, f"{got} button.pressed in ~1 s; limit is 5 (SEC-39)"
    state = b.kiosk("GET", "/api/v1/mode").json()
    assert state["mode"] == "photo_frame"
    assert b.kiosk("GET", "/api/v1/settings").status_code == 200


@pytest.mark.security
def test_t009_s01_dev_hooks_need_kiosk_header_and_json_even_in_dev(dev_backend: Backend) -> None:
    from qa_support import HOST, ORIGIN

    with dev_backend.client() as c:
        no_hdr = c.post(
            "/api/v1/dev/sim/sensors",
            headers={"Host": HOST, "Origin": ORIGIN},
            json={"pir_motion": True},
        )
        wrong_type = c.post(
            "/api/v1/dev/sim/sensors",
            headers={
                "Host": HOST,
                "Origin": ORIGIN,
                "X-FC-Client": "kiosk",
                "Content-Type": "text/plain",
            },
            content=b"pir_motion=1",
        )
    assert no_hdr.status_code == 401
    assert wrong_type.status_code == 415


@pytest.mark.security
def test_t009_s01_dev_hooks_absent_in_prod(prod_backend: Backend) -> None:
    for path, method, body in [
        ("/api/v1/dev/sim/sensors", "POST", {"pir_motion": True}),
        ("/api/v1/dev/sim/clock", "PUT", {"offset_seconds": 5}),
        ("/api/v1/dev/sim/media-playing", "PUT", {"playing": True}),
        ("/api/v1/dev/sim/buttons/mode", "POST", {}),
    ]:
        assert prod_backend.kiosk(method, path, json_payload=body).status_code == 404, path


@pytest.mark.security
def test_t009_s01_prod_frontend_build_has_no_dev_route() -> None:
    dist = REPO_ROOT / "frontend" / "dist"
    if not dist.is_dir():
        pytest.skip(
            "frontend/dist not built; `npm --prefix frontend run test:dist` is the gate check"
        )
    blob = "".join(p.read_text(encoding="utf-8", errors="ignore") for p in dist.rglob("*.js"))
    assert "/dev/sim" not in blob


# ------------------------------------------------------------------------- US-010
@pytest.mark.offline
def test_t010_f01_integrations_listed_all_disabled(dev_backend: Backend) -> None:
    items = dev_backend.kiosk("GET", "/api/v1/integrations").json()
    assert [i["name"] for i in items] == INTEGRATIONS or {i["name"] for i in items} == set(
        INTEGRATIONS
    )
    assert len(items) == 8
    by_name = {i["name"]: i for i in items}
    for n, approval in zip(INTEGRATIONS, [f"C{k}" for k in range(1, 9)], strict=True):
        i = by_name[n]
        assert i["approval_id"] == approval
        assert (
            i["status"] == "disabled"
            and i["available"] is False
            and i.get("reason") == "not_approved"
        )
    health = dev_backend.kiosk("GET", "/api/v1/health").json()["integrations"]
    assert health == dict.fromkeys(INTEGRATIONS, "disabled")
    caps = dev_backend.kiosk("GET", "/api/v1/capabilities").json()["integrations"]
    assert all(v is False for v in caps.values())


@pytest.mark.offline
@pytest.mark.security
def test_t010_f02_no_outbound_socket_guard_is_effective() -> None:
    """Negative self-test: the session-wide pytest-socket guard must block a non-loopback connect."""
    from pytest_socket import SocketBlockedError, SocketConnectBlockedError

    with pytest.raises((SocketBlockedError, SocketConnectBlockedError)):
        socket.create_connection(("203.0.113.9", 80), timeout=1)


@pytest.mark.offline
def test_t010_f03_enable_flag_without_adapter_stays_disabled(fresh_backend: Any) -> None:
    b = fresh_backend(env={"FC_INTEGRATIONS__GOOGLE_PHOTOS__ENABLED": "true"})
    r = b.kiosk("GET", "/api/v1/health")
    assert r.status_code == 200
    assert r.json()["integrations"]["google_photos"] == "disabled"
    item = next(
        i for i in b.kiosk("GET", "/api/v1/integrations").json() if i["name"] == "google_photos"
    )
    assert (
        item["status"] == "disabled"
        and item["available"] is False
        and item["reason"] == "not_approved"
    )
    assert re.search(r"integration google_photos not available", b.logs())


@pytest.mark.offline
def test_t010_s03_registry_carries_egress_hosts_empty_while_disabled(dev_backend: Backend) -> None:
    for item in dev_backend.kiosk("GET", "/api/v1/integrations").json():
        if "egress_hosts" in item:
            assert item["egress_hosts"] == []
    # contract field is optional in 0.2.1: the registry in code is audited by BE (SEC-38); see TRACEABILITY.


def test_t010_s02_model_libraries_offline_in_units() -> None:
    for unit in ("backend", "voice"):
        text = (REPO_ROOT / "systemd" / f"{unit}.service").read_text(encoding="utf-8")
        assert "HF_HUB_OFFLINE=1" in text and "HF_HUB_DISABLE_TELEMETRY=1" in text


def test_t010_no_cloud_sdks_in_lockfile() -> None:
    lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8").lower()
    for banned in (
        "yt-dlp",
        "google-api-python-client",
        "google-auth",
        "spotipy",
        "anthropic",
        "openai",
        "boto3",
    ):
        assert f'name = "{banned}"' not in lock, f"{banned} must not be installed in P1 (ADR-011)"


# ------------------------------------------------------------------------- US-011
@pytest.mark.security
@pytest.mark.parametrize(
    "bad_host",
    ["0.0.0.0", "::", "192.168.1.20", "10.0.0.5", "8.8.8.8", "172.16.0.9"],  # noqa: S104
)
def test_t011_s02_non_loopback_bind_refused(fresh_backend: Any, bad_host: str) -> None:
    b = fresh_backend(env={"FC_BIND_HOST": bad_host}, start=False)
    b.workdir.mkdir(parents=True, exist_ok=True)
    cmd = b.command()
    cmd[cmd.index("--host") + 1] = "127.0.0.1"  # never actually bind a LAN address in the test
    import subprocess

    b._prepare_config()
    proc = subprocess.Popen(
        cmd, cwd=REPO_ROOT, env=b.env(), stdout=b.log_path.open("wb"), stderr=subprocess.STDOUT
    )
    code = wait_exit(proc, 30 * TIME_FACTOR + 60)
    if code is None:
        proc.kill()
    assert code not in (None, 0), f"FC_BIND_HOST={bad_host} must be refused (A-9)"
    assert "FC_BIND_HOST" in b.logs()


@pytest.mark.security
@pytest.mark.parametrize(
    ("var", "value"),
    [
        ("FC_SECRET_KEY", ""),
        ("FC_SECRET_KEY", "short"),
        ("FC_SECRET_KEY", "CHANGE_ME_generate_a_random_value"),
        ("FC_INTERNAL_TOKEN", ""),
        ("FC_INTERNAL_TOKEN", "abc123"),
        ("FC_INTERNAL_TOKEN", "CHANGE_ME_generate_a_random_value"),
    ],
)
def test_t011_s01_weak_or_placeholder_secrets_refused(
    fresh_backend: Any, var: str, value: str
) -> None:
    b = fresh_backend(env={var: value, "FC_ENV": "prod"}, start=False)
    proc = b.spawn()
    code = wait_exit(proc, 30 * TIME_FACTOR + 60)
    if code is None:
        proc.kill()
    logs = b.logs()
    assert code not in (None, 0), f"{var}={value!r} must stop startup"
    assert var in logs, "message names the variable"
    if len(value) > 3:
        assert value not in logs, "message never prints the value"


@pytest.mark.offline
def test_t011_f03_listens_on_loopback_only(dev_backend: Backend) -> None:
    import psutil

    assert dev_backend.proc is not None
    parent = psutil.Process(dev_backend.proc.pid)
    addrs = {
        c.laddr.ip
        for p in [parent, *parent.children(recursive=True)]
        for c in p.net_connections(kind="inet")
        if c.status == psutil.CONN_LISTEN
    }
    assert addrs and addrs <= {"127.0.0.1", "::1"}, f"listening on {addrs}"


@pytest.mark.security
def test_t011_f05_canary_secret_never_logged(fresh_backend: Any) -> None:
    canary = gen_secret("TEST_SECRET_123_")
    b = fresh_backend(env={"FC_SECRET_KEY": canary, "FC_LOG_LEVEL": "DEBUG"})
    for path in ("/api/v1/health", "/api/v1/state", "/api/v1/settings", "/api/v1/nope"):
        b.kiosk("GET", path)
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "music"})
    assert canary not in b.logs()
    assert canary not in b.kiosk("GET", "/api/v1/settings").text


def test_t011_f01_env_example_documents_every_fc_variable() -> None:
    example = (REPO_ROOT / ".env.example").read_text(encoding="utf-8")
    documented = set(re.findall(r"^#?\s*(FC_[A-Z0-9_]+)=", example, re.M))
    used: set[str] = set()
    for p in (REPO_ROOT / "backend").rglob("*.py"):
        if "tests" in p.parts:
            continue
        used |= set(re.findall(r"""["'](FC_[A-Z0-9_]+)["']""", p.read_text(encoding="utf-8")))
    assert used <= documented, f"FC_* variables read but undocumented: {sorted(used - documented)}"
    gi = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in [ln.strip() for ln in gi]
    assert not re.search(r"(?m)^FC_(SECRET_KEY|INTERNAL_TOKEN)=(?!CHANGE_ME)\S{8,}", example), (
        "no real secret values"
    )


def test_t011_f04_no_upnp_or_natpmp() -> None:
    lock = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8").lower()
    assert "miniupnpc" not in lock and "natpmp" not in lock and "nat-pmp" not in lock
    for p in (REPO_ROOT / "backend").rglob("*.py"):
        text = p.read_text(encoding="utf-8").lower()
        assert "upnp" not in text and "natpmp" not in text, p


def test_t011_s03_proxy_headers_disabled_and_vite_binds_local() -> None:
    unit = (REPO_ROOT / "systemd" / "backend.service").read_text(encoding="utf-8")
    assert "--no-proxy-headers" in unit
    vite = (REPO_ROOT / "frontend" / "vite.config.ts").read_text(encoding="utf-8")
    assert not re.search(r"host\s*:\s*(true|['\"]0\.0\.0\.0['\"])", vite), (
        "Vite dev server must bind localhost only"
    )
    assert sys.version_info >= (3, 11)
