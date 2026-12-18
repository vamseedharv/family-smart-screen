"""T-006-F02 real-time smoke (A-16): 1-minute timeout, return to photo_frame within +/- 5 s (no simClock)."""

from __future__ import annotations

import time
from datetime import datetime

import pytest
from qa_support import recv_until, ws_connect

pytestmark = [pytest.mark.perf, pytest.mark.integration]


def test_one_minute_timeout_real_time(fresh_backend) -> None:  # type: ignore[no-untyped-def]
    b = fresh_backend(env={"FC_MODES__INACTIVITY_TIMEOUT_MINUTES": "1"})
    b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": "video"})
    t0 = time.monotonic()
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        ev = recv_until(ws, "mode.changed", timeout=75)
    elapsed = time.monotonic() - t0
    assert ev["payload"]["mode"] == "photo_frame" and ev["payload"]["reason"] == "inactivity"
    assert 55 <= elapsed <= 65, f"returned after {elapsed:.1f}s (AC 60 s +/- 5 s)"
    assert datetime.fromisoformat(ev["ts"].replace("Z", "+00:00"))
