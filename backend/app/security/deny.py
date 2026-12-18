"""Raw-ASGI helpers: security headers, problem responses and WebSocket denial responses."""

from __future__ import annotations

import json
from collections.abc import MutableMapping
from typing import Any

from starlette.types import Message, Receive, Scope, Send

from backend.app.errors import PROBLEM_MEDIA_TYPE, problem_body

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob: data:; "
    "media-src 'self' blob:; font-src 'self'; connect-src 'self'; object-src 'none'; "
    "base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
)
SECURITY_HEADERS: dict[str, str] = {
    "content-security-policy": CSP,
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "permissions-policy": "microphone=(), camera=(), geolocation=(), usb=(), payment=()",
}


def apply_security_headers(message: MutableMapping[str, Any], path: str) -> None:
    """Set the SEC-20 headers on an ``*.response.start`` message (replacing any existing)."""
    wanted = dict(SECURITY_HEADERS)
    if path.startswith("/api"):
        wanted["cache-control"] = "no-store"
    existing = [(k, v) for k, v in message.get("headers", []) if k.decode().lower() not in wanted]
    existing.extend((k.encode(), v.encode()) for k, v in wanted.items())
    message["headers"] = existing


async def deny(  # noqa: PLR0917
    scope: Scope,
    receive: Receive,
    send: Send,
    status: int,
    code: str,
    title: str | None = None,
    *,
    params: dict[str, Any] | None = None,
) -> None:
    """Answer a refused request. For a WebSocket upgrade this is an HTTP denial response sent
    before the handshake completes (ADR-028 D3); there is never a close frame."""
    body = json.dumps(problem_body(status, code, title, params=params)).encode()
    headers = [
        (b"content-type", PROBLEM_MEDIA_TYPE.encode()),
        (b"content-length", str(len(body)).encode()),
    ]
    if scope["type"] == "websocket":
        await receive()  # websocket.connect
        if "websocket.http.response" in scope.get("extensions", {}):
            await send(
                {"type": "websocket.http.response.start", "status": status, "headers": headers}
            )
            await send({"type": "websocket.http.response.body", "body": body})
        else:  # server without the extension: fail closed
            await send({"type": "websocket.close", "code": 1008})
        return
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def message_is_response_start(message: Message) -> bool:
    return message["type"] in {"http.response.start", "websocket.http.response.start"}
