"""T-005-F02: mode.changed within 100 ms of the cause. Black-box bound includes HTTP: assert p95 <= 150 ms."""

from __future__ import annotations

import time

import pytest
from qa_support import recv_until, ws_connect

pytestmark = [pytest.mark.perf, pytest.mark.integration]


def test_mode_changed_latency(reset_dev) -> None:  # type: ignore[no-untyped-def]
    b = reset_dev
    lat = []
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        for i in range(40):
            t0 = time.perf_counter()
            b.kiosk(
                "PUT",
                "/api/v1/mode",
                json_payload={"mode": "video" if i % 2 == 0 else "photo_frame"},
            )
            recv_until(ws, "mode.changed", timeout=2)
            lat.append(time.perf_counter() - t0)
    lat.sort()
    assert lat[37] <= 0.15, f"p95 {lat[37] * 1000:.0f} ms"
