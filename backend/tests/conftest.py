"""Shared fixtures for backend tests.

Session-wide guard: pytest-socket (``--allow-hosts=127.0.0.1,::1`` in pyproject addopts) blocks
every non-loopback connection, so any outbound attempt fails the test (US-010 outbound spy, SEC-25).
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.app.clock import FakeClock
from backend.app.main import create_app
from backend.app.systemd import RecordingNotifier
from backend.config import Settings

SECRET_KEY = Fernet.generate_key().decode()
INTERNAL_TOKEN = "t" * 20 + "-" + "k" * 30  # 51 urlsafe characters
LOOPBACK = ("127.0.0.1", 50000)
# Host is explicit because TestClient.websocket_connect resolves ws URLs against "testserver".
KIOSK_HEADERS = {
    "X-FC-Client": "kiosk",
    "Origin": "http://127.0.0.1:8000",
    "Host": "127.0.0.1:8000",
}
BASE_URL = "http://127.0.0.1:8000"


@pytest.fixture
def isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Clear FC_* variables, run from an empty tmp dir (no .env) and point config at a tmp dir."""
    for key in list(os.environ):
        if key.startswith("FC_") or key == "INVOCATION_ID":
            monkeypatch.delenv(key, raising=False)
    config_dir = tmp_path / "config"
    config_dir.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FC_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("FC_DATA_DIR", str(tmp_path / "data"))
    return config_dir


@pytest.fixture
def make_settings(isolated_env: Path, tmp_path: Path) -> Callable[..., Settings]:
    def factory(**overrides: Any) -> Settings:
        values: dict[str, Any] = {
            "env": "dev",
            "data_dir": tmp_path / "data",
            "secret_key": SECRET_KEY,
            "internal_token": INTERNAL_TOKEN,
        }
        values.update(overrides)
        return Settings(**values)

    return factory


class Harness:
    """A running app, its fake clock and a loopback kiosk client."""

    def __init__(
        self, app: FastAPI, client: TestClient, clock: FakeClock, notifier: RecordingNotifier
    ):
        self.app = app
        self.client = client
        self.clock = clock
        self.notifier = notifier

    def bare(self, host: str = "127.0.0.1") -> TestClient:
        """Loopback client with only a Host header (no Origin, no kiosk header)."""
        return TestClient(
            self.app, base_url=BASE_URL, client=(host, 40001), headers={"Host": "127.0.0.1:8000"}
        )

    def remote(self, host: str = "192.168.1.50") -> TestClient:
        return TestClient(
            self.app, base_url=BASE_URL, client=(host, 40000), headers={"Host": "127.0.0.1:8000"}
        )


@pytest.fixture
def harness(make_settings: Callable[..., Settings]) -> Iterator[Harness]:
    clock = FakeClock()
    notifier = RecordingNotifier()
    app = create_app(make_settings(), clock=clock, notifier=notifier, start_ollama_probe=False)
    with TestClient(
        app,
        base_url=BASE_URL,
        client=LOOPBACK,
        headers=KIOSK_HEADERS,
        raise_server_exceptions=False,
    ) as client:
        yield Harness(app, client, clock, notifier)


@pytest.fixture
def prod_harness(make_settings: Callable[..., Settings]) -> Iterator[Harness]:
    clock = FakeClock()
    notifier = RecordingNotifier()
    app = create_app(
        make_settings(env="prod"), clock=clock, notifier=notifier, start_ollama_probe=False
    )
    with TestClient(
        app,
        base_url=BASE_URL,
        client=LOOPBACK,
        headers=KIOSK_HEADERS,
        raise_server_exceptions=False,
    ) as client:
        yield Harness(app, client, clock, notifier)
