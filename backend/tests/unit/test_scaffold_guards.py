"""Guards that must hold from day one (ADR-011, ADR-015, SEC-25, SEC-32)."""

from __future__ import annotations

import socket
import tomllib
from pathlib import Path

import pytest
from pytest_socket import SocketConnectBlockedError

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.security]

REPO_ROOT = Path(__file__).resolve().parents[3]

# Cloud SDKs and downloaders stay out of the lockfile until approved in docs/approvals.md (ADR-011).
FORBIDDEN_PACKAGES = {
    "yt-dlp",
    "youtube-dl",
    "anthropic",
    "openai",
    "spotipy",
    "google-api-python-client",
    "google-auth",
    "google-auth-oauthlib",
    "google-cloud-texttospeech",
    "boto3",
    "azure-cognitiveservices-speech",
}


def test_non_loopback_connections_are_blocked() -> None:
    """The session-wide outbound spy is active: a TEST-NET-3 address cannot be reached."""
    with (
        socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock,
        pytest.raises(SocketConnectBlockedError),
    ):
        sock.connect(("203.0.113.10", 80))


def test_no_forbidden_dependencies_in_lockfile() -> None:
    lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    names = {pkg["name"] for pkg in lock.get("package", [])}
    assert names.isdisjoint(FORBIDDEN_PACKAGES), sorted(names & FORBIDDEN_PACKAGES)
