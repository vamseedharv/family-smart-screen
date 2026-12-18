"""One error envelope: RFC 9457 problem+json with a stable machine code (ARCHITECTURE 6.7)."""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from backend.app.requestctx import current_request_id

PROBLEM_BASE = "https://family-companion.local/problems/"
PROBLEM_MEDIA_TYPE = "application/problem+json"

_TITLES = {
    400: "Bad request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not found",
    405: "Method not allowed",
    409: "Conflict",
    413: "Payload too large",
    415: "Unsupported media type",
    422: "Validation failed",
    429: "Too many requests",
    500: "Internal error",
    503: "Service unavailable",
}


class DomainError(Exception):
    """A business or trust-boundary rule failed. Mapped to a problem document by one handler."""

    def __init__(
        self,
        status: int,
        code: str,
        title: str | None = None,
        *,
        detail: str | None = None,
        params: dict[str, Any] | None = None,
        errors: list[dict[str, str]] | None = None,
    ) -> None:
        super().__init__(code)
        self.status = status
        self.code = code
        self.title = title or _TITLES.get(status, "Error")
        self.detail = detail
        self.params = params
        self.errors = errors


def problem_body(
    status: int,
    code: str,
    title: str | None = None,
    *,
    detail: str | None = None,
    params: dict[str, Any] | None = None,
    errors: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    slug = code.split(".", maxsplit=1)[0].replace("_", "-")
    body: dict[str, Any] = {
        "type": f"{PROBLEM_BASE}{slug}",
        "title": title or _TITLES.get(status, "Error"),
        "status": status,
        "code": code,
    }
    if detail:
        body["detail"] = detail
    if params:
        body["params"] = params
    if errors:
        body["errors"] = errors
    request_id = current_request_id()
    if request_id:
        body["request_id"] = request_id
    return body


def problem_response(
    status: int,
    code: str,
    title: str | None = None,
    *,
    headers: dict[str, str] | None = None,
    **kwargs: Any,
) -> JSONResponse:
    return JSONResponse(
        problem_body(status, code, title, **kwargs),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=headers,
    )


_QUOTED = re.compile(r"'([^']+)'")


def format_errors(raw_errors: Iterable[Any]) -> list[dict[str, str]]:
    """Pydantic/FastAPI error dicts to the contract's ``errors`` list (never echoes input)."""
    result: list[dict[str, str]] = []
    for err in raw_errors:
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")]
        message = str(err.get("msg", "invalid"))
        if err.get("type") in {"literal_error", "enum"}:
            expected = (err.get("ctx") or {}).get("expected", "")
            options = _QUOTED.findall(str(expected))
            if options:
                message = "must be one of " + ", ".join(options)
        result.append({"field": ".".join(loc), "message": message})
    return result


def _validation_errors(exc: RequestValidationError) -> list[dict[str, str]]:
    return format_errors(exc.errors())


def validation_problem(errors: list[dict[str, str]]) -> JSONResponse:
    return problem_response(422, "validation.failed", errors=errors)


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def _domain(_: Request, exc: DomainError) -> JSONResponse:
        return problem_response(
            exc.status,
            exc.code,
            exc.title,
            detail=exc.detail,
            params=exc.params,
            errors=exc.errors,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        return validation_problem(_validation_errors(exc))

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            404: "resource.not_found",
            405: "request.method_not_allowed",
        }.get(exc.status_code, "request.failed")
        headers = dict(exc.headers) if exc.headers else None
        return problem_response(exc.status_code, code, headers=headers)
