"""ASGI entry point and app factory.

Run (dev): ``uv run python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers``

``app`` is built lazily on first access so importing this module never needs secrets; an invalid or
refused configuration prints one problem line (file and key, never a value) and exits with code 78.
"""  # noqa: E501

from __future__ import annotations

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler  # type: ignore[import-untyped]
from fastapi import FastAPI, WebSocket
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from backend import __version__
from backend.app.clock import Clock, SimClock, SystemClock
from backend.app.egress import OutboundHttp
from backend.app.errors import install_error_handlers
from backend.app.events import KIOSK, EventBus
from backend.app.hardware import Hardware, build_hardware
from backend.app.health import HealthService, OllamaProbe, cancel
from backend.app.integrations import IntegrationRegistry
from backend.app.logging import configure_logging
from backend.app.metrics import Metrics
from backend.app.modes import ModeManager
from backend.app.security.auth import INTERNAL_TOKEN, ws_is_kiosk
from backend.app.security.auth import KIOSK as KIOSK_SCHEME
from backend.app.security.routes import enforce_route_inventory, mount, register_websocket
from backend.app.security.trust import SecurityMiddleware, TrustPolicy
from backend.app.systemd import Notifier, SystemdNotifier, watchdog_interval_seconds
from backend.app.voice_bridge import VoiceBridge
from backend.app.ws_hub import WsHub, deny_ws
from backend.config import ConfigError, Settings, load_settings
from backend.config.policy import dev_surfaces_enabled, enforce_startup_policy
from backend.config.settings import database_path
from backend.db.engine import harden_db_files, make_async_engine, secure_data_dir
from backend.routers import dev as dev_routes
from backend.routers import modes as mode_routes
from backend.routers import system as system_routes

logger = logging.getLogger("fc.app")
EXIT_CONFIG = 78
_RESERVED_PREFIXES = (
    "/api",
    "/ws",
    "/media",
    "/internal",
    "/docs",
    "/redoc",
    "/openapi",
)


class SpaFiles(StaticFiles):
    """Serves frontend/dist; unknown non-API paths fall back to index.html (client-side routes)."""

    async def get_response(self, path: str, scope: Scope) -> Any:
        # Never serve the shell for API, docs or socket paths, and answer 404 (not 405) for any method.  # noqa: E501
        if scope["path"].startswith(_RESERVED_PREFIXES):
            raise StarletteHTTPException(404)
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code == 404 and not scope["path"].startswith(_RESERVED_PREFIXES):
                return await super().get_response("index.html", scope)
            raise


