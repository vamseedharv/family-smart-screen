"""Mock adapters: in-memory, no GPIO, audio or sensor libraries (Windows dev, CI, E2E)."""

from __future__ import annotations

from typing import Literal

from backend.services.gpio.ports import ButtonId, PressCallback, PressType, Status


class MockButtons:
    """The fake GPIO driver: ``press`` follows the same path a real edge interrupt would."""

    source: Literal["gpio", "mock"] = "mock"

    def __init__(self) -> None:
        self._callback: PressCallback | None = None

    def start(self, on_press: PressCallback) -> Status:
        self._callback = on_press
        return "ok"

    def stop(self) -> None:
        self._callback = None

    def press(self, button: ButtonId, press: PressType = "short") -> None:
        if self._callback is not None:
            self._callback(button, press)


class MockPresence:
    def __init__(self) -> None:
        self._value: bool | None = None

    def status(self) -> Status:
        return "absent" if self._value is None else "ok"

    def read(self) -> bool | None:
        return self._value

    def inject(self, motion: bool) -> None:
        self._value = motion


class MockLight:
    def __init__(self) -> None:
        self._lux: float | None = None

    def status(self) -> Status:
        return "absent" if self._lux is None else "ok"

    def read(self) -> float | None:
        return self._lux

    def inject(self, lux: float) -> None:
        self._lux = lux


class MockDisplay:
    """Log-only display: remembers the last requested state."""

    def __init__(self) -> None:
        self.on = True
        self.brightness = 1.0

    def status(self) -> Status:
        return "ok"

    def set_power(self, on: bool) -> None:
        self.on = on

    def set_brightness(self, fraction: float) -> None:
        self.brightness = max(0.0, min(1.0, fraction))


class NullAudioOutput:
    """Null sink: collects what would have been played."""

    def __init__(self) -> None:
        self.played: list[bytes] = []

    def status(self) -> Status:
        return "ok"

    def play(self, data: bytes) -> None:
        self.played.append(data)
