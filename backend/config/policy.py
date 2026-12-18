"""Startup refusal rules (US-001, US-011; SEC-04, SEC-21, SEC-22, SEC-23).

``enforce_startup_policy`` is called by the app factory. Every message names the variable and
never its value.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping

from cryptography.fernet import Fernet

from backend.config.errors import ConfigError
from backend.config.settings import Settings

LOOPBACK_BIND = "127.0.0.1"
MIN_TOKEN_CHARS = 43  # token_urlsafe(32) = 256 bits
_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]+$")
_PLACEHOLDER_PREFIXES = ("change_me", "changeme", "replace_me", "your_", "example", "<")


def _is_placeholder(value: str) -> bool:
    return value.strip().lower().startswith(_PLACEHOLDER_PREFIXES)


def validate_secret_key(value: str | None) -> str | None:
    """Return a problem description (no secret value) or None. FC_SECRET_KEY is a Fernet key."""
    if not value or not value.strip():
        return "is not set"
    if _is_placeholder(value):
        return "still holds the .env.example placeholder"
    try:
        Fernet(value.encode("ascii"))
    except (ValueError, TypeError, UnicodeEncodeError):
        return "must be a Fernet key (44 characters, urlsafe base64 of 32 bytes)"
    return None


def validate_internal_token(value: str | None) -> str | None:
    if not value or not value.strip():
        return "is not set"
    if _is_placeholder(value):
        return "still holds the .env.example placeholder"
    if len(value) < MIN_TOKEN_CHARS or not _TOKEN_RE.match(value):
        return f"is too short or malformed (need at least {MIN_TOKEN_CHARS} urlsafe characters)"
    return None


def enforce_startup_policy(settings: Settings, environ: Mapping[str, str] | None = None) -> None:
    """Raise ``ConfigError`` for any configuration the product refuses to run with."""
    env = os.environ if environ is None else environ
    problems: list[str] = []

    if settings.bind_host != LOOPBACK_BIND:
        problems.append(
            "FC_BIND_HOST must be the literal 127.0.0.1 (wildcard, public and private LAN "
            "addresses are refused until LAN binding ships in P11)"
        )

    if settings.allowed_hosts.strip() or settings.allowed_origins.strip():
        problems.append(
            "FC_ALLOWED_HOSTS and FC_ALLOWED_ORIGINS are not supported before LAN access ships in P11"  # noqa: E501
        )

    secret_problem = validate_secret_key(
        settings.secret_key.get_secret_value() if settings.secret_key else None
    )
    if secret_problem:
        problems.append(f"FC_SECRET_KEY {secret_problem}")
    token_problem = validate_internal_token(
        settings.internal_token.get_secret_value() if settings.internal_token else None
    )
    if token_problem:
        problems.append(f"FC_INTERNAL_TOKEN {token_problem}")
    if (
        settings.secret_key
        and settings.internal_token
        and settings.secret_key.get_secret_value() == settings.internal_token.get_secret_value()
    ):
        problems.append("FC_SECRET_KEY and FC_INTERNAL_TOKEN must differ")

    if settings.env == "dev":
        if settings.hardware.profile == "pi":
            problems.append("FC_ENV=dev is refused with hardware.profile=pi")
        if env.get("INVOCATION_ID"):
            problems.append("FC_ENV=dev is refused under systemd")
    if settings.env == "prod" and settings.log_content:
        problems.append("FC_LOG_CONTENT is refused when FC_ENV=prod")

    if problems:
        raise ConfigError("startup refused: " + "; ".join(problems))


def dev_surfaces_enabled(settings: Settings, environ: Mapping[str, str] | None = None) -> bool:
    """/dev/sim/* and the docs are mounted only in dev + mock + loopback + not under systemd."""
    env = os.environ if environ is None else environ
    return (
        settings.env == "dev"
        and settings.hardware.profile == "mock"
        and settings.bind_host == LOOPBACK_BIND
        and not env.get("INVOCATION_ID")
    )
