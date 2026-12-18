"""ModeManager: the backend owns the mode, the UI is a projection (ADR-006, US-005, US-006).

Mode classes: base (photo_frame, night), replace (music, video, quiz, admin) and transient (ask,
reminder_alert; pushed on a return stack, max depth 3). ``reminder_alert`` pre-empts every mode, is
exempt from inactivity and cannot be requested through the API. Time comes from the Clock port so
tests never touch the system clock.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Final

from backend.app.clock import Clock, to_rfc3339
from backend.app.errors import DomainError
from backend.app.events import EventBus

logger = logging.getLogger("fc.modes")

MODES: Final = (
    "photo_frame",
    "night",
    "video",
    "music",
    "ask",
    "reminder_alert",
    "quiz",
    "admin",
)
BASE_MODES: Final = frozenset({"photo_frame", "night"})
MEDIA_MODES: Final = frozenset({"video", "music"})
MODE_CYCLE: Final = ("photo_frame", "music", "video", "ask")
MAX_STACK: Final = 3
ALERT: Final = "reminder_alert"
POLL_SECONDS: Final = 1.0


@dataclass
class _Entry:
    mode: str
    deadline: datetime | None


@dataclass(frozen=True)
class ModeSnapshot:
    mode: str
    base: str
    stack: list[str]
    inactivity_deadline: datetime | None
    media_playing: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode": self.mode,
            "base": self.base,
            "stack": list(self.stack),
            "inactivity_deadline": (
                to_rfc3339(self.inactivity_deadline) if self.inactivity_deadline else None
            ),
            "media_playing": self.media_playing,
        }


def _always_false() -> bool:
    return False


def _always_available(_mode: str) -> bool:
    return True


@dataclass
class ModeManager:
    clock: Clock
    bus: EventBus
    timeout_minutes: Callable[[], int]
    night_active: Callable[[], bool] = _always_false
    mode_available: Callable[[str], bool] = _always_available
    mode: str = field(init=False)
    _stack: list[_Entry] = field(default_factory=list, init=False)
    _deadline: datetime | None = field(default=None, init=False)
    _media_playing: bool = field(default=False, init=False)
    _admin_exit_listeners: list[Callable[[], None]] = field(default_factory=list, init=False)

    def __post_init__(self) -> None:
        self.mode = self.base  # boot mode; no event (US-005)

    # ----- read side -----------------------------------------------------------------------
    @property
    def base(self) -> str:
        return "night" if self.night_active() else "photo_frame"

    @property
    def media_playing(self) -> bool:
        return self._media_playing

    def state(self) -> ModeSnapshot:
        return ModeSnapshot(
            mode=self.mode,
            base=self.base,
            stack=[entry.mode for entry in self._stack],
            inactivity_deadline=self._deadline,
            media_playing=self._media_playing,
        )

    def add_admin_exit_listener(self, listener: Callable[[], None]) -> None:
        """Called whenever the mode leaves ``admin`` (ends the kiosk admin session, US-094)."""
        self._admin_exit_listeners.append(listener)

    # ----- timer helpers -------------------------------------------------------------------
    def _new_deadline(self, mode: str) -> datetime | None:
        if mode in BASE_MODES or mode == ALERT or self._media_playing:
            return None
        return self.clock.now() + timedelta(minutes=self.timeout_minutes())

    def touch(self) -> None:
        """User activity: touch, button, voice, state-changing kiosk REST call, ui.activity."""
        if self.mode == ALERT:
            return
        self._deadline = self._new_deadline(self.mode)

    def set_media_playing(self, playing: bool) -> ModeSnapshot:
        """Actively playing media suspends the timer; paused or ended restarts it (PRD A-19)."""
        self._media_playing = playing
        self._deadline = self._new_deadline(self.mode)
        return self.state()

    def check_inactivity(self) -> bool:
        """Return to the base mode when the deadline passed. True if a transition happened."""
        deadline = self._deadline
        if (
            deadline is None
            or self.mode in BASE_MODES
            or self.mode == ALERT
            or self._media_playing
            or self.clock.now() < deadline
        ):
            return False
        self._apply(self.base, "inactivity", clear_stack=True)
        return True

    async def run(self) -> None:
        """Background loop; started and cancelled by the app lifespan."""
        while True:
            await asyncio.sleep(POLL_SECONDS)
            try:
                self.check_inactivity()
            except Exception:
                logger.exception("inactivity check failed")

    def start(self) -> asyncio.Task[None]:
        return asyncio.create_task(self.run(), name="fc-mode-timer")

    @staticmethod
    async def stop(task: asyncio.Task[None]) -> None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task

    # ----- transitions ---------------------------------------------------------------------
    def _conflict(self, target: str) -> DomainError:
        return DomainError(
            409,
            "mode.transition_not_allowed",
            "Mode transition not allowed",
            params={"from": self.mode, "to": target},
        )

    def _publish(self, previous: str, reason: str) -> None:
        self.bus.publish(
            "mode.changed",
            {
                "mode": self.mode,
                "previous": previous,
                "reason": reason,
                "stack": [entry.mode for entry in self._stack],
            },
        )

    def _apply(
        self, target: str, reason: str, *, clear_stack: bool = False, push: bool = False
    ) -> None:
        previous = self.mode
        if previous == "admin":
            for listener in self._admin_exit_listeners:
                listener()
        if previous in MEDIA_MODES and target not in MEDIA_MODES:
            self._media_playing = False  # leaving the player ends playback
        if push:
            self._stack.append(_Entry(previous, self._deadline))
            del self._stack[:-MAX_STACK]
        elif clear_stack:
            self._stack.clear()
        self.mode = target
        self._deadline = self._new_deadline(target)
        self._publish(previous, reason)

    def set_mode(self, target: str, reason: str = "api") -> ModeSnapshot:
        if ALERT in (self.mode, target):
            raise self._conflict(target)
        if target not in MODES:  # defensive: the schema layer already answers 422
            raise DomainError(
                422, "validation.failed", errors=[{"field": "mode", "message": "unknown mode"}]
            )
        if target == self.mode:
            self.touch()
            return self.state()
        if target == "ask":
            self._apply(target, reason, push=True)
        else:
            self._apply(target, reason, clear_stack=True)
        return self.state()

    def go_home(self) -> ModeSnapshot:
        if self.mode == ALERT:
            raise self._conflict(self.base)
        if self.mode == self.base and not self._stack:
            self.touch()
            return self.state()
        self._apply(self.base, "touch", clear_stack=True)
        return self.state()

    def cycle(self) -> ModeSnapshot:
        if self.mode == ALERT:
            raise DomainError(409, "mode.cycle_blocked", "Mode button ignored during an alert")
        order = [m for m in MODE_CYCLE if self.mode_available(m)]
        if not order:
            raise DomainError(409, "mode.cycle_blocked", "No mode available")
        if self.mode in order:
            target = order[(order.index(self.mode) + 1) % len(order)]
        else:
            target = order[0]
        return self.set_mode(target, "button")

    def enter_alert(self) -> ModeSnapshot:
        """Called by the reminder engine only (P3). Pre-empts every mode."""
        if self.mode == ALERT:
            return self.state()
        self._apply(ALERT, "reminder", push=True)
        return self.state()

    def resolve_alert(self) -> ModeSnapshot:
        """Alert acknowledged: pop to the remembered mode, or the base mode if it timed out."""
        if self.mode != ALERT:
            return self.state()
        remembered = self._stack.pop() if self._stack else None
        reason = "resolved"
        target = self.base
        if remembered is not None:
            expired = remembered.deadline is not None and remembered.deadline <= self.clock.now()
            if remembered.mode == "admin":
                reason = "admin_session_ended"  # the alert ended the kiosk admin session (A-21)
                self._stack.clear()
                for listener in self._admin_exit_listeners:
                    listener()
            elif not expired and remembered.mode not in BASE_MODES:
                target = remembered.mode
            else:
                self._stack.clear()
        previous = self.mode
        self.mode = target
        self._deadline = self._new_deadline(target)
        self._publish(previous, reason)
        return self.state()