def create_app(  # noqa: PLR0915
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    notifier: Notifier | None = None,
    button_input: Any = None,
    start_ollama_probe: bool = True,
) -> FastAPI:
    """Build the application. Refuses to build on a configuration the product will not run with."""
    effective = settings if settings is not None else load_settings()
    enforce_startup_policy(effective)
    configure_logging(effective.log_level, effective.secret_values())
    for name, value in (  # model libraries must never download (SEC-31)
        ("HF_HUB_OFFLINE", "1"),
        ("HF_HUB_DISABLE_TELEMETRY", "1"),
        ("TRANSFORMERS_OFFLINE", "1"),
    ):
        os.environ.setdefault(name, value)

    dev = dev_surfaces_enabled(effective)
    sim_clock = SimClock() if dev else None
    the_clock: Clock = clock or sim_clock or SystemClock()
    notify: Notifier = notifier or SystemdNotifier()

    bus = EventBus(the_clock)
    metrics = Metrics()
    modes = ModeManager(
        clock=the_clock,
        bus=bus,
        timeout_minutes=lambda: app.state.settings.modes.inactivity_timeout_minutes,
    )
    registry = IntegrationRegistry(effective)
    outbound = OutboundHttp(registry)
    hardware: Hardware = build_hardware(effective, bus, modes, the_clock, button_input=button_input)
    db_file = database_path(effective.data_dir)
    engine = make_async_engine(db_file)
    scheduler = AsyncIOScheduler(timezone="UTC")
    health = HealthService(
        effective, the_clock, bus, hardware, registry, modes, engine, lambda: scheduler.running
    )
    health.ollama = OllamaProbe(
        outbound, effective.ollama_url, effective.llm.probe_interval_seconds, health.refresh
    )
    hub = WsHub(bus, health, modes, the_clock)
    bridge = VoiceBridge(
        effective.internal_token.get_secret_value() if effective.internal_token else "",
        bus,
        health,
        modes,
        the_clock,
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        secure_data_dir(effective.data_dir)
        hardware.start()
        health.prime()
        scheduler.start()
        timer = modes.start()
        probe_task = health.ollama.start() if (start_ollama_probe and health.ollama) else None
        watchdog_task = asyncio.create_task(_watchdog(notify, scheduler))
        logger.info("effective config", extra={"fields": {"config": effective.log_view()}})
        notify.status("running")
        notify.ready()
        try:
            yield
        finally:
            await ModeManager.stop(timer)
            await cancel(probe_task)
            await cancel(watchdog_task)
            scheduler.shutdown(wait=False)
            hardware.stop()
            await engine.dispose()
            harden_db_files(db_file)

    app = FastAPI(
        title="Family Companion API",
        version=__version__,
        docs_url="/docs" if dev else None,
        redoc_url="/redoc" if dev else None,
        openapi_url="/openapi.json" if dev else None,
        lifespan=lifespan,
    )
    app.state.settings = effective
    app.state.clock = the_clock
    app.state.sim_clock = sim_clock
    app.state.bus = bus
    app.state.metrics = metrics
    app.state.modes = modes
    app.state.registry = registry
    app.state.outbound = outbound
    app.state.hardware = hardware
    app.state.health = health
    app.state.hub = hub
    app.state.scheduler = scheduler
    app.state.ws_schemes = {}
    app.state.static_mounts = set()

    mount(app, system_routes.build_router())
    mount(app, mode_routes.build_router())
    if dev:
        mount(app, dev_routes.build_router())

    async def ws_endpoint(websocket: WebSocket) -> None:
        if not ws_is_kiosk(websocket):  # default deny: admin sockets arrive with US-094 (P3)
            await deny_ws(websocket, 403, "auth.forbidden", "Forbidden")
        elif not hub.try_reserve():
            await deny_ws(websocket, 403, "ws.too_many_clients", "Too many clients")
        else:
            await hub.serve(websocket, KIOSK)

    async def voice_endpoint(websocket: WebSocket) -> None:
        await bridge.serve(websocket)

    register_websocket(app, "/ws", ws_endpoint, KIOSK_SCHEME)
    register_websocket(app, "/internal/voice", voice_endpoint, INTERNAL_TOKEN)

    dist = Path(effective.frontend_dist)
    if (dist / "index.html").is_file():
        app.mount("/", SpaFiles(directory=dist, html=True), name="spa")
        app.state.static_mounts.add("/")

    install_error_handlers(app)
    app.add_middleware(SecurityMiddleware, policy=TrustPolicy(effective), metrics=metrics)
    enforce_route_inventory(app)  # refuses to start if any route lacks a declared scheme
    return app


async def _watchdog(notify: Notifier, scheduler: AsyncIOScheduler) -> None:
    interval = watchdog_interval_seconds()
    while True:
        if scheduler.running:  # only ping while the event loop and the scheduler are alive
            notify.watchdog()
        await asyncio.sleep(interval)


def __getattr__(name: str) -> FastAPI:
    """Lazy ``app`` for uvicorn: a bad configuration exits cleanly with a one-line reason."""
    if name != "app":
        raise AttributeError(name)
    try:
        instance = create_app()
    except ConfigError as exc:
        sys.stderr.write(f'{{"level":"CRITICAL","msg":{_json(str(exc))}}}\n')
        raise SystemExit(EXIT_CONFIG) from None
    globals()["app"] = instance
    return instance


def _json(text: str) -> str:
    import json  # noqa: PLC0415

    return json.dumps(text)


__all__ = ["create_app"]
