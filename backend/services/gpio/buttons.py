"""ButtonService: debounce, rate limit, ``button.pressed`` event and activity (US-009, SEC-39).

Both the real GPIO driver and the dev simulator feed ``handle``; the MODE button does not call
cycleMode until US-029 (P3), and SNOOZE/DONE has no effect until reminders exist (P3).
"""

from __future__ import annotations

import logging
from collections import deque
from datetime import datetime, timedelta

from backend.app.clock import Clock, to_rfc3339
from backend.app.events import EventBus
from backend.app.modes import ModeManager
from backend.services.gpio.ports import ButtonId, ButtonInput, PressType, Status

logger = logging.getLogger("fc.buttons")


class ButtonService:
    def __init__(
        self,
        source: ButtonInput,
        bus: EventBus,
        modes: ModeManager,
        clock: Clock,
        *,
        debounce_ms: int,
        max_per_second: int,
    ) -> None:
        self._source = source
        self._bus = bus
        self._modes = modes
        self._clock = clock
        self._debounce = timedelta(milliseconds=debounce_ms)
        self._max = max_per_second
        self._last: dict[str, datetime] = {}
        self._window: deque[datetime] = deque()
        self.dropped = 0

    def start(self) -> Status:
        return self._source.start(self.handle)

    def stop(self) -> None:
        self._source.stop()

    def handle(self, button: ButtonId, press: PressType) -> bool:
        """Returns True if the press was accepted."""
        now = self._clock.now()
        last = self._last.get(button)
        if last is not None and now - last < self._debounce:
            self.dropped += 1
            return False
        while self._window and now - self._window[0] >= timedelta(seconds=1):
            self._window.popleft()
        if len(self._window) >= self._max:
            self.dropped += 1
            logger.warning("button rate limit hit", extra={"fields": {"button": button}})
            return False
        self._last[button] = now
        self._window.append(now)
        self._modes.touch()
        self._bus.publish(
            "button.pressed",
            {
                "button": button,
                "press": press,
                "ts": to_rfc3339(now),
                "source": self._source.source,
            },
        )
        return True
