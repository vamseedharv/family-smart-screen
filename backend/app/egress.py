"""The single outbound HTTP guard (ADR-011, SEC-25): loopback plus the egress hosts of enabled,
approved integrations. Every other host raises ``EgressDenied`` before a socket is opened.

All backend code must reach the network through ``OutboundHttp``; a repo lint test rejects any other
import of httpx, requests, urllib3 or aiohttp under ``backend/``.
"""

from __future__ import annotations

import ipaddress
from typing import Any
from urllib.parse import urlsplit

import httpx

from backend.app.integrations import IntegrationRegistry


class EgressDenied(RuntimeError):  # noqa: N818
    """Outbound request to a host that no enabled integration allows."""


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class OutboundHttp:
    def __init__(self, registry: IntegrationRegistry, timeout_seconds: float = 3.0) -> None:
        self._registry = registry
        self._timeout = httpx.Timeout(timeout_seconds, connect=1.0)

    def check(self, url: str) -> None:
        host = (urlsplit(url).hostname or "").lower()
        if _is_loopback(host) or host in self._registry.allowed_hosts():
            return
        raise EgressDenied(f"outbound host {host!r} is not allowed")

    async def get(self, url: str, **kwargs: Any) -> httpx.Response:
        self.check(url)
        async with httpx.AsyncClient(
            timeout=self._timeout, follow_redirects=False, trust_env=False
        ) as client:
            return await client.get(url, **kwargs)
