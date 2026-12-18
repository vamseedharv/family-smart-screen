"""JSON request-body dependency with the ADR-028 order: 415 content type, 413 size, 422 schema.

FastAPI parses declared body models before it runs dependencies, which would put 422 ahead of auth.
So routes declare no body parameter: the auth dependency (route level) runs first, then this one.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from fastapi import Request
from pydantic import BaseModel, ValidationError

from backend.app.errors import DomainError, format_errors

MAX_JSON_BYTES = 64 * 1024
M = TypeVar("M", bound=BaseModel)


def _media_type(request: Request) -> str:
    return request.headers.get("content-type", "").split(";")[0].strip().lower()


def _has_body(request: Request) -> bool:
    length = request.headers.get("content-length")
    if length is not None:
        return length.strip() != "0"
    return "transfer-encoding" in request.headers


async def _read_limited(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared is not None and declared.strip().isdigit() and int(declared) > MAX_JSON_BYTES:
        raise DomainError(413, "request.too_large", "Request body too large")
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_JSON_BYTES:
            raise DomainError(413, "request.too_large", "Request body too large")
        chunks.append(chunk)
    return b"".join(chunks)


def _parse(model: type[M], raw: bytes) -> M:
    try:
        data: Any = json.loads(raw) if raw else None
    except (ValueError, UnicodeDecodeError):
        raise DomainError(
            422, "validation.failed", errors=[{"field": "", "message": "body is not valid JSON"}]
        ) from None
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise DomainError(
            422, "validation.failed", errors=format_errors(exc.errors(include_input=False))
        ) from None


def json_body(model: type[M]) -> Callable[[Request], Awaitable[M]]:
    """Required JSON body."""

    async def dependency(request: Request) -> M:
        if _media_type(request) != "application/json":
            raise DomainError(415, "request.unsupported_media_type", "Unsupported media type")
        return _parse(model, await _read_limited(request))

    return dependency


def optional_json_body(model: type[M]) -> Callable[[Request], Awaitable[M | None]]:
    """Body may be absent; when present it must be JSON."""

    async def dependency(request: Request) -> M | None:
        if not _has_body(request):
            return None
        if _media_type(request) != "application/json":
            raise DomainError(415, "request.unsupported_media_type", "Unsupported media type")
        raw = await _read_limited(request)
        return _parse(model, raw) if raw else None

    return dependency
