"""Structured JSON logging to stdout (journald), with secret redaction (SEC-22, US-001, US-011).

Never logged at any level: PINs, session ids, tokens, ``.env`` values. The redactor scrubs the exact
secret values it is given plus any value of an ``FC_*`` variable whose name looks secret.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any

from backend.app.requestctx import current_request_id

_HANDLER_TAG = "_fc_json_handler"
_SECRET_NAME_PARTS = ("SECRET", "TOKEN", "PIN", "PASSWORD", "KEY", "PEPPER")
_MIN_SECRET_LEN = 6
REDACTED = "***"


def secret_values_from_environ(environ: dict[str, str] | None = None) -> list[str]:
    env = os.environ if environ is None else environ
    values = []
    for name, value in env.items():
        if name.startswith("FC_") and any(part in name for part in _SECRET_NAME_PARTS):  # noqa: SIM102
            if len(value) >= _MIN_SECRET_LEN:
                values.append(value)
    return values


class Redactor(logging.Filter):
    """Replaces known secret strings in the message, arguments and exception text."""

    def __init__(self) -> None:
        super().__init__()
        self._secrets: list[str] = []

    def set_secrets(self, secrets: list[str]) -> None:
        unique = {s for s in secrets if len(s) >= _MIN_SECRET_LEN}
        self._secrets = sorted(unique, key=len, reverse=True)

    def scrub(self, text: str) -> str:
        for secret in self._secrets:
            if secret in text:
                text = text.replace(secret, REDACTED)
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = str(record.msg)
        record.msg = self.scrub(message)
        record.args = None
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = self.scrub(record.exc_text)
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            record.fields = json.loads(self.scrub(json.dumps(fields, default=str)))
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line; JSON escaping also prevents log injection."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id:
            payload["request_id"] = request_id
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update({k: v for k, v in fields.items() if k not in payload})
        if record.exc_text:
            payload["exc"] = record.exc_text
        elif record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return _redactor.scrub(json.dumps(payload, ensure_ascii=False, default=str))


_redactor = Redactor()
_factory_state = {"installed": False}


def _install_record_factory() -> None:
    """Scrub every record at creation so every handler (also test capture) sees redacted text."""
    if _factory_state["installed"]:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        _redactor.filter(record)
        return record

    logging.setLogRecordFactory(factory)
    _factory_state["installed"] = True


def configure_logging(level: str, secrets: list[str] | None = None) -> Redactor:
    """Install one JSON stdout handler on the root logger (idempotent)."""
    _redactor.set_secrets([*(secrets or []), *secret_values_from_environ()])
    root = logging.getLogger()
    for handler in list(root.handlers):
        if getattr(handler, _HANDLER_TAG, False):
            root.removeHandler(handler)
    handler = logging.StreamHandler(sys.stdout)
    setattr(handler, _HANDLER_TAG, True)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.setLevel(level)
    _install_record_factory()
    for name in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    return _redactor
