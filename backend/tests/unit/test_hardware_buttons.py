"""HAL, button debounce and rate limit, integrations registry, egress guard (US-009, US-010)."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

import pytest

from backend.app.clock import FakeClock
from backend.app.egress import EgressDenied, OutboundHttp
from backend.app.events import Envelope, EventBus
from backend.app.hardware import build_hardware
from backend.app.integrations import SPECS, IntegrationRegistry, IntegrationSpec
from backend.app.modes import ModeManager
from backend.config import Settings
from backend.services.gpio.mock import MockButtons
from backend.services.gpio.pi import PiButtons

pytestmark = [pytest.mark.unit, pytest.mark.offline]
MakeSettings = Callable[..., Settings]


def rig(
    make_settings: MakeSettings, **overrides: Any
) -> tuple[Any, FakeClock, list[Envelope], ModeManager]:
    clock = FakeClock()
    bus = EventBus(clock)
    events: list[Envelope] = []
    bus.subscribe(events.append)
    modes = ModeManager(clock=clock, bus=bus, timeout_minutes=lambda: 30)
    hw = build_hardware(make_settings(**overrides), bus, modes, clock)
    hw.start()
    return hw, clock, events, modes


def pressed(events: list[Envelope]) -> list[dict[str, Any]]:
    return [e.payload for e in events if e.type == "button.pressed"]


def test_mock_profile_has_every_device(make_settings: MakeSettings) -> None:
    hw, *_ = rig(make_settings)
    assert hw.profile == "mock"
    assert hw.statuses() == {
        "buttons": "ok",
        "audio_out": "ok",
        "mic": "absent",
        "pir": "absent",
        "light": "absent",
        "display": "ok",
    }
    hw.mock_presence.inject(True)
    hw.mock_light.inject(120.0)
    assert hw.statuses()["pir"] == "ok"
    assert hw.statuses()["light"] == "ok"


def test_sim_press_and_fake_driver_produce_identical_events(make_settings: MakeSettings) -> None:
    hw, clock, events, modes = rig(make_settings)
    modes.set_mode("music")
    before = modes.state().inactivity_deadline
    clock.advance(60)
    hw.sim_press("mode", "short")
    clock.advance(1)
    hw.mock_buttons.press("mode", "short")  # the fake GPIO driver
    first, second = pressed(events)
    assert {k: first[k] for k in ("button", "press")} == {k: second[k] for k in ("button", "press")}
    assert first["source"] == "mock"
    assert modes.state().inactivity_deadline > before  # type: ignore[operator]
    assert modes.mode == "music"  # MODE does not cycle until US-029


def test_debounce_drops_bounces(make_settings: MakeSettings) -> None:
    hw, clock, events, _ = rig(make_settings)
    hw.sim_press("snooze_done", "short")
    clock.advance(0.01)
    hw.sim_press("snooze_done", "short")
    clock.advance(0.1)
    hw.sim_press("snooze_done", "short")
    assert len(pressed(events)) == 2


def test_at_most_five_events_per_second(make_settings: MakeSettings) -> None:
    hw, clock, events, _ = rig(make_settings)
    for _ in range(12):
        hw.sim_press("mode", "short")
        clock.advance(0.06)
    assert len(pressed(events)) == 5
    clock.advance(1)
    hw.sim_press("mode", "short")
    assert len(pressed(events)) == 6
    assert hw.buttons.dropped > 0


def test_pi_profile_degrades_when_gpio_chip_cannot_open(make_settings: MakeSettings) -> None:
    def broken(pin: int, hold: float) -> Any:
        raise OSError("no gpiochip")

    clock = FakeClock()
    bus = EventBus(clock)
    modes = ModeManager(clock=clock, bus=bus, timeout_minutes=lambda: 30)
    settings = make_settings(env="prod", hardware={"profile": "pi"})
    source = PiButtons(settings.hardware.pins, settings.hardware.long_press_ms, factory=broken)
    hw = build_hardware(settings, bus, modes, clock, button_input=source)
    hw.start()
    assert hw.statuses()["buttons"] == "degraded"
    assert hw.statuses()["pir"] == "absent"


def test_pi_buttons_map_short_and_long(make_settings: MakeSettings) -> None:
    created: dict[int, Any] = {}

    class FakeButton:
        when_pressed = when_released = when_held = None

        def close(self) -> None:
            pass

    def factory(pin: int, hold: float) -> Any:
        created[pin] = FakeButton()
        return created[pin]

    settings = make_settings(env="prod", hardware={"profile": "pi"})
    got: list[tuple[str, str]] = []
    source = PiButtons(settings.hardware.pins, 2000, factory=factory)
    assert source.start(lambda b, p: got.append((b, p))) == "ok"
    snooze = created[17]
    snooze.when_pressed()
    snooze.when_released()
    snooze.when_pressed()
    snooze.when_held()
    snooze.when_released()  # release after a long press adds nothing
    assert got == [("snooze_done", "short"), ("snooze_done", "long")]
    assert 27 in created
    assert len(created) == 2  # mute, ask and pir are not fitted


def test_registry_lists_c1_to_c8_disabled(make_settings: MakeSettings) -> None:
    reg = IntegrationRegistry(make_settings())
    statuses = reg.statuses()
    assert [s["approval_id"] for s in statuses] == [f"C{i}" for i in range(1, 9)]
    assert {s["name"] for s in statuses} == {
        "google_photos",
        "google_drive",
        "youtube",
        "spotify",
        "youtube_music",
        "weather",
        "cloud_tts",
        "claude",
    }
    assert all(s["status"] == "disabled" and s["available"] is False for s in statuses)
    assert all(s["reason"] == "not_approved" for s in statuses)
    assert set(reg.health_map().values()) == {"disabled"}
    assert all(reg.egress_hosts(s.name) == [] for s in SPECS)


def test_enabling_unavailable_integration_warns_and_stays_disabled(
    make_settings: MakeSettings, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    reg = IntegrationRegistry(make_settings(integrations={"claude": {"enabled": True}}))
    assert "integration claude not available" in caplog.text
    claude = next(s for s in reg.statuses() if s["name"] == "claude")
    assert claude["status"] == "disabled"
    assert claude["available"] is False


def test_no_adapter_exists_for_any_gated_integration() -> None:
    assert all(spec.adapter_factory is None and not spec.approved for spec in SPECS)


async def test_egress_guard_allows_loopback_only(make_settings: MakeSettings) -> None:
    guard = OutboundHttp(IntegrationRegistry(make_settings()))
    guard.check("http://127.0.0.1:11434/api/tags")
    guard.check("http://localhost:11434")
    for url in (
        "https://api.anthropic.com/v1",
        "https://photospicker.googleapis.com",
        "http://10.0.0.5",
    ):
        with pytest.raises(EgressDenied):
            guard.check(url)
    with pytest.raises(EgressDenied):
        await guard.get("https://example.com")


def test_egress_allows_hosts_of_enabled_approved_integration(make_settings: MakeSettings) -> None:
    spec = IntegrationSpec(
        "weather",
        "C6",
        adapter_factory=object,
        approved=True,
        egress_hosts=("api.open-meteo.com",),
    )
    registry = IntegrationRegistry(
        make_settings(integrations={"weather": {"enabled": True}}), (spec,)
    )
    OutboundHttp(registry).check("https://api.open-meteo.com/v1/forecast")
    assert registry.egress_hosts("weather") == ["api.open-meteo.com"]
    disabled = IntegrationRegistry(make_settings(), (spec,))
    with pytest.raises(EgressDenied):
        OutboundHttp(disabled).check("https://api.open-meteo.com/v1/forecast")


def test_mock_buttons_ignore_presses_before_start() -> None:
    MockButtons().press("mode", "short")


async def test_outbound_client_ignores_proxy_environment(
    make_settings: MakeSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    import httpx  # noqa: PLC0415

    seen: dict[str, Any] = {}
    real = httpx.AsyncClient

    def spy(*args: Any, **kwargs: Any) -> httpx.AsyncClient:
        seen.update(kwargs)
        return real(*args, **kwargs, transport=httpx.MockTransport(lambda r: httpx.Response(200)))

    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:3128")
    monkeypatch.setattr(httpx, "AsyncClient", spy)
    guard = OutboundHttp(IntegrationRegistry(make_settings()))
    assert (await guard.get("http://127.0.0.1:11434/api/tags")).status_code == 200
    assert seen["trust_env"] is False
