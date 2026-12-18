"""Request-trust middleware (ADR-017, ADR-028 D1): headers, request id, Host and Origin checks.

Order of checks (first failure answers): Host 400, Origin 403. Peer identity is the TCP peer only;
proxy headers are never read (uvicorn runs with ``--no-proxy-headers``). No CORS headers exist.
"""

from __future__ import annotations

import ipaddress
import logging
import re
import time
import uuid
from typing import Any
from urllib.parse import urlsplit

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.app.errors import problem_body
from backend.app.requestctx import set_request_id
from backend.app.security.deny import (
    apply_security_headers,
    deny,
    message_is_response_start,
)
from backend.config.settings import Settings

logger = logging.getLogger("fc.request")

STATE_CHANGING = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
VOICE_PATH = "/internal/voice"
DEV_ORIGIN = "http://localhost:5173"
DEV_HOST = "localhost:5173"


def is_loopback_peer(scope: Scope) -> bool:
    client = scope.get("client")
    if not client:
        return False
    try:
        return ipaddress.ip_address(client[0]).is_loopback
    except ValueError:
        return False


def split_list(raw: str) -> list[str]:
    return [item.strip().lower() for item in raw.split(",") if item.strip()]


class TrustPolicy:
    """Constant allow-lists built from configuration at startup (never from the request)."""

    def __init__(self, settings: Settings) -> None:
        port = settings.port
        self.hosts: frozenset[str] = frozenset(
            {f"127.0.0.1:{port}", f"localhost:{port}", *split_list(settings.allowed_hosts)}
            | ({DEV_HOST} if settings.env == "dev" else set())
        )
        self.origins: frozenset[str] = frozenset(
            {f"http://127.0.0.1:{port}", *split_list(settings.allowed_origins)}
            | ({DEV_ORIGIN} if settings.env == "dev" else set())
        )

    def host_ok(self, host: str | None) -> bool:
        return bool(host) and host.lower() in self.hosts  # type: ignore[union-attr]

    def origin_ok(self, origin: str | None) -> bool:
        return bool(origin) and origin.lower() in self.origins  # type: ignore[union-attr]

    def referer_ok(self, referer: str | None) -> bool:
        if not referer:
            return False
        parts = urlsplit(referer)
        if not parts.scheme or not parts.netloc:
            return False
        return f"{parts.scheme}://{parts.netloc}".lower() in self.origins


class SecurityMiddleware:
    """Outermost layer: security headers on every response, request id, access log, Host/Origin,
    and a last-resort 500 problem so that even failures carry the headers and leak nothing."""

    def __init__(self, app: ASGIApp, policy: TrustPolicy, metrics: Any = None) -> None:
        self.app = app
        self.policy = policy
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self.app(scope, receive, send)
            return
        headers = Headers(scope=scope)
        supplied = headers.get("x-request-id")
        request_id = supplied if supplied and _REQUEST_ID_RE.match(supplied) else uuid.uuid4().hex
        set_request_id(request_id)
        path = scope["path"]
        started = time.perf_counter()
        status_holder = {"status": 0, "started": False}

        async def send_wrapped(message: Message) -> None:
            if message_is_response_start(message):
                status_holder["status"] = int(message.get("status", 0))
                status_holder["started"] = True
                apply_security_headers(message, path)
                if message["type"] == "http.response.start":
                    message["headers"] = [
                        *message["headers"],
                        (b"x-request-id", request_id.encode()),
                    ]
            await send(message)

        try:
            if not await self._trusted(scope, receive, send_wrapped, headers):
                return
            await self.app(scope, receive, send_wrapped)
        except Exception as exc:
            logger.error("unhandled error", extra={"fields": {"error_type": type(exc).__name__}})
            if not status_holder["started"] and scope["type"] == "http":
                await deny(
                    scope, receive, send_wrapped, 500, "server.internal_error", "Internal error"
                )
            elif scope["type"] == "http":
                raise
        finally:
            if scope["type"] == "http":
                if self.metrics is not None:
                    self.metrics.observe("http_request", (time.perf_counter() - started) * 1000)
                    self.metrics.count(f"http_{status_holder['status'] // 100}xx")
                logger.info(
                    "request",
                    extra={
                        "fields": {
                            "method": scope["method"],
                            "path": path,
                            "status": status_holder["status"],
                            "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                            "peer": "loopback" if is_loopback_peer(scope) else "remote",
                        }
                    },
                )

    async def _trusted(self, scope: Scope, receive: Receive, send: Send, headers: Headers) -> bool:
        if not self.policy.host_ok(headers.get("host")):
            await deny(scope, receive, send, 400, "request.bad_host", "Host not allowed")
            return False
        origin = headers.get("origin")
        if scope["type"] == "websocket":
            if scope["path"] == VOICE_PATH:
                if origin is not None:  # SEC-01d: no browser can reach the voice channel
                    await deny(
                        scope, receive, send, 403, "request.bad_origin", "Origin not allowed"
                    )
                    return False
            elif not self.policy.origin_ok(origin):
                await deny(scope, receive, send, 403, "request.bad_origin", "Origin not allowed")
                return False
        elif scope["method"] in STATE_CHANGING and not (
            self.policy.origin_ok(origin)
            or (not origin and self.policy.referer_ok(headers.get("referer")))
        ):
            await deny(scope, receive, send, 403, "request.bad_origin", "Origin not allowed")
            return False
        return True


__all__ = ["SecurityMiddleware", "TrustPolicy", "is_loopback_peer", "problem_body"]
