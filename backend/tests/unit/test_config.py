"""Configuration layering and fail-fast validation (US-001, ADR-009)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.config import ConfigError, load_settings
from backend.config.settings import is_admin_editable

pytestmark = [pytest.mark.unit, pytest.mark.offline]


def write_yaml(config_dir: Path, text: str) -> None:
    (config_dir / "settings.yaml").write_text(text, encoding="utf-8")


def test_defaults_without_any_file(isolated_env: Path) -> None:
    settings = load_settings()
    assert settings.env == "prod"
    assert settings.bind_host == "127.0.0.1"
    assert settings.hardware.profile == "mock"
    assert settings.llm.ollama_model == "gemma3:1b"
    assert not any(settings.integrations.enabled_flags().values())


def test_yaml_layer_then_env_override(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write_yaml(isolated_env, "modes:\n  inactivity_timeout_minutes: 30\n")
    assert load_settings().modes.inactivity_timeout_minutes == 30
    monkeypatch.setenv("FC_MODES__INACTIVITY_TIMEOUT_MINUTES", "1")
    assert load_settings().modes.inactivity_timeout_minutes == 1


def test_db_layer_sits_between_yaml_and_env(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    write_yaml(isolated_env, "modes:\n  inactivity_timeout_minutes: 30\nui_language: en\n")
    data = tmp_path / "data"
    data.mkdir()
    with sqlite3.connect(data / "family_companion.db") as conn:
        conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        conn.executemany(
            "INSERT INTO settings VALUES (?, ?)",
            [
                ("modes.inactivity_timeout_minutes", "12"),
                ("ui_language", '"ta"'),
                ("admin.pin_hash", '"x"'),
                ("bind_host", '"0.0.0.0"'),  # deployment key: never read from the DB
            ],
        )
    settings = load_settings()
    assert settings.modes.inactivity_timeout_minutes == 12
    assert settings.ui_language == "ta"
    assert settings.bind_host == "127.0.0.1"
    monkeypatch.setenv("FC_MODES__INACTIVITY_TIMEOUT_MINUTES", "3")
    assert load_settings().modes.inactivity_timeout_minutes == 3


def test_reserved_and_deployment_keys_are_not_admin_editable() -> None:
    assert is_admin_editable("modes.inactivity_timeout_minutes")
    assert is_admin_editable("integrations.claude.enabled")
    assert not is_admin_editable("admin.pin_hash")
    assert not is_admin_editable("secret_key")
    assert not is_admin_editable("bind_host")


def test_unknown_profile_names_file_and_key(isolated_env: Path) -> None:
    write_yaml(isolated_env, "hardware:\n  profile: toaster\n")
    with pytest.raises(ConfigError) as err:
        load_settings()
    assert "hardware.profile" in str(err.value)
    assert "settings.yaml" in str(err.value)
    assert "toaster" not in str(err.value)


def test_unknown_key_is_an_error(isolated_env: Path) -> None:
    write_yaml(isolated_env, "modes:\n  nonsense: 1\n")
    with pytest.raises(ConfigError, match="modes.nonsense"):  # noqa: RUF043
        load_settings()


def test_invalid_yaml_names_the_file(isolated_env: Path) -> None:
    write_yaml(isolated_env, "modes: [unclosed\n")
    with pytest.raises(ConfigError, match=r"settings\.yaml"):
        load_settings()


def test_env_error_names_variable_key_not_value(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FC_HARDWARE__PROFILE", "supersecretvalue")
    with pytest.raises(ConfigError) as err:
        load_settings()
    assert "hardware.profile" in str(err.value)
    assert "supersecretvalue" not in str(err.value)


@pytest.mark.parametrize(
    "url", ["http://192.168.1.5:11434", "https://127.0.0.1:11434", "http://example.com"]
)
def test_ollama_must_be_loopback(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    monkeypatch.setenv("FC_OLLAMA_URL", url)
    with pytest.raises(ConfigError, match="ollama_url"):
        load_settings()


def test_integration_flag_via_environment(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FC_INTEGRATIONS__GOOGLE_PHOTOS__ENABLED", "true")
    assert load_settings().integrations.google_photos.enabled is True


def test_secrets_are_not_in_views(isolated_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FC_INTERNAL_TOKEN", "TEST_SECRET_123456")
    settings = load_settings()
    assert "TEST_SECRET_123456" not in repr(settings)
    assert "TEST_SECRET_123456" not in str(settings.log_view())
    assert settings.log_view()["internal_token"] == "set"
    assert "data_dir" not in settings.ui_view()


def test_repo_settings_yaml_is_valid(monkeypatch: pytest.MonkeyPatch) -> None:
    repo_config = Path(__file__).resolve().parents[3] / "config"
    monkeypatch.setenv("FC_CONFIG_DIR", str(repo_config))
    monkeypatch.delenv("FC_HARDWARE__PROFILE", raising=False)
    assert load_settings().hardware.profile in {"mock", "pi"}


@pytest.mark.security
@pytest.mark.parametrize(
    "line",
    [
        "secret_key: abc",
        "internal_token: abc",
        "env: dev",
        "bind_host: 0.0.0.0",
        "allowed_hosts: x",
        "log_content: true",
    ],  # noqa: RUF100, S104
)
def test_yaml_cannot_set_secrets_or_deployment_keys(isolated_env: Path, line: str) -> None:
    write_yaml(isolated_env, line + "\n")
    with pytest.raises(ConfigError, match="environment-only") as err:
        load_settings()
    assert line.split(": ")[1] not in str(err.value)
