"""Cloud-integration registry: absent until approved (ADR-011, US-010, ARCHITECTURE 6.11).

The baseline holds the eight metadata entries C1..C8 with ``adapter_factory=None``. No adapter code
for any of them exists until the human approves it in docs/approvals.md. Setting an enable flag for
an integration without an approved adapter logs ``integration <name> not available`` at WARNING and
leaves it disabled; the backend keeps running.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from backend.config.settings import INTEGRATION_NAMES, Settings

logger = logging.getLogger("fc.integrations")


@dataclass(frozen=True)
class IntegrationSpec:
    name: str
    approval_id: str
    adapter_factory: Callable[[], Any] | None = None
    approved: bool = False
    egress_hosts: tuple[str, ...] = ()  # hosts allowed ONLY while enabled with an adapter


SPECS: tuple[IntegrationSpec, ...] = tuple(
    IntegrationSpec(name=name, approval_id=f"C{index}")
    for index, name in enumerate(INTEGRATION_NAMES, start=1)
)


class IntegrationRegistry:
    def __init__(self, settings: Settings, specs: tuple[IntegrationSpec, ...] = SPECS) -> None:
        self._specs = specs
        self._flags = settings.integrations.enabled_flags()
        for spec in specs:
            if self._flags.get(spec.name) and not self._usable(spec):
                logger.warning(f"integration {spec.name} not available")

    @staticmethod
    def _usable(spec: IntegrationSpec) -> bool:
        return spec.approved and spec.adapter_factory is not None

    def _enabled(self, spec: IntegrationSpec) -> bool:
        return bool(self._flags.get(spec.name)) and self._usable(spec)

    def statuses(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        for spec in self._specs:
            enabled = self._enabled(spec)
            entry: dict[str, Any] = {
                "name": spec.name,
                "approval_id": spec.approval_id,
                "status": "enabled" if enabled else "disabled",
                "available": self._usable(spec),
            }
            if not enabled:
                if not spec.approved:
                    entry["reason"] = "not_approved"
                elif spec.adapter_factory is None:
                    entry["reason"] = "not_installed"
                else:
                    entry["reason"] = "not_enabled"
            result.append(entry)
        return result

    def health_map(self) -> dict[str, str]:
        return {s.name: ("enabled" if self._enabled(s) else "disabled") for s in self._specs}

    def capability_map(self) -> dict[str, bool]:
        return {s.name: self._enabled(s) for s in self._specs}

    def egress_hosts(self, name: str) -> list[str]:
        """Empty while the integration is disabled (SEC-38)."""
        for spec in self._specs:
            if spec.name == name:
                return list(spec.egress_hosts) if self._enabled(spec) else []
        return []

    def allowed_hosts(self) -> set[str]:
        return {host for spec in self._specs if self._enabled(spec) for host in spec.egress_hosts}
