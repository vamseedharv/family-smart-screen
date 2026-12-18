"""Startup refusal rules: bind address, secrets, dev guards (US-011, SEC-04, SEC-21, SEC-23)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from cryptography.fernet import Fernet

from backend.config import ConfigError, Settings
from backend.config.policy import dev_surfaces_enabled, enforce_startup_policy
from backend.tests.conftest import INTERNAL_TOKEN, SECRET_KEY

pytestmark = [pytest.mark.unit, pytest.mark.offline, pytest.mark.security]

MakeSettings = Callable[..., Settings]


def test_valid_configuration_is_accepted(make_settings: MakeSettings) -> None:
    enforce_startup_policy(make_settings(), {})


@pytest.mark.parametrize("host", ["0.0.0.0", "::", "192.168.1.20", "8.8.8.8", "localhost", "::1"])  # noqa: S104
def test_bind_refusal(make_settings: MakeSettings, host: str) -> None:
    with pytest.raises(ConfigError, match="FC_BIND_HOST"):
        enforce_startup_policy(make_settings(bind_host=host), {})


@pytest.mark.parametrize("bad", [None, "", "short", "CHANGE_ME_generate_a_fernet_key"])
def test_secret_key_refused(make_settings: MakeSettings, bad: str | None) -> None:
    with pytest.raises(ConfigError, match="FC_SECRET_KEY") as err:
        enforce_startup_policy(make_settings(secret_key=bad), {})
    if bad:
        assert bad not in str(err.value)


def test_secret_key_must_be_fernet_not_token_urlsafe(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="Fernet"):
        enforce_startup_policy(make_settings(secret_key="a" * 64), {})
    assert len(SECRET_KEY) == 44
    Fernet(SECRET_KEY.encode())


@pytest.mark.parametrize("bad", [None, "", "x" * 20, "CHANGE_ME_generate_a_random_token"])
def test_internal_token_refused(make_settings: MakeSettings, bad: str | None) -> None:
    with pytest.raises(ConfigError, match="FC_INTERNAL_TOKEN") as err:
        enforce_startup_policy(make_settings(internal_token=bad), {})
    if bad:
        assert bad not in str(err.value)


def test_secrets_must_differ(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="must differ"):
        enforce_startup_policy(make_settings(internal_token=SECRET_KEY), {})


def test_dev_refused_with_pi_profile_or_systemd(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="hardware.profile=pi"):  # noqa: RUF043
        enforce_startup_policy(make_settings(hardware={"profile": "pi"}), {})
    with pytest.raises(ConfigError, match="systemd"):
        enforce_startup_policy(make_settings(), {"INVOCATION_ID": "abc"})
    enforce_startup_policy(
        make_settings(env="prod", hardware={"profile": "pi"}), {"INVOCATION_ID": "abc"}
    )


def test_log_content_refused_in_prod(make_settings: MakeSettings) -> None:
    with pytest.raises(ConfigError, match="FC_LOG_CONTENT"):
        enforce_startup_policy(make_settings(env="prod", log_content=True), {})
    enforce_startup_policy(make_settings(env="dev", log_content=True), {})


def test_dev_surfaces_gate(make_settings: MakeSettings) -> None:
    assert dev_surfaces_enabled(make_settings(), {})
    assert not dev_surfaces_enabled(make_settings(env="prod"), {})
    assert not dev_surfaces_enabled(make_settings(), {"INVOCATION_ID": "1"})
    assert not dev_surfaces_enabled(make_settings(bind_host="0.0.0.0"), {})  # noqa: S104


def test_fixture_values_are_valid() -> None:
    assert len(INTERNAL_TOKEN) >= 43


@pytest.mark.parametrize("name", ["allowed_hosts", "allowed_origins"])
def test_lan_allow_lists_are_refused_before_p11(make_settings: MakeSettings, name: str) -> None:
    with pytest.raises(ConfigError, match="P11"):
        enforce_startup_policy(make_settings(**{name: "evil.example"}), {})
