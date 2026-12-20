"""Structured API errors and exception handlers.

Every error response follows the envelope documented in section 2.2 of
``docs/API_CONTRACT.md``.
"""

from __future__ import annotations

import logging
from typing import Any, Mapping

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("aerotrace.api.errors")


class ApiError(Exception):
    """Base class for handled API errors."""

    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code
        self.details: dict[str, Any] = dict(details or {})


class BadRequest(ApiError):
    status_code = 400
    code = "INVALID_REQUEST"


class InvalidCursor(ApiError):
    status_code = 400
    code = "INVALID_CURSOR"


class NotFound(ApiError):
    status_code = 404
    code = "NOT_FOUND"


class ValidationFailed(ApiError):
    status_code = 422
    code = "VALIDATION_ERROR"


class InvestigationNotComplete(ApiError):
    status_code = 409
    code = "INVESTIGATION_NOT_COMPLETE"


class InvestigationFailed(ApiError):
    status_code = 409
    code = "INVESTIGATION_FAILED"


class RateLimited(ApiError):
    status_code = 429
    code = "RATE_LIMITED"


class UpstreamUnavailable(ApiError):
    status_code = 502
    code = "UPSTREAM_SOURCE_UNAVAILABLE"


class DataUnavailable(ApiError):
    status_code = 503
    code = "DATA_UNAVAILABLE"


def error_body(
    *,
    code: str,
    message: str,
    details: Mapping[str, Any] | None = None,
    request_id: str | None = None,
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": dict(details or {}),
            "request_id": request_id or "req_unavailable",
        }
    }


def _request_id(request: Request) -> str:
    value = getattr(request.state, "request_id", None)
    return value if isinstance(value, str) and value else "req_unavailable"


def register_error_handlers(app: FastAPI) -> None:
    """Attach handlers that never expose stack traces or secrets."""

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                code=exc.code,
                message=exc.message,
                details=exc.details,
                request_id=_request_id(request),
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_request_validation(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = [
            {
                "location": [str(part) for part in error.get("loc", ())],
                "message": str(error.get("msg", "")),
                "type": str(error.get("type", "")),
            }
            for error in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content=error_body(
                code="VALIDATION_ERROR",
                message="The request failed schema or semantic validation.",
                details={"errors": errors},
                request_id=_request_id(request),
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        if exc.status_code == 404:
            code = "NOT_FOUND"
            message = "The requested resource was not found."
        elif exc.status_code in (400, 405):
            code = "INVALID_REQUEST"
            message = str(exc.detail) if exc.detail else "The request is not valid."
        else:
            code = "INTERNAL_ERROR" if exc.status_code >= 500 else "INVALID_REQUEST"
            message = str(exc.detail) if exc.detail else "The request could not be processed."
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(
                code=code,
                message=message,
                details={},
                request_id=_request_id(request),
            ),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled exception",
            extra={"method": request.method, "path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content=error_body(
                code="INTERNAL_ERROR",
                message="An unexpected internal error occurred.",
                details={},
                request_id=_request_id(request),
            ),
        )
