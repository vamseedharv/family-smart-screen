"""Settings schema and loader: the code side of ADR-009 (configuration layering).

Precedence, low to high:
    1. code defaults (the Pydantic models below)
    2. ``config/settings.yaml`` (directory from ``FC_CONFIG_DIR``, default ``./config``)
    3. DB ``settings`` rows for admin-editable keys (``DbSettingsSource``)
    4. environment and ``.env``: prefix ``FC_``, nesting with ``__``
       (e.g. ``FC_MODES__INACTIVITY_TIMEOUT_MINUTES``)

Secrets (``SecretStr``) exist only in the environment layer and are never logged or returned by
the API. Refusal rules (bind address, dev guards, weak secrets) live in ``backend.config.policy``.
"""

from __future__ import annotations

import ipaddress
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from backend.config.errors import ConfigError

DEFAULT_CONFIG_DIR = Path("config")
DB_FILENAME = "family_companion.db"

INTEGRATION_NAMES = (
    "google_photos",
    "google_drive",
    "youtube",
    "spotify",
    "youtube_music",
    "weather",
    "cloud_tts",
    "claude",
)

# Layer 3 (DB) may only set these keys (ADR-009). Never a secret, a deployment key or a binding.
ADMIN_EDITABLE_KEYS = frozenset(
    {
        "modes.inactivity_timeout_minutes",
        "ui_language",
        "elder_mode",
        "slideshow.interval_seconds",
        "slideshow.shuffle",
        "slideshow.show_quote",
        *(f"integrations.{name}.enabled" for name in INTEGRATION_NAMES),
    }
)
# DB keys that must never be editable, returned or logged (SEC-09).
RESERVED_KEY_PREFIXES = ("admin.pin_",)


def is_admin_editable(key: str) -> bool:
    """True if ``key`` may be changed through the DB settings layer."""
    return key in ADMIN_EDITABLE_KEYS and not key.startswith(RESERVED_KEY_PREFIXES)


class _Section(BaseModel):
    """Base for YAML sections: unknown keys are a startup error (ADR-009)."""

    model_config = ConfigDict(extra="forbid")


class PinSettings(_Section):
    """BCM pin numbers of the Pi profile (REQ section 2). ``None`` = not fitted."""

    snooze_done: int | None = Field(default=17, ge=0, le=40)
    mode: int | None = Field(default=27, ge=0, le=40)
    mute: int | None = Field(default=None, ge=0, le=40)
    ask: int | None = Field(default=None, ge=0, le=40)
    pir: int | None = Field(default=None, ge=0, le=40)


class HardwareSettings(_Section):
    profile: Literal["mock", "pi"] = "mock"
    debounce_ms: int = Field(default=50, ge=0, le=1000)
    long_press_ms: int = Field(default=2000, ge=500, le=10000)
    max_button_events_per_second: int = Field(default=5, ge=1, le=50)
    pins: PinSettings = PinSettings()


class ModesSettings(_Section):
    inactivity_timeout_minutes: int = Field(default=30, ge=1, le=1440)


class SlideshowSettings(_Section):
    interval_seconds: int = Field(default=10, ge=3, le=3600)
    shuffle: bool = True
    show_quote: bool = False


class LlmSettings(_Section):
    """Local LLM (Ollama, loopback only). Cloud fallback does not exist until C8 is approved."""

    ollama_model: str = Field(default="gemma3:1b", pattern=r"^[A-Za-z0-9._:/-]{1,64}$")
    probe_interval_seconds: int = Field(default=15, ge=1, le=3600)


class IntegrationFlag(_Section):
    """``integrations.<name>.enabled`` (ADR-028 D7). Default false; no adapter exists yet."""

    enabled: bool = False


