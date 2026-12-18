"""Hardware container: adapters selected by ``hardware.profile`` (ADR-012, US-009)."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from backend.app.clock import Clock
from backend.app.events import EventBus
from backend.app.modes import ModeManager
from backend.config.settings import Settings
from backend.services.gpio.buttons import ButtonService
from backend.services.gpio.mock import (
    MockButtons,
    MockDisplay,
    MockLight,
    MockPresence,
    NullAudioOutput,
)
from backend.services.gpio.pi import PiButtons, PiDisplay, PiLight, PiPresence
from backend.services.gpio.ports import (
    AudioOutput,
    ButtonId,
    ButtonInput,
    DisplayControl,
    LightSensor,
    PresenceSensor,
    PressType,
    Status,
)

logger = logging.getLogger("fc.hal")


@dataclass
class Hardware:
    profile: str
    button_input: ButtonInput
    presence: PresenceSensor
    light: LightSensor
    display: DisplayControl
    audio_out: AudioOutput
    buttons: ButtonService
    buttons_status: Status = "absent"
    mock_buttons: MockButtons | None = None
    mock_presence: MockPresence | None = None
    mock_light: MockLight | None = None
    notes: list[str] = field(default_factory=list)

    def start(self) -> None:
        self.buttons_status = self.buttons.start()
        for name, sensor in (("pir", self.presence), ("light sensor", self.light)):
            if sensor.status() == "absent":
                logger.info(f"optional device not fitted: {name}")

    def stop(self) -> None:
        self.buttons.stop()

    def sim_press(self, button: ButtonId, press: PressType) -> None:
        """Dev simulator: same path as a real press (driver callback, else the service)."""
        driver = getattr(self.button_input, "press", None)
        if callable(driver):
            driver(button, press)
        else:
            self.buttons.handle(button, press)

    def statuses(self) -> dict[str, Status]:
        return {
            "buttons": self.buttons_status,
            "audio_out": self.audio_out.status(),
            "mic": "absent",  # mic belongs to voice.service (P5)
            "pir": self.presence.status(),
            "light": self.light.status(),
            "display": self.display.status(),
        }


def build_hardware(
    settings: Settings,
    bus: EventBus,
    modes: ModeManager,
    clock: Clock,
    *,
    button_input: ButtonInput | None = None,
) -> Hardware:
    hw = settings.hardware
    if hw.profile == "pi":
        source: ButtonInput = button_input or PiButtons(hw.pins, hw.long_press_ms)
        service = ButtonService(
            source,
            bus,
            modes,
            clock,
            debounce_ms=hw.debounce_ms,
            max_per_second=hw.max_button_events_per_second,
        )
        return Hardware(
            profile="pi",
            button_input=source,
            presence=PiPresence(),
            light=PiLight(),
            display=PiDisplay(),
            audio_out=NullAudioOutput(),  # sounddevice sink arrives with US-025 (P3)
            buttons=service,
        )
    mock_buttons = MockButtons()
    presence, light = MockPresence(), MockLight()
    service = ButtonService(
        button_input or mock_buttons,
        bus,
        modes,
        clock,
        debounce_ms=hw.debounce_ms,
        max_per_second=hw.max_button_events_per_second,
    )
    return Hardware(
        profile="mock",
        button_input=button_input or mock_buttons,
        presence=presence,
        light=light,
        display=MockDisplay(),
        audio_out=NullAudioOutput(),
        buttons=service,
        mock_buttons=mock_buttons,
        mock_presence=presence,
        mock_light=light,
    )
