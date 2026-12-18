"""Shared helpers for the QA black-box suites (owner: qa-engineer).

Everything here talks to the backend through its public surface only: a real ``uvicorn`` subprocess
(HTTP and WebSocket on loopback) or an in-process ASGI app with a forged TCP peer. Expected values come
from the contract (``docs/architecture/api/openapi.yaml``), ADR-017/028 and the acceptance criteria,
never from product code (TEST-PLAN section 2.1).

Environment knobs (all optional):
  FC_QA_PORT           port of the shared dev backend (default 8000; the Host allow-list is
                       ``127.0.0.1:8000`` so tests always send that Host header, whatever the real port)
  FC_QA_TIME_FACTOR    multiplier for the AC time limits on a slow PC (default 1; use 4 on the dev PC)
"""

from __future__ import annotations

import base64
import contextlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = REPO_ROOT / "docs" / "architecture" / "api" / "openapi.yaml"

HOST = "127.0.0.1:8000"  # the only loopback Host the allow-list accepts (ADR-017)
ORIGIN = "http://127.0.0.1:8000"
TIME_FACTOR = float(os.environ.get("FC_QA_TIME_FACTOR", "1"))

MODES = ["photo_frame", "night", "video", "music", "ask", "reminder_alert", "quiz", "admin"]
INTEGRATIONS = [
    "google_photos",
    "google_drive",
    "youtube",
    "spotify",
    "youtube_music",
    "weather",
    "cloud_tts",
    "claude",
]
# Canonical CSP, ADR-028 D2 (order-insensitive comparison).
CSP_DIRECTIVES = {
    "default-src": ["'self'"],
    "script-src": ["'self'"],
    "style-src": ["'self'"],
    "img-src": ["'self'", "blob:", "data:"],
    "media-src": ["'self'", "blob:"],
    "font-src": ["'self'"],
    "connect-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'none'"],
    "frame-ancestors": ["'none'"],
    "form-action": ["'self'"],
}


