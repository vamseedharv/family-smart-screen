"""sd_notify wrapper (Type=notify, WatchdogSec=30). A no-op when NOTIFY_SOCKET is unset (Windows, CI)."""  # noqa: E501

from __future__ import annotations

import os
from typing import Protocol

import sdnotify


class Notifier(Protocol):
    def ready(self) -> None: ...
    def watchdog(self) -> None: ...
    def status(self, text: str) -> None: ...


class SystemdNotifier:
    def __init__(self) -> None:
        self._notifier = sdnotify.SystemdNotifier() if os.environ.get("NOTIFY_SOCKET") else None

    def ready(self) -> None:
        if self._notifier:
            self._notifier.notify("READY=1")

    def watchdog(self) -> None:
        if self._notifier:
            self._notifier.notify("WATCHDOG=1")

    def status(self, text: str) -> None:
        if self._notifier:
            self._notifier.notify(f"STATUS={text}")


class RecordingNotifier:
    """Test double: records the messages that would reach systemd."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def ready(self) -> None:
        self.messages.append("READY=1")

    def watchdog(self) -> None:
        self.messages.append("WATCHDOG=1")

    def status(self, text: str) -> None:
        self.messages.append(f"STATUS={text}")


def watchdog_interval_seconds(default: float = 10.0) -> float:
    """Half of WATCHDOG_USEC (systemd advice); ``default`` when not set."""
    raw = os.environ.get("WATCHDOG_USEC")
    if raw and raw.isdigit() and int(raw) > 0:
        return max(0.5, int(raw) / 1_000_000 / 2)
    return default
