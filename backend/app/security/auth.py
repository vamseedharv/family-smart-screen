"""Caller-scheme dependencies (ADR-017 item 8, ADR-014). Default deny.

P1 schemes: ``public``, ``kioskClient`` (loopback peer + ``X-FC-Client: kiosk``), the combined
``kioskClient | adminSession`` and ``internalToken`` (voice IPC). ``adminSession`` itself ships in
P3 (US-094): until then the admin branch never authenticates, so those routes are kiosk-only.
"""

from __future__ import annotations

import hmac
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Request
from starlette.websockets import WebSocket

from backend.app.errors import DomainError
from backend.app.security.trust import STATE_CHANGING, is_loopback_peer

KIOSK_HEADER = "x-fc-client"


@dataclass(frozen=True)
class Scheme:
    """A route's declared auth: the contract names it may be called with (any one suffices)."""

    names: tuple[str, ...]

    @property
    def is_public(self) -> bool:
        return self.names == ("public",)


PUBLIC = Scheme(("public",))
KIOSK = Scheme(("kioskClient",))
KIOSK_OR_ADMIN = Scheme(("kioskClient", "adminSession"))
INTERNAL_TOKEN = Scheme(("internalToken",))


def request_is_kiosk(request: Request) -> bool:
    return is_loopback_peer(request.scope) and request.headers.get(KIOSK_HEADER) == "kiosk"


async def _require_kiosk(request: Request, *, activity: bool = True) -> None:
    if not request_is_kiosk(request):
        raise DomainError(401, "auth.required", "Unauthorized")
    if activity and request.method in STATE_CHANGING:
        # Any state-changing kiosk REST call is user activity (US-006).
        request.app.state.modes.touch()


async def kiosk_client(request: Request) -> None:
    await _require_kiosk(request)


async def kiosk_client_no_activity(request: Request) -> None:
    await _require_kiosk(request, activity=False)


async def public(request: Request) -> None:
    return None


def dependency_for(
    scheme: Scheme, *, activity: bool = True
) -> Callable[[Request], Awaitable[None]]:
    if scheme.is_public:
        return public
    if set(scheme.names) <= {"kioskClient", "adminSession"}:
        return kiosk_client if activity else kiosk_client_no_activity
    raise ValueError(f"no HTTP dependency for scheme {scheme.names}")


def ws_is_kiosk(websocket: WebSocket) -> bool:
    return is_loopback_peer(websocket.scope) and websocket.query_params.get("client") == "kiosk"


def bearer_token_matches(header: str | None, expected: str) -> bool:
    """Constant-time check of ``Authorization: Bearer <token>`` (SEC-06)."""
    if not header or not expected:
        return False
    scheme, _, supplied = header.partition(" ")
    if scheme.lower() != "bearer" or not supplied:
        return False
    return hmac.compare_digest(supplied.encode(), expected.encode())
