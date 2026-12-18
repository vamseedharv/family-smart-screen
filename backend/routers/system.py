"""P1 system routes: health, capabilities, integrations, state, settings (openapi.yaml tags system, settings)."""  # noqa: E501

from __future__ import annotations

from typing import Any

from fastapi import Request

from backend.app.security.auth import KIOSK_OR_ADMIN, PUBLIC
from backend.app.security.routes import SecuredRouter
from backend.app.security.trust import is_loopback_peer


def build_router() -> SecuredRouter:
    router = SecuredRouter()

    async def get_health(request: Request) -> dict[str, Any]:
        # SEC-37: only loopback callers (and, from P3, admin sessions) see the full body.
        report: dict[str, Any] = await request.app.state.health.report(
            full=is_loopback_peer(request.scope)
        )
        return report

    async def get_capabilities(request: Request) -> dict[str, Any]:
        return request.app.state.health.capabilities()  # type: ignore[no-any-return]

    async def list_integrations(request: Request) -> list[dict[str, Any]]:
        return request.app.state.registry.statuses()  # type: ignore[no-any-return]

    async def get_state(request: Request) -> dict[str, Any]:
        return request.app.state.health.snapshot()  # type: ignore[no-any-return]

    async def get_settings(request: Request) -> dict[str, Any]:
        return request.app.state.settings.ui_view()  # type: ignore[no-any-return]

    async def diagnostics(request: Request) -> dict[str, Any]:
        report: dict[str, Any] = request.app.state.metrics.report()
        return report

    router.add("/api/v1/admin/diagnostics", diagnostics, method="GET", scheme=KIOSK_OR_ADMIN)
    router.add("/api/v1/health", get_health, method="GET", scheme=PUBLIC)
    router.add("/api/v1/capabilities", get_capabilities, method="GET", scheme=KIOSK_OR_ADMIN)
    router.add("/api/v1/integrations", list_integrations, method="GET", scheme=KIOSK_OR_ADMIN)
    router.add("/api/v1/state", get_state, method="GET", scheme=KIOSK_OR_ADMIN)
    router.add("/api/v1/settings", get_settings, method="GET", scheme=KIOSK_OR_ADMIN)
    return router
