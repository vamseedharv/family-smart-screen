"""Injectable Clock port (ADR-028 D10): no system-clock patching in tests, one hook for simClock."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Timezone-aware UTC time."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class SimClock:
    """Real time plus an offset; driven by ``PUT /api/v1/dev/sim/clock`` (dev only)."""

    def __init__(self, offset: timedelta = timedelta(0)) -> None:
        self._offset = offset

    def now(self) -> datetime:
        return datetime.now(UTC) + self._offset

    def set_offset_seconds(self, seconds: int) -> None:
        self._offset = timedelta(seconds=seconds)

    def set_to(self, target: datetime) -> None:
        aware = target if target.tzinfo else target.replace(tzinfo=UTC)
        self._offset = aware.astimezone(UTC) - datetime.now(UTC)


class FakeClock:
    """Deterministic clock for tests: only moves when told to."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)


def to_rfc3339(moment: datetime) -> str:
    """RFC 3339 UTC with millisecond precision and a ``Z`` suffix (contract convention)."""
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")
