"""Health, capabilities and the state snapshot (US-001, US-004, US-009, US-010; ADR-028 D8)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from backend import __version__
from backend.app.clock import Clock, to_rfc3339
from backend.app.egress import OutboundHttp
from backend.app.events import EventBus
from backend.app.hardware import Hardware
from backend.app.integrations import IntegrationRegistry
from backend.app.modes import MODE_CYCLE, MODES, ModeManager
from backend.config.settings import Settings

logger = logging.getLogger("fc.health")

SUBSYSTEM_ORDER = (
    "buttons",
    "audio_out",
    "mic",
    "pir",
    "light",
    "display",
    "voice",
    "ollama",
    "scheduler",
)
HARDWARE_KEYS = ("buttons", "audio_out", "mic", "pir", "light", "display")
FEATURES = (
    "slideshow",
    "reminders",
    "night",
    "voice",
    "assistant",
    "quiz",
    "local_video",
    "local_music",
    "weather",
)


class OllamaProbe:
    """Loopback probe of Ollama; never raises, never leaves the machine (SEC-25)."""

    def __init__(
        self, outbound: OutboundHttp, url: str, interval: float, on_change: Callable[[], None]
    ) -> None:
        self._outbound = outbound
        self._url = url.rstrip("/") + "/api/tags"
        self._interval = interval
        self._on_change = on_change
        self.status = "absent"

    async def probe_once(self) -> str:
        try:
            response = await self._outbound.get(self._url)
            new = "ok" if response.status_code == 200 else "degraded"
        except Exception:
            new = "absent"
        if new != self.status:
            self.status = new
            self._on_change()
        return new

    async def run(self) -> None:
        while True:
            await self.probe_once()
            await asyncio.sleep(self._interval)

    def start(self) -> asyncio.Task[None]:
        return asyncio.create_task(self.run(), name="fc-ollama-probe")


class VoiceLink:
    """Whether voice.service is connected on /internal/voice (stub in P1, full in P5)."""

    def __init__(self, on_change: Callable[[], None]) -> None:
        self._on_change = on_change
        self.connected = False

    def set_connected(self, value: bool) -> None:
        if value != self.connected:
            self.connected = value
            self._on_change()


class HealthService:
    def __init__(  # noqa: PLR0917
        self,
        settings: Settings,
        clock: Clock,
        bus: EventBus,
        hardware: Hardware,
        registry: IntegrationRegistry,
        modes: ModeManager,
        engine: AsyncEngine,
        scheduler_running: Callable[[], bool],
    ) -> None:
        self.settings = settings
        self.clock = clock
        self.bus = bus
        self.hardware = hardware
        self.registry = registry
        self.modes = modes
        self.engine = engine
        self.scheduler_running = scheduler_running
        self.started_at: datetime = datetime.now(UTC)
        self.voice = VoiceLink(self.refresh)
        self.ollama: OllamaProbe | None = None
        self._last: dict[str, str] = {}
        self._last_caps: dict[str, Any] | None = None

    # ----- statuses ------------------------------------------------------------------------
    def subsystems(self) -> dict[str, str]:
        hw = self.hardware.statuses()
        values: dict[str, str] = {
            **hw,
            "voice": "ok" if self.voice.connected else "absent",
            "ollama": self.ollama.status if self.ollama else "absent",
            "scheduler": "ok" if self.scheduler_running() else "degraded",
        }
        return {key: values[key] for key in SUBSYSTEM_ORDER}

    async def db_status(self) -> str:
        try:
            async with asyncio.timeout(2):
                async with self.engine.connect() as conn:
                    await conn.execute(text("SELECT 1"))
            return "ok"
        except Exception:
            return "error"

    @staticmethod
    def overall(subsystems: dict[str, str], db: str) -> str:
        """ADR-028 D8: degraded if any subsystem is degraded, ollama is absent or db errors."""
        if db == "error" or subsystems["ollama"] == "absent":
            return "degraded"
        return "degraded" if "degraded" in subsystems.values() else "ok"

    async def report(self, *, full: bool) -> dict[str, Any]:
        subsystems = self.subsystems()
        db = await self.db_status()
        status = self.overall(subsystems, db)
        if not full:
            return {"status": status}
        return {
            "status": status,
            "version": __version__,
            "boot_id": self.bus.boot_id,
            "started_at": to_rfc3339(self.started_at),
            "db": db,
            "hardware_profile": self.settings.hardware.profile,
            "subsystems": subsystems,
            "integrations": self.registry.health_map(),
        }

    # ----- capabilities --------------------------------------------------------------------
    def capabilities(self) -> dict[str, Any]:
        subsystems = self.subsystems()
        return {
            # P1: every mode shows its placeholder screen; content is delivered per phase.
            "modes": dict.fromkeys(MODES, False),
            "mode_cycle": [m for m in MODE_CYCLE if self.modes.mode_available(m)],
            "features": dict.fromkeys(FEATURES, False),
            "hardware": {key: subsystems[key] for key in HARDWARE_KEYS},
            "integrations": self.registry.capability_map(),
        }

    # ----- change notification -------------------------------------------------------------
    def refresh(self) -> None:
        """Publish health.changed / capabilities.changed for anything that moved."""
        current = self.subsystems()
        for key, value in current.items():
            if self._last.get(key, value) != value:
                self.bus.publish("health.changed", {"subsystem": key, "status": value})
        self._last = current
        caps = self.capabilities()
        if self._last_caps is not None and caps != self._last_caps:
            self.bus.publish("capabilities.changed", caps)
        self._last_caps = caps

    def prime(self) -> None:
        self._last = self.subsystems()
        self._last_caps = self.capabilities()

    # ----- snapshot ------------------------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        s = self.settings
        subsystems = self.subsystems()
        return {
            "mode": self.modes.state().to_dict(),
            "night": {"active": False, "brightness": 1.0},
            "display_on": True,
            "dnd": False,
            "mic": {
                "available": subsystems["mic"] == "ok",
                "capturing": False,
                "muted": False,
            },
            "active_alerts": [],
            "voice_state": "idle",
            "capabilities": self.capabilities(),
            "server_time": to_rfc3339(self.clock.now()),
            "timezone": s.timezone,
            "ui_language": s.ui_language,
            "elder_mode": s.elder_mode,
            "settings_version": 0,
            "boot_id": self.bus.boot_id,
            "seq": self.bus.seq,
        }


async def cancel(task: asyncio.Task[None] | None) -> None:
    if task is None:
        return
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