class IntegrationsSettings(_Section):
    google_photos: IntegrationFlag = IntegrationFlag()
    google_drive: IntegrationFlag = IntegrationFlag()
    youtube: IntegrationFlag = IntegrationFlag()
    spotify: IntegrationFlag = IntegrationFlag()
    youtube_music: IntegrationFlag = IntegrationFlag()
    weather: IntegrationFlag = IntegrationFlag()
    cloud_tts: IntegrationFlag = IntegrationFlag()
    claude: IntegrationFlag = IntegrationFlag()

    def enabled_flags(self) -> dict[str, bool]:
        return {name: getattr(self, name).enabled for name in INTEGRATION_NAMES}


# Deployment keys and secrets are environment-only: settings.yaml is world-readable on the device
# (SEC-23, SEC-102), so the YAML layer must never carry them.
ENV_ONLY_KEYS = frozenset(
    {
        "env",
        "bind_host",
        "port",
        "data_dir",
        "config_dir",
        "frontend_dist",
        "log_level",
        "log_content",
        "ollama_url",
        "allowed_hosts",
        "allowed_origins",
        "secret_key",
        "internal_token",
    }
)


class GuardedYamlSource(YamlConfigSettingsSource):
    """settings.yaml source that refuses environment-only keys (names the key, never a value)."""

    def __call__(self) -> dict[str, Any]:
        data = super().__call__()
        offending = sorted(ENV_ONLY_KEYS & set(data))
        if offending:
            raise ConfigError(
                f"{offending[0]} is environment-only and must not be set in settings.yaml"
            )
        return data


def config_dir() -> Path:
    """Directory holding settings.yaml, intents.yaml and personalities.yaml."""
    return Path(os.environ.get("FC_CONFIG_DIR", str(DEFAULT_CONFIG_DIR)))


def database_path(data_dir: Path) -> Path:
    return Path(data_dir) / DB_FILENAME


def _nested_set(target: dict[str, Any], dotted: str, value: Any) -> None:
    parts = dotted.split(".")
    node = target
    for part in parts[:-1]:
        node = node.setdefault(part, {})
    node[parts[-1]] = value


class DbSettingsSource(PydanticBaseSettingsSource):
    """Layer 3: admin-editable keys stored in the ``settings`` table (read-only, best effort)."""

    def get_field_value(
        self, field: Any, field_name: str
    ) -> tuple[Any, str, bool]:  # pragma: no cover
        return None, field_name, False

    def __call__(self) -> dict[str, Any]:
        data_dir = self.current_state.get("data_dir") or os.environ.get("FC_DATA_DIR") or "data"
        db_file = database_path(Path(str(data_dir)))
        if not db_file.is_file():
            return {}
        result: dict[str, Any] = {}
        try:
            uri = f"file:{db_file.as_posix()}?mode=ro"
            with sqlite3.connect(uri, uri=True, timeout=1.0) as conn:
                rows = conn.execute("SELECT key, value FROM settings").fetchall()
        except sqlite3.Error:
            return {}  # not migrated yet: DB layer simply contributes nothing
        for key, raw in rows:
            if not isinstance(key, str) or not is_admin_editable(key):
                continue
            try:
                _nested_set(result, key, json.loads(raw))
            except (TypeError, ValueError):
                continue  # a corrupt row must not stop the device from booting
        return result


