"""Mode routes (US-005). ``PUT /mode``, cycle and home are kioskClient only (A-21)."""

from __future__ import annotations

from typing import Any

from fastapi import Depends, Request

from backend.app.security.auth import KIOSK, KIOSK_OR_ADMIN
from backend.app.security.body import json_body
from backend.app.security.routes import SecuredRouter
from backend.routers.schemas import ModeChangeRequest


def build_router() -> SecuredRouter:
    router = SecuredRouter()

    async def get_mode(request: Request) -> dict[str, Any]:
        return request.app.state.modes.state().to_dict()  # type: ignore[no-any-return]

    async def set_mode(
        request: Request,
        body: ModeChangeRequest = Depends(json_body(ModeChangeRequest)),  # noqa: B008
    ) -> dict[str, Any]:
        # SEC-106: a no-PIN kiosk caller cannot claim voice, button or admin as the cause; those
        # reasons are set by the server from the authenticated channel only.
        reason = body.reason if body.reason in {"touch", "api"} else "touch"
        return request.app.state.modes.set_mode(body.mode, reason).to_dict()  # type: ignore[no-any-return]

    async def cycle_mode(request: Request) -> dict[str, Any]:
        return request.app.state.modes.cycle().to_dict()  # type: ignore[no-any-return]

    async def go_home(request: Request) -> dict[str, Any]:
        return request.app.state.modes.go_home().to_dict()  # type: ignore[no-any-return]

    router.add("/api/v1/mode", get_mode, method="GET", scheme=KIOSK_OR_ADMIN)
    router.add("/api/v1/mode", set_mode, method="PUT", scheme=KIOSK)
    router.add("/api/v1/mode/cycle", cycle_mode, method="POST", scheme=KIOSK)
    router.add("/api/v1/mode/home", go_home, method="POST", scheme=KIOSK)
    return router
