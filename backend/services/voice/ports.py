"""Microphone port (ADR-012). Used by voice.service only; audio never touches disk (NFR-09)."""

from __future__ import annotations

from typing import Protocol

from backend.services.gpio.ports import Status


class AudioInput(Protocol):
    def status(self) -> Status: ...
    def open(self) -> None: ...
    def close(self) -> None: ...