class Settings(BaseSettings):
    """Effective configuration (layers 1 to 4)."""

    model_config = SettingsConfigDict(
        env_prefix="FC_",
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="forbid",
    )

    # Deployment keys (environment only, never admin-editable; ADR-009, ADR-017).
    env: Literal["dev", "prod"] = "prod"
    bind_host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    data_dir: Path = Path("data")
    config_dir: Path = DEFAULT_CONFIG_DIR
    frontend_dist: Path = Path("frontend/dist")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_content: bool = False
    ollama_url: str = "http://127.0.0.1:11434"
    allowed_hosts: str = ""
    allowed_origins: str = ""
    # Secrets live only in the environment (ADR-009); never logged.
    secret_key: SecretStr | None = None
    internal_token: SecretStr | None = None

    # Behaviour keys (YAML, partly DB-editable).
    timezone: str = "Asia/Kolkata"
    ui_language: Literal["en", "ta", "te"] = "en"
    elder_mode: bool = False
    hardware: HardwareSettings = HardwareSettings()
    modes: ModesSettings = ModesSettings()
    slideshow: SlideshowSettings = SlideshowSettings()
    llm: LlmSettings = LlmSettings()
    integrations: IntegrationsSettings = IntegrationsSettings()

    @field_validator("timezone")
    @classmethod
    def _timezone_known(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
            raise ValueError("unknown IANA time zone") from exc
        return value

    @field_validator("ollama_url")
    @classmethod
    def _ollama_loopback_only(cls, value: str) -> str:
        """Ollama is bound to 127.0.0.1 and nothing else is ever contacted (REQ 3, SEC-25)."""
        parts = urlsplit(value)
        host = parts.hostname or ""
        if parts.scheme != "http" or not _is_loopback_host(host):
            raise ValueError("must be an http:// URL on a loopback address (127.0.0.1, ::1)")
        return value

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        # Earlier sources win: explicit init > process env > .env > DB > settings.yaml > defaults.
        yaml_source = GuardedYamlSource(
            settings_cls, yaml_file=config_dir() / "settings.yaml", yaml_file_encoding="utf-8"
        )
        return (
            init_settings,
            env_settings,
            dotenv_settings,
            DbSettingsSource(settings_cls),
            yaml_source,
        )

    # ----- views -----------------------------------------------------------------------------
    def ui_view(self) -> dict[str, Any]:
        """Non-secret settings the UI needs (EffectiveSettings). No paths, no deployment keys."""
        return {
            "timezone": self.timezone,
            "ui_language": self.ui_language,
            "elder_mode": self.elder_mode,
            "modes": {"inactivity_timeout_minutes": self.modes.inactivity_timeout_minutes},
            "slideshow": self.slideshow.model_dump(),
        }

    def log_view(self) -> dict[str, Any]:
        """Effective config for the one startup log line. Secrets appear only as set/unset."""
        data = self.model_dump(mode="json", exclude={"secret_key", "internal_token"})
        data["secret_key"] = "set" if self.secret_key else "unset"
        data["internal_token"] = "set" if self.internal_token else "unset"
        return data

    def secret_values(self) -> list[str]:
        """Secret strings the log redactor must scrub."""
        values = [s.get_secret_value() for s in (self.secret_key, self.internal_token) if s]
        return [v for v in values if v]


def _is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _yaml_path() -> Path:
    return config_dir() / "settings.yaml"


def _format_validation_error(exc: ValidationError, yaml_data: dict[str, Any] | None) -> str:
    """Build a message with the key path and, if the key is in settings.yaml, the file name.

    Only ``loc`` and ``msg`` are used: pydantic's ``input`` is never echoed (it may be a secret).
    """
    lines: list[str] = []
    for err in exc.errors(include_input=False, include_url=False):
        loc = [str(part) for part in err["loc"]]
        key = ".".join(loc)
        source = "environment"
        node: Any = yaml_data
        for part in loc:
            if isinstance(node, dict) and part in node:
                node = node[part]
            else:
                node = None
                break
        else:
            source = str(_yaml_path())
        lines.append(f"{key} ({source}): {err['msg']}")
    return "invalid configuration: " + "; ".join(lines)


def load_settings() -> Settings:
    """Load and validate the effective settings.

    Raises ``ConfigError`` (a ``ValueError``) naming the file and the offending key.
    """
    path = _yaml_path()
    yaml_data: dict[str, Any] | None = None
    if path.is_file():
        try:
            loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            mark = getattr(exc, "problem_mark", None)
            line = f" line {mark.line + 1}" if mark is not None else ""
            raise ConfigError(f"invalid YAML in {path}{line}") from None
        if loaded is not None and not isinstance(loaded, dict):
            raise ConfigError(f"{path}: top level must be a mapping of settings")
        yaml_data = loaded or {}
    try:
        return Settings()
    except ValidationError as exc:
        raise ConfigError(_format_validation_error(exc, yaml_data)) from None
