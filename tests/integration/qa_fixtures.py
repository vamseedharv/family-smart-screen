"""QA fixtures, shared by tests/integration and tests/perf via their conftest.py (owner: qa-engineer).

The pytest-socket loopback-only guard comes from pyproject addopts and applies here too
(TEST-PLAN section 3.2): any non-loopback connect from the test process fails the test.

Fixtures
  contract       parsed openapi.yaml (frozen contract, source of every expected status/schema)
  dev_backend    shared real backend, FC_ENV=dev, hardware.profile=mock, on FC_QA_PORT (default 8000)
  prod_backend   real backend, FC_ENV=prod, mock profile, on a free port (Host header is forged to 127.0.0.1:8000)
  remote_client  in-process ASGI client whose TCP peer is a forged LAN address (non-loopback), SEC-02/03
  fresh_backend  factory for short-lived backends with custom env or settings.yaml values
"""

from __future__ import annotations

import os
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from qa_support import (
    HOST,
    Backend,
    free_port,
    gen_secret,
    load_contract,
    port_open,
)

_DEV: Backend | None = None
QA_PORT = int(os.environ.get("FC_QA_PORT", "8000"))


@pytest.fixture(scope="session")
def contract() -> dict[str, Any]:
    return load_contract()


@pytest.fixture(scope="session")
def ollama_stopped() -> bool:
    """True when nothing listens on 11434. The suite points the backend at an unused port (FC_OLLAMA_URL), so a
    local Ollama cannot change results; CI sets FC_QA_REQUIRE_NO_OLLAMA=1 to fail loudly anyway (TEST-PLAN 3.2.5)."""
    busy = port_open(11434)
    if busy and os.environ.get("FC_QA_REQUIRE_NO_OLLAMA") == "1":
        pytest.fail(
            "something listens on 127.0.0.1:11434 (Ollama?): stop it, offline results would be invalid"
        )
    return not busy


@pytest.fixture(scope="session")
def session_workdir() -> Iterator[Path]:
    # Short path: Windows MAX_PATH and sqlite files are happier with it.
    with tempfile.TemporaryDirectory(prefix="fcqa-") as tmp:
        yield Path(tmp)


@pytest.fixture(scope="session")
def dev_backend(session_workdir: Path, ollama_stopped: bool) -> Iterator[Backend]:
    global _DEV  # noqa: PLW0603  (shared with tests/perf, whose conftest re-registers this fixture)
    if _DEV is not None:
        yield _DEV
        return
    if port_open(QA_PORT):
        pytest.fail(
            f"port {QA_PORT} is already in use: stop the running backend before the QA suite"
        )
    backend = Backend(workdir=session_workdir / "dev", port=QA_PORT)
    backend.start()
    _DEV = backend
    try:
        yield backend
    finally:
        # Stopped by the outermost registration only; harmless double stop otherwise.
        backend.stop()
        _DEV = None


@pytest.fixture(scope="session")
def prod_backend(session_workdir: Path, ollama_stopped: bool) -> Iterator[Backend]:
    backend = Backend(
        workdir=session_workdir / "prod",
        port=free_port(),
        env_overrides={"FC_ENV": "prod"},
    )
    backend.start()
    try:
        yield backend
    finally:
        backend.stop()


@pytest.fixture
def fresh_backend(tmp_path: Path) -> Iterator[Callable[..., Backend]]:
    """Factory: ``fresh_backend(env={...}, yaml={...}, start=True)``; all instances are stopped at teardown."""
    made: list[Backend] = []

    def make(
        *,
        env: dict[str, str] | None = None,
        yaml: dict[str, Any] | None = None,
        start: bool = True,
        port: int | None = None,
    ) -> Backend:
        backend = Backend(
            workdir=tmp_path / f"b{len(made)}",
            port=port or free_port(),
            env_overrides=env or {},
            yaml_overrides=yaml or {},
        )
        made.append(backend)
        if start:
            backend.start()
        return backend

    yield make
    for b in made:
        b.stop()


@pytest.fixture(scope="session")
def remote_client(session_workdir: Path) -> Iterator[Any]:
    """In-process app, TCP peer forged as a LAN host (192.168.1.50). Proxy headers must not change that."""
    from starlette.testclient import TestClient

    helper = Backend(workdir=session_workdir / "inproc", port=8000)  # env only: nothing listens
    helper.workdir.mkdir(parents=True, exist_ok=True)
    helper._prepare_config()
    helper.prepare_db()
    patch = pytest.MonkeyPatch()
    for key, value in helper.env().items():
        patch.setenv(key, value)
    try:
        from backend.app.main import create_app

        app = create_app()
        with TestClient(
            app,
            base_url=f"http://{HOST}",
            client=("192.168.1.50", 50000),
            raise_server_exceptions=False,
        ) as client:
            yield client
    finally:
        patch.undo()


@pytest.fixture
def reset_dev(dev_backend: Backend) -> Backend:
    dev_backend.reset()
    return dev_backend


@pytest.fixture
def canary() -> str:
    return gen_secret("TEST_SECRET_123_")
