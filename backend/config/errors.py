"""Configuration errors (ADR-009: fail fast, name the file and the key, never the secret value)."""

from __future__ import annotations


class ConfigError(ValueError):
    """Invalid or refused configuration. The message never contains a secret value."""
