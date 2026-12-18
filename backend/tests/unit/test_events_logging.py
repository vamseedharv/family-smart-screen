"""Event bus, ULIDs, log redaction and JSON logs (US-004, US-001, SEC-22)."""

from __future__ import annotations

import json
import logging

import pytest

from backend.app.clock import FakeClock, to_rfc3339
from backend.app.events import Envelope, EventBus
from backend.app.ids import new_ulid
from backend.app.logging import JsonFormatter, configure_logging

pytestmark = [pytest.mark.unit, pytest.mark.offline]


def test_bus_sequence_and_envelope_shape() -> None:
    clock = FakeClock()
    bus = EventBus(clock, boot_id="boot-1")
    got: list[Envelope] = []
    bus.subscribe(got.append)
    first = bus.publish("mode.changed", {"mode": "music"}, correlation_id="req1")
    second = bus.publish("ping")
    assert (first.seq, second.seq, bus.seq) == (1, 2, 2)
    data = first.to_dict()
    assert data["v"] == 1
    assert data["boot_id"] == "boot-1"
    assert data["correlation_id"] == "req1"
    assert data["ts"] == to_rfc3339(clock.now())
    assert len(data["id"]) == 26
    assert got == [first, second]


def test_broken_subscriber_does_not_break_publisher() -> None:
    bus = EventBus(FakeClock())

    def boom(_: Envelope) -> None:
        raise RuntimeError("x")

    bus.subscribe(boom)
    assert bus.publish("ping").seq == 1


def test_unsubscribe() -> None:
    bus = EventBus(FakeClock())
    got: list[Envelope] = []
    off = bus.subscribe(got.append)
    off()
    bus.publish("ping")
    assert got == []


def test_button_events_are_kiosk_only() -> None:
    bus = EventBus(FakeClock())
    assert "admin" not in bus.publish("button.pressed", {}).audience
    assert "admin" in bus.publish("mode.changed", {}).audience


def test_ulid_is_sortable_and_unique() -> None:
    assert new_ulid(1000) < new_ulid(2000)
    assert len({new_ulid() for _ in range(100)}) == 100


def test_logs_are_json_and_secrets_are_redacted(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO", ["TEST_SECRET_123"])
    log = logging.getLogger("fc.test")
    log.info("value %s here", "TEST_SECRET_123", extra={"fields": {"k": "TEST_SECRET_123"}})
    try:
        raise ValueError("boom TEST_SECRET_123")
    except ValueError:
        log.exception("failed")
    out = capsys.readouterr().out
    assert "TEST_SECRET_123" not in out
    lines = [json.loads(line) for line in out.splitlines() if line.strip()]
    assert lines[0]["msg"] == "value *** here"
    assert lines[0]["k"] == "***"
    assert lines[0]["level"] == "INFO"
    assert "exc" in lines[1]


def test_json_formatter_escapes_newlines() -> None:
    record = logging.LogRecord("x", logging.INFO, "f", 1, "line1\nINJECTED", None, None)
    assert "\n" not in JsonFormatter().format(record)
