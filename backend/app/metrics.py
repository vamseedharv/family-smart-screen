"""In-process counters and latency summaries for ``GET /api/v1/admin/diagnostics`` (no content, SEC-37)."""  # noqa: E501

from __future__ import annotations

import time
from collections import Counter, deque
from typing import Any

try:  # POSIX only; Windows dev PC simply omits memory
    import resource
except ImportError:  # pragma: no cover
    resource = None  # type: ignore[assignment]

_WINDOW = 1000


class Metrics:
    def __init__(self) -> None:
        self._started = time.monotonic()
        self._latency: dict[str, deque[float]] = {}
        self.counters: Counter[str] = Counter()

    def observe(self, name: str, millis: float) -> None:
        self._latency.setdefault(name, deque(maxlen=_WINDOW)).append(millis)

    def count(self, name: str) -> None:
        self.counters[name] += 1

    def report(self) -> dict[str, Any]:
        latency: dict[str, Any] = {}
        for name, values in self._latency.items():
            ordered = sorted(values)
            if ordered:
                latency[name] = {
                    "p50": ordered[len(ordered) // 2],
                    "p95": ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))],
                    "max": ordered[-1],
                    "count": len(ordered),
                }
        body: dict[str, Any] = {
            "uptime_seconds": int(time.monotonic() - self._started),
            "latency_ms": latency,
            "counters": dict(self.counters),
        }
        getrusage = getattr(resource, "getrusage", None)
        if getrusage is not None:
            rss = getrusage(getattr(resource, "RUSAGE_SELF", 0)).ru_maxrss
            body["memory_rss_mb"] = round(rss / 1024, 1)  # KiB on Linux
        return body
