"""Default-deny route inventory (ADR-017 item 8, SEC-02, KPI-08).

Every HTTP route is created through ``SecuredRouter.add`` with an explicit ``Scheme`` that is also
stored in ``openapi_extra['x-fc-auth']``. ``enforce_route_inventory`` refuses to start the app if
any mounted route (HTTP or WebSocket) lacks a declared scheme.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fastapi import APIRouter, Depends, FastAPI
from fastapi.routing import APIRoute, APIWebSocketRoute
from starlette.routing import BaseRoute, Mount, Route

from backend.app.security.auth import Scheme, dependency_for

AUTH_KEY = "x-fc-auth"
DEV_ONLY_KEY = "x-fc-dev-only"
# Routes FastAPI adds itself in dev (docs); allowed only because they are unmounted in prod.
_DOC_PATHS = frozenset({"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc"})


class RouteInventoryError(RuntimeError):
    """A mounted route has no declared auth scheme."""


@dataclass(frozen=True)
class InventoryEntry:
    method: str
    path: str
    scheme: tuple[str, ...]
    dev_only: bool = False


class SecuredRouter(APIRouter):
    def add(
        self,
        path: str,
        endpoint: Callable[..., Any],
        *,
        method: str,
        scheme: Scheme,
        activity: bool = True,
        dev_only: bool = False,
        **kwargs: Any,
    ) -> None:
        extra: dict[str, Any] = {AUTH_KEY: list(scheme.names)}
        if dev_only:
            extra[DEV_ONLY_KEY] = True
        self.add_api_route(
            path,
            endpoint,
            methods=[method],
            dependencies=[Depends(dependency_for(scheme, activity=activity))],
            openapi_extra=extra,
            **kwargs,
        )


def mount(app: FastAPI, router: SecuredRouter) -> None:
    """Attach the router's concrete routes to the app.

    ``include_router`` wraps routers lazily (FastAPI >= 0.16x ``_IncludedRouter``), which hides the
    individual routes from the inventory; copying the APIRoute objects keeps them inspectable.
    """
    app.router.routes.extend(router.routes)


def register_websocket(
    app: FastAPI, path: str, endpoint: Callable[..., Any], scheme: Scheme
) -> None:
    app.add_api_websocket_route(path, endpoint)
    app.state.ws_schemes[path] = scheme.names


def _http_entries(route: APIRoute) -> list[InventoryEntry]:
    extra = route.openapi_extra or {}
    names = extra.get(AUTH_KEY)
    if not names:
        raise RouteInventoryError(
            f"route {sorted(route.methods or set())} {route.path} has no auth scheme"
        )
    return [
        InventoryEntry(m, route.path, tuple(names), bool(extra.get(DEV_ONLY_KEY)))
        for m in sorted(route.methods or set())
        if m != "HEAD"
    ]


def route_inventory(app: FastAPI) -> list[InventoryEntry]:
    """List every mounted route with its declared scheme; raise if any has none."""
    entries: list[InventoryEntry] = []
    ws_schemes: dict[str, tuple[str, ...]] = getattr(app.state, "ws_schemes", {})
    static_mounts: set[str] = getattr(app.state, "static_mounts", set())
    docs_enabled = app.docs_url is not None
    for route in app.routes:
        entries.extend(_inventory_for(route, ws_schemes, static_mounts, docs_enabled))
    return entries


def _inventory_for(
    route: BaseRoute,
    ws_schemes: dict[str, tuple[str, ...]],
    static_mounts: set[str],
    docs_enabled: bool,
) -> list[InventoryEntry]:
    if isinstance(route, APIRoute):
        return _http_entries(route)
    if isinstance(route, APIWebSocketRoute):
        names = ws_schemes.get(route.path)
        if not names:
            raise RouteInventoryError(f"websocket {route.path} has no auth scheme")
        return [InventoryEntry("WEBSOCKET", route.path, names)]
    if isinstance(route, Mount) and (route.path or "/") in static_mounts:
        return [InventoryEntry("GET", route.path or "/", ("public",))]
    if isinstance(route, Route) and docs_enabled and route.path in _DOC_PATHS:
        return [InventoryEntry("GET", route.path, ("public",), dev_only=True)]
    raise RouteInventoryError(f"mounted route {getattr(route, 'path', route)!r} has no auth scheme")


def enforce_route_inventory(app: FastAPI) -> list[InventoryEntry]:
    return route_inventory(app)
