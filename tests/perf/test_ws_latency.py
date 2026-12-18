"""T-004-F01 / A-1: 100 events, publish (REST cause) to client receipt, p95 <= 200 ms, none > 1 s.

Black-box upper bound: the clock starts when the REST request is sent, so it includes HTTP handling.
"""

from __future__ import annotations

import sys
import time

import pytest
from qa_support import recv_until, ws_connect

pytestmark = [pytest.mark.perf, pytest.mark.integration]


def test_ws_delivery_latency_p95(reset_dev) -> None:  # type: ignore[no-untyped-def]
    b = reset_dev
    lat: list[float] = []
    with ws_connect(b) as ws:
        recv_until(ws, "state.snapshot")
        for i in range(100):
            mode = "music" if i % 2 == 0 else "photo_frame"
            t0 = time.perf_counter()
            assert b.kiosk("PUT", "/api/v1/mode", json_payload={"mode": mode}).status_code == 200
            recv_until(ws, "mode.changed", timeout=2)
            lat.append(time.perf_counter() - t0)
    lat.sort()
    p95 = lat[94]
    sys.stderr.write(
        f"ws latency p50={lat[50] * 1000:.1f}ms p95={p95 * 1000:.1f}ms max={lat[-1] * 1000:.1f}ms"
        + "\n"
    )
    assert p95 <= 0.2, f"p95 {p95 * 1000:.0f} ms > 200 ms"
    assert lat[-1] <= 1.0, f"max {lat[-1] * 1000:.0f} ms > 1 s"
