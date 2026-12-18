"""ModeManager rules with a fake clock (US-005, US-006, ADR-006)."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from backend.app.clock import FakeClock
from backend.app.errors import DomainError
from backend.app.events import Envelope, EventBus
from backend.app.modes import MODES, ModeManager

pytestmark = [pytest.mark.unit, pytest.mark.offline]


class Rig:
    def __init__(self, timeout: int = 30, night: bool = False) -> None:
        self.clock = FakeClock()
        self.bus = EventBus(self.clock)
        self.events: list[Envelope] = []
        self.bus.subscribe(self.events.append)
        self.night = night
        self.modes = ModeManager(
            clock=self.clock,
            bus=self.bus,
            timeout_minutes=lambda: timeout,
            night_active=lambda: self.night,
        )

    def changes(self) -> list[dict[str, Any]]:
        return [e.payload for e in self.events if e.type == "mode.changed"]


def test_valid_modes_and_boot_mode() -> None:
    rig = Rig()
    assert set(MODES) == {
        "photo_frame",
        "night",
        "video",
        "music",
        "ask",
        "reminder_alert",
        "quiz",
        "admin",
    }
    assert rig.modes.mode == "photo_frame"
    assert Rig(night=True).modes.mode == "night"
    assert rig.events == []


def test_set_mode_publishes_mode_changed() -> None:
    rig = Rig()
    state = rig.modes.set_mode("music", "touch")
    assert state.mode == "music"
    assert rig.changes() == [
        {"mode": "music", "previous": "photo_frame", "reason": "touch", "stack": []}
    ]


def test_same_mode_is_a_noop() -> None:
    rig = Rig()
    rig.modes.set_mode("music")
    rig.events.clear()
    rig.modes.set_mode("music")
    assert rig.events == []


def test_every_mode_except_alert_is_reachable_in_turn() -> None:
    rig = Rig()
    for mode in MODES:
        if mode == "reminder_alert":
            continue
        assert rig.modes.set_mode(mode).mode == mode


def test_alert_cannot_be_requested() -> None:
    rig = Rig()
    with pytest.raises(DomainError) as err:
        rig.modes.set_mode("reminder_alert")
    assert err.value.status == 409
    assert rig.modes.mode == "photo_frame"


def test_alert_preempts_and_returns_to_remembered_mode() -> None:
    rig = Rig()
    rig.modes.set_mode("video")
    rig.modes.enter_alert()
    assert rig.modes.state().stack == ["video"]
    assert rig.modes.state().inactivity_deadline is None
    with pytest.raises(DomainError) as err:
        rig.modes.set_mode("music")
    assert err.value.code == "mode.transition_not_allowed"
    with pytest.raises(DomainError) as err2:
        rig.modes.cycle()
    assert err2.value.code == "mode.cycle_blocked"
    with pytest.raises(DomainError):
        rig.modes.go_home()
    rig.modes.resolve_alert()
    assert rig.modes.mode == "video"
    assert rig.changes()[-1]["previous"] == "reminder_alert"
    assert rig.changes()[-1]["reason"] == "resolved"


def test_alert_resolve_goes_to_base_when_remembered_mode_expired() -> None:
    rig = Rig(timeout=2)
    rig.modes.set_mode("music")
    rig.modes.enter_alert()
    rig.clock.advance(5 * 60)
    rig.modes.resolve_alert()
    assert rig.modes.mode == "photo_frame"


def test_alert_over_admin_ends_admin_session() -> None:
    rig = Rig()
    ended: list[int] = []
    rig.modes.add_admin_exit_listener(lambda: ended.append(1))
    rig.modes.set_mode("admin")
    rig.modes.enter_alert()
    rig.modes.resolve_alert()
    assert rig.modes.mode == "photo_frame"
    assert rig.changes()[-1]["reason"] == "admin_session_ended"
    assert ended  # the kiosk admin session was ended


def test_stack_depth_is_capped() -> None:
    rig = Rig()
    rig.modes.set_mode("music")
    rig.modes.set_mode("ask")
    rig.modes.enter_alert()
    assert rig.modes.state().stack == ["music", "ask"]


def test_go_home() -> None:
    rig = Rig()
    assert rig.modes.go_home().mode == "photo_frame"
    assert rig.events == []
    rig.modes.set_mode("quiz")
    assert rig.modes.go_home().mode == "photo_frame"
    rig.night = True
    rig.modes.set_mode("music")
    assert rig.modes.go_home().mode == "night"


def test_cycle_order_and_skips_absent() -> None:
    rig = Rig()
    seen = [rig.modes.cycle().mode for _ in range(5)]
    assert seen == ["music", "video", "ask", "photo_frame", "music"]
    assert "admin" not in seen
    rig.modes.mode_available = lambda m: m != "video"
    rig.modes.set_mode("music")
    assert rig.modes.cycle().mode == "ask"


def test_auto_return_after_timeout_and_activity_resets() -> None:
    rig = Rig(timeout=2)
    rig.modes.set_mode("video")
    rig.clock.advance(90)
    rig.modes.touch()
    rig.clock.advance(90)  # 3 minutes since the start, 90 s since the touch
    assert not rig.modes.check_inactivity()
    assert rig.modes.mode == "video"
    rig.clock.advance(31)
    assert rig.modes.check_inactivity()
    assert rig.modes.mode == "photo_frame"
    assert rig.changes()[-1]["reason"] == "inactivity"


def test_default_timeout_is_30_minutes() -> None:
    rig = Rig(timeout=30)
    rig.modes.set_mode("music")
    rig.clock.advance(29 * 60)
    assert not rig.modes.check_inactivity()
    rig.clock.advance(61)
    assert rig.modes.check_inactivity()


def test_alert_is_exempt_from_inactivity() -> None:
    rig = Rig(timeout=1)
    rig.modes.enter_alert()
    rig.clock.advance(300)
    assert not rig.modes.check_inactivity()
    assert rig.modes.mode == "reminder_alert"


def test_night_window_is_the_return_target() -> None:
    rig = Rig(timeout=1)
    rig.night = True
    rig.modes.set_mode("music")
    rig.clock.advance(61)
    rig.modes.check_inactivity()
    assert rig.modes.mode == "night"


def test_base_modes_do_not_return_to_themselves() -> None:
    rig = Rig(timeout=1)
    assert rig.modes.state().inactivity_deadline is None
    rig.clock.advance(600)
    assert not rig.modes.check_inactivity()
    assert rig.events == []


def test_playing_media_suspends_timer_and_pause_restarts_it() -> None:
    rig = Rig(timeout=2)
    rig.modes.set_mode("video")
    rig.modes.set_media_playing(True)
    assert rig.modes.state().inactivity_deadline is None
    rig.clock.advance(600)
    assert not rig.modes.check_inactivity()
    assert rig.modes.mode == "video"
    state = rig.modes.set_media_playing(False)
    assert state.inactivity_deadline == rig.clock.now() + timedelta(minutes=2)
    rig.clock.advance(121)
    assert rig.modes.check_inactivity()


def test_admin_times_out_and_notifies_listener() -> None:
    rig = Rig(timeout=2)
    ended: list[int] = []
    rig.modes.add_admin_exit_listener(lambda: ended.append(1))
    rig.modes.set_mode("admin")
    rig.clock.advance(121)
    rig.modes.check_inactivity()
    assert rig.modes.mode == "photo_frame"
    assert ended == [1]


def test_leaving_player_clears_media_flag() -> None:
    rig = Rig()
    rig.modes.set_mode("music")
    rig.modes.set_media_playing(True)
    rig.modes.set_mode("photo_frame")
    assert rig.modes.media_playing is False
