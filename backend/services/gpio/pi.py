"""Raspberry Pi adapters (gpiozero + lgpio). Imported lazily: absent libraries or a GPIO chip that
cannot be opened degrade the subsystem and never stop the backend (US-009)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any, Literal

from backend.config.settings import PinSettings
from backend.services.gpio.ports import ButtonId, PressCallback, Status

logger = logging.getLogger("fc.hal")

ButtonFactory = Callable[[int, float], Any]


def _default_factory(pin: int, hold_seconds: float) -> Any:  # pragma: no cover - needs a Pi
    from gpiozero import Button  # type: ignore[import-not-found,unused-ignore]  # noqa: PLC0415

    return Button(pin, pull_up=True, hold_time=hold_seconds, bounce_time=0.02)


class PiButtons:
    source: Literal["gpio", "mock"] = "gpio"

    def __init__(
        self,
        pins: PinSettings,
        long_press_ms: int,
        factory: ButtonFactory = _default_factory,
    ) -> None:
        self._pins = pins
        self._hold = long_press_ms / 1000
        self._factory = factory
        self._devices: list[Any] = []

    def start(self, on_press: PressCallback) -> Status:
        wiring: list[tuple[ButtonId, int | None]] = [
            ("snooze_done", self._pins.snooze_done),
            ("mode", self._pins.mode),
            ("mute", self._pins.mute),
            ("ask", self._pins.ask),
        ]
        try:
            for name, pin in wiring:
                if pin is None:
                    logger.info("optional button not fitted", extra={"fields": {"button": name}})
                    continue
                device = self._factory(pin, self._hold)
                held = {"flag": False}

                def pressed(btn: ButtonId = name, state: dict[str, bool] = held) -> None:
                    state["flag"] = False

                def released(btn: ButtonId = name, state: dict[str, bool] = held) -> None:
                    if not state["flag"]:
                        on_press(btn, "short")

                def long_held(btn: ButtonId = name, state: dict[str, bool] = held) -> None:
                    state["flag"] = True
                    on_press(btn, "long")

                device.when_pressed = pressed
                device.when_released = released
                device.when_held = long_held
                self._devices.append(device)
        except Exception as exc:
            logger.warning(
                "GPIO chip cannot be opened; touch UI keeps working",
                extra={"fields": {"error_type": type(exc).__name__}},
            )
            self.stop()
            return "degraded"
        return "ok"

    def stop(self) -> None:
        for device in self._devices:
            try:  # noqa: SIM105
                device.close()
            except Exception:  # noqa: S110 - best effort on shutdown
                pass
        self._devices.clear()


class _AbsentSensor:
    """Optional sensor not fitted: logged once at INFO by the HAL builder, reads nothing."""

    def status(self) -> Status:
        return "absent"

    def read(self) -> None:
        return None


class PiPresence(_AbsentSensor):
    """PIR on a GPIO pin (full wiring lands with US-037, P4); absent until then."""


class PiLight(_AbsentSensor):
    """I2C light sensor (P4); absent until then."""


class PiDisplay:
    """wlopm/wlr-randr control arrives with US-037; until then power calls are logged only."""

    def status(self) -> Status:
        return "ok"

    def set_power(self, on: bool) -> None:
        logger.info("display power requested", extra={"fields": {"on": on}})

    def set_brightness(self, fraction: float) -> None:
        logger.info("display brightness requested", extra={"fields": {"fraction": fraction}})
