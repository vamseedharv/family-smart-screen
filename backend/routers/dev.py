"""Dev-only simulator (x-dev-only). Mounted only when FC_ENV=dev, profile mock, loopback, no systemd."""  # noqa: E501

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import Depends, Request, Response

from backend.app.clock import SimClock, to_rfc3339
from backend.app.errors import DomainError
from backend.app.security.auth import KIOSK
from backend.app.security.body import json_body, optional_json_body
from backend.app.security.routes import SecuredRouter
from backend.routers.schemas import (
    SimButtonRequest,
    SimClockRequest,
    SimMediaPlayingRequest,
    SimSensorsRequest,
)
from backend.services.gpio.ports import BUTTON_IDS


def build_router() -> SecuredRouter:
    router = SecuredRouter()

    async def press_button(
        button: str,
        request: Request,
        body: SimButtonRequest | None = Depends(optional_json_body(SimButtonRequest)),  # noqa: B008
    ) -> Response:
        if button not in BUTTON_IDS:
            raise DomainError(404, "resource.not_found", "Unknown button")
        press = body.press if body else "short"
        request.app.state.hardware.sim_press(button, press)
        return Response(status_code=202)

    async def sensors(
        request: Request,
        body: SimSensorsRequest = Depends(json_body(SimSensorsRequest)),  # noqa: B008
    ) -> Response:
        if body.pir_motion is None and body.light_lux is None:
            raise DomainError(
                422,
                "validation.failed",
                errors=[{"field": "", "message": "pir_motion or light_lux is required"}],
            )
        hw = request.app.state.hardware
        if body.pir_motion is not None and hw.mock_presence is not None:
            hw.mock_presence.inject(body.pir_motion)
        if body.light_lux is not None and hw.mock_light is not None:
            hw.mock_light.inject(body.light_lux)
        request.app.state.health.refresh()
        return Response(status_code=202)

    async def clock(
        request: Request,
        body: SimClockRequest = Depends(json_body(SimClockRequest)),  # noqa: B008
    ) -> dict[str, Any]:
        sim: SimClock = request.app.state.sim_clock
        if body.offset_seconds is not None and body.set_to is not None:
            raise DomainError(
                422,
                "validation.failed",
                errors=[{"field": "", "message": "give offset_seconds or set_to, not both"}],
            )
        if body.offset_seconds is not None:
            sim.set_offset_seconds(body.offset_seconds)
        elif body.set_to is not None:
            try:
                sim.set_to(datetime.fromisoformat(body.set_to.replace("Z", "+00:00")))
            except ValueError:
                raise DomainError(
                    422,
                    "validation.failed",
                    errors=[{"field": "set_to", "message": "must be an RFC 3339 date-time"}],
                ) from None
        return {"now": to_rfc3339(sim.now())}

    async def media_playing(
        request: Request,
        body: SimMediaPlayingRequest = Depends(json_body(SimMediaPlayingRequest)),  # noqa: B008
    ) -> Response:
        modes = request.app.state.modes
        modes.set_media_playing(body.playing)
        modes.touch()
        return Response(status_code=204)

    kw: dict[str, Any] = {"scheme": KIOSK, "dev_only": True}
    router.add("/api/v1/dev/sim/buttons/{button}", press_button, method="POST", **kw)
    router.add("/api/v1/dev/sim/sensors", sensors, method="POST", **kw)
    # The clock hook itself is not user activity.
    router.add("/api/v1/dev/sim/clock", clock, method="PUT", activity=False, **kw)
    router.add("/api/v1/dev/sim/media-playing", media_playing, method="PUT", **kw)
    return router