def parse_csp(value: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for part in value.split(";"):
        tokens = part.split()
        if tokens:
            out[tokens[0]] = sorted(tokens[1:])
    return out


# ----------------------------------------------------------------------------- contract helpers
def load_contract() -> dict[str, Any]:
    return yaml.safe_load(CONTRACT_PATH.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@dataclass(frozen=True)
class Operation:
    method: str
    path: str
    op: dict[str, Any]

    @property
    def operation_id(self) -> str:
        return str(self.op["operationId"])

    @property
    def public(self) -> bool:
        return self.op.get("x-auth") == "public"

    @property
    def dev_only(self) -> bool:
        return bool(self.op.get("x-dev-only"))

    @property
    def phase(self) -> str:
        return str(self.op.get("x-phase", ""))

    @property
    def mutating(self) -> bool:
        return self.method in {"post", "put", "patch", "delete"}

    @property
    def json_body(self) -> bool:
        content = (self.op.get("requestBody") or {}).get("content") or {}
        return "application/json" in content

    def url_path(self) -> str:
        """Path with every template parameter replaced by a plausible value."""
        path = self.path
        repl = {"button": "mode", "action": "start", "photo_id": "1", "variant": "thumb"}
        for part in [p for p in path.split("/") if p.startswith("{")]:
            name = part.strip("{}")
            path = path.replace(part, repl.get(name, "1"))
        return path


def operations(contract: dict[str, Any]) -> list[Operation]:
    out: list[Operation] = []
    for path, item in contract["paths"].items():
        for method, op in item.items():
            if method in {"get", "post", "put", "patch", "delete"}:
                out.append(Operation(method, path, op))
    return out


def p1_operations(contract: dict[str, Any]) -> list[Operation]:
    return [o for o in operations(contract) if o.phase == "P1"]


# ----------------------------------------------------------------------------- headers
def kiosk_headers(
    *, json_body: bool = True, origin: bool = True, host: str = HOST
) -> dict[str, str]:
    headers = {"Host": host, "X-FC-Client": "kiosk"}
    if origin:
        headers["Origin"] = ORIGIN
    if json_body:
        headers["Content-Type"] = "application/json"
    return headers


# ----------------------------------------------------------------------------- backend process
def free_port() -> int:
    with contextlib.closing(socket.socket()) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def port_open(port: int) -> bool:
    with contextlib.closing(socket.socket()) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def gen_secret(prefix: str = "") -> str:
    """Strong random secret. With a prefix it is a valid Fernet-shaped key (44 chars, urlsafe base64 of 32
    bytes) that embeds the prefix, so it passes the backend's startup strength check AND is greppable."""
    if not prefix:
        return secrets.token_urlsafe(48)
    raw = (prefix.encode() + secrets.token_bytes(32))[:32]
    return base64.urlsafe_b64encode(raw).decode()


def fernet_key() -> str:
    return base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()


def clean_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("FC_")}
    env.pop("INVOCATION_ID", None)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


@dataclass
class Backend:
    """A real backend process (uvicorn) on loopback with its own data and config dirs."""

    workdir: Path
    port: int
    env_overrides: dict[str, str] = field(default_factory=dict)
    yaml_overrides: dict[str, Any] = field(default_factory=dict)
    migrate: bool = True
    proc: subprocess.Popen[bytes] | None = None
    started_at: float = 0.0
    healthy_after: float | None = None
    secret_key: str = ""
    internal_token: str = ""

    def __post_init__(self) -> None:
        self.data_dir = self.workdir / "data"
        self.config_dir = self.workdir / "config"
        self.log_path = self.workdir / "backend.log"
        self._config_ready = False
        self._kc: httpx.Client | None = None
        self.secret_key = self.env_overrides.get("FC_SECRET_KEY") or fernet_key()
        self.internal_token = self.env_overrides.get("FC_INTERNAL_TOKEN") or gen_secret()

    # -- configuration ---------------------------------------------------------------
    def _prepare_config(self) -> None:
        if self._config_ready:  # idempotent: tests may edit settings.yaml between prepare and spawn
            return
        self._config_ready = True
        shutil.copytree(REPO_ROOT / "config", self.config_dir, dirs_exist_ok=True)
        if self.yaml_overrides:
            path = self.config_dir / "settings.yaml"
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            for key, value in self.yaml_overrides.items():
                if isinstance(value, dict) and isinstance(data.get(key), dict):
                    data[key].update(value)
                else:
                    data[key] = value
            path.write_text(yaml.safe_dump(data), encoding="utf-8")

    def env(self) -> dict[str, str]:
        env = clean_env()
        env.update(
            {
                "FC_ENV": "dev",
                "FC_BIND_HOST": "127.0.0.1",
                "FC_PORT": str(self.port),
                "FC_DATA_DIR": str(self.data_dir),
                "FC_CONFIG_DIR": str(self.config_dir),
                "FC_SECRET_KEY": self.secret_key,
                "FC_INTERNAL_TOKEN": self.internal_token,
                "FC_OLLAMA_URL": "http://127.0.0.1:9",  # nothing listens: Ollama absent
                "HF_HUB_OFFLINE": "1",
            }
        )
        env.update(self.env_overrides)
        return env

    @property
    def host(self) -> str:
        """Host header the backend allow-lists for itself (ADR-017: configured, derived from FC_PORT)."""
        return f"127.0.0.1:{self.port}"

    @property
    def origin(self) -> str:
        return f"http://{self.host}"

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _run_tool(self, *args: str, timeout: int = 300) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, *args],
            cwd=REPO_ROOT,
            env=self.env(),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )

    def prepare_db(self) -> None:
        up = self._run_tool("-m", "alembic", "-c", "backend/db/alembic.ini", "upgrade", "head")
        assert up.returncode == 0, f"alembic upgrade failed:\n{up.stdout}\n{up.stderr}"
        seed = self._run_tool("-m", "backend.db.seed")
        assert seed.returncode == 0, f"seed failed:\n{seed.stdout}\n{seed.stderr}"

    # -- lifecycle -------------------------------------------------------------------
    def command(self) -> list[str]:
        return [
            sys.executable,
            "-m",
            "uvicorn",
            "backend.app.main:app",
            "--host",
            self.env().get("FC_BIND_HOST", "127.0.0.1"),
            "--port",
            str(self.port),
            "--no-proxy-headers",
        ]

    def spawn(self) -> subprocess.Popen[bytes]:
        """Start the process without waiting (used by fail-fast tests)."""
        self.workdir.mkdir(parents=True, exist_ok=True)
        self._prepare_config()
        log = self.log_path.open("wb")
        self.started_at = time.monotonic()
        self.proc = subprocess.Popen(
            self.command(),
            cwd=REPO_ROOT,
            env=self.env(),
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        return self.proc

    def start(self, timeout: float = 180.0) -> Backend:
        if self.migrate:
            self.workdir.mkdir(parents=True, exist_ok=True)
            self._prepare_config()
            self.prepare_db()
        self.spawn()
        self.wait_healthy(timeout)
        return self

    def wait_healthy(self, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        last = ""
        while time.monotonic() < deadline:
            assert self.proc is not None
            if self.proc.poll() is not None:
                raise AssertionError(
                    f"backend exited early ({self.proc.returncode}):\n{self.logs()}"
                )
            try:
                r = httpx.get(
                    self.base_url + "/api/v1/health", headers={"Host": self.host}, timeout=2
                )
                if r.status_code == 200:
                    self.healthy_after = time.monotonic() - self.started_at
                    return
                last = f"HTTP {r.status_code}"
            except httpx.HTTPError as exc:
                last = repr(exc)
            time.sleep(0.25)
        raise AssertionError(f"backend not healthy after {timeout}s ({last}):\n{self.logs()}")

    def stop(self) -> None:
        if self._kc is not None:
            self._kc.close()
            self._kc = None
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=10)

    def kill(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.kill()  # SIGKILL on POSIX, TerminateProcess on Windows
            self.proc.wait(timeout=10)

    def logs(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except FileNotFoundError:
            return ""

    # -- convenience HTTP --------------------------------------------------------------
    def client(self, **kw: Any) -> httpx.Client:
        kw.setdefault("trust_env", False)  # proxy discovery costs ~1 s per Client on Windows
        return httpx.Client(base_url=self.base_url, timeout=15, **kw)

    def kiosk(
        self, method: str, path: str, *, json_payload: Any = None, **kw: Any
    ) -> httpx.Response:
        headers = kiosk_headers(json_body=json_payload is not None, host=self.host)
        headers["Origin"] = self.origin
        headers.update(kw.pop("headers", {}))
        if self._kc is None:
            self._kc = self.client()
        return self._kc.request(method, path, headers=headers, json=json_payload, **kw)

    def reset(self) -> None:
        """Back to a known state between tests: real clock, no media, home."""
        self.kiosk("PUT", "/api/v1/dev/sim/clock", json_payload={"offset_seconds": 0})
        self.kiosk("PUT", "/api/v1/dev/sim/media-playing", json_payload={"playing": False})
        self.kiosk("POST", "/api/v1/mode/home")


def wait_exit(proc: subprocess.Popen[bytes], timeout: float) -> int | None:
    try:
        return proc.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        return None


# ----------------------------------------------------------------------------- raw WS handshake
def raw_ws_handshake(
    port: int,
    path: str,
    headers: dict[str, str] | None = None,
    *,
    host: str | None = HOST,
    timeout: float = 10.0,
) -> tuple[int, dict[str, str], bytes]:
    """Send an HTTP upgrade request by hand so every header (Host, Origin) can be forged.

    Returns (status, headers, body). Status 101 means the upgrade was accepted.
    """
    key = "dGhlIHNhbXBsZSBub25jZQ=="
    lines = [f"GET {path} HTTP/1.1"]
    hdrs = {
        "Upgrade": "websocket",
        "Connection": "Upgrade",
        "Sec-WebSocket-Key": key,
        "Sec-WebSocket-Version": "13",
    }
    if host is not None:
        hdrs["Host"] = host
    hdrs.update(headers or {})
    lines += [f"{k}: {v}" for k, v in hdrs.items()]
    request = ("\r\n".join(lines) + "\r\n\r\n").encode()
    with contextlib.closing(socket.create_connection(("127.0.0.1", port), timeout=timeout)) as s:
        s.sendall(request)
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
        head, _, rest = data.partition(b"\r\n\r\n")
        status_line, *header_lines = head.decode("latin-1").split("\r\n")
        status = int(status_line.split()[1])
        resp_headers = {}
        for line in header_lines:
            k, _, v = line.partition(":")
            resp_headers[k.strip().lower()] = v.strip()
        if status != 101:
            want = int(resp_headers.get("content-length", "0"))
            s.settimeout(2)
            with contextlib.suppress(OSError):
                while len(rest) < want:
                    chunk = s.recv(4096)
                    if not chunk:
                        break
                    rest += chunk
        return status, resp_headers, rest


def problem_code(body: bytes) -> str | None:
    try:
        return json.loads(body).get("code")  # type: ignore[no-any-return]
    except (ValueError, AttributeError):
        return None


# ----------------------------------------------------------------------------- websocket client
def ws_connect(backend: Backend, *, client: str = "kiosk", **kw: Any) -> Any:
    """Sync websockets client with the backend's own allowed Origin (Host follows the real port)."""
    from websockets.sync.client import connect

    path = kw.pop("path", f"/ws?client={client}")
    kw.setdefault("origin", backend.origin)
    kw.setdefault("open_timeout", 15)
    kw.setdefault("max_size", None)
    return connect(f"ws://127.0.0.1:{backend.port}{path}", **kw)


def recv_json(ws: Any, timeout: float = 5.0) -> dict[str, Any]:
    """Next frame; answers the server's 20 s application-level ping with a pong (websocket-events.md section 3)."""
    deadline = time.monotonic() + timeout
    while True:
        frame = json.loads(ws.recv(timeout=max(0.05, deadline - time.monotonic())))
        if frame.get("type") != "ping":
            return frame  # type: ignore[no-any-return]
        ws.send(
            json.dumps(
                {
                    "v": 1,
                    "type": "pong",
                    "id": "0" * 26,
                    "ts": datetime.now(UTC).isoformat(),
                    "payload": {},
                }
            )
        )


def recv_until(ws: Any, type_: str, timeout: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AssertionError(f"no {type_!r} frame within {timeout}s")
        frame = recv_json(ws, timeout=remaining)
        if frame["type"] == type_:
            return frame


def drain(ws: Any, quiet: float = 0.4) -> list[dict[str, Any]]:
    """Read frames until the socket is quiet for ``quiet`` seconds."""
    frames: list[dict[str, Any]] = []
    while True:
        try:
            frames.append(recv_json(ws, timeout=quiet))
        except TimeoutError:
            return frames


@contextlib.contextmanager
def kiosk_socket(backend: Backend) -> Iterator[Any]:
    with ws_connect(backend) as ws:
        yield ws
