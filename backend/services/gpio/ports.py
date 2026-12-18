"""Hardware ports (ADR-012): adapters are chosen by ``hardware.profile``; mocks drive the tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal, Protocol

ButtonId = Literal["snooze_done", "mode", "mute", "ask"]
PressType = Literal["short", "long"]
BUTTON_IDS: tuple[str, ...] = ("snooze_done", "mode", "mute", "ask")
PRESS_TYPES: tuple[str, ...] = ("short", "long")
Status = Literal["ok", "degraded", "absent"]

PressCallback = Callable[[ButtonId, PressType], object]


class ButtonInput(Protocol):
    source: Literal["gpio", "mock"]

    def start(self, on_press: PressCallback) -> Status:
        """Begin delivering presses; returns the subsystem status (ok / degraded if unusable)."""
        ...

    def stop(self) -> None: ...


class PresenceSensor(Protocol):
    def status(self) -> Status: ...
    def read(self) -> bool | None: ...


class LightSensor(Protocol):
    def status(self) -> Status: ...
    def read(self) -> float | None: ...


class DisplayControl(Protocol):
    def status(self) -> Status: ...
    def set_power(self, on: bool) -> None: ...
    def set_brightness(self, fraction: float) -> None: ...


class AudioOutput(Protocol):
    def status(self) -> Status: ...
    def play(self, data: bytes) -> None: ...
