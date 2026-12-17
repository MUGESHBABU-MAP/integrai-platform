"""Centralised error types, handlers and the public API error envelope."""

import time
from collections.abc import Mapping
from enum import StrEnum
from http import HTTPStatus
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from integrai_api.core.logging import logger
from integrai_api.core.request_context import get_request_id


class ErrorCode(StrEnum):
    """Machine-readable error codes exposed by the API."""

    APP_ERROR = "app_error"
    VALIDATION_ERROR = "validation_error"
    NOT_FOUND = "not_found"
    METHOD_NOT_ALLOWED = "method_not_allowed"
    HTTP_ERROR = "http_error"
    STORAGE_UNAVAILABLE = "storage_unavailable"
    INTERNAL_ERROR = "internal_error"


class AppError(Exception):
    """Base exception for expected, safe-to-expose application failures."""

    def __init__(
        self,
        *,
        code: ErrorCode,
        message: str,
        status_code: int,
        details: list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details


def _resolve_request_id(request: Request) -> str:
    request_id = get_request_id(request)
    if request_id is None:
        request_id = str(uuid4())
        request.state.request_id = request_id
    return request_id


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: list[dict[str, Any]] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    error: dict[str, Any] = {
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if details:
        error["details"] = details

    response_headers = dict(headers) if headers else {}
    response_headers["X-Request-ID"] = request_id
    return JSONResponse(
        status_code=status_code,
        content={"error": error},
        headers=response_headers,
    )


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    """Return a safe envelope for expected application errors."""

    request_id = _resolve_request_id(request)
    if exc.status_code >= 500:
        logger.error(
            "application error",
            extra={
                "event": "application_error",
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": exc.status_code,
                "error_code": str(exc.code),
            },
        )
    return _error_response(
        status_code=exc.status_code,
        code=str(exc.code),
        message=exc.message,
        request_id=request_id,
        details=exc.details,
    )


async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Normalise FastAPI validation failures without echoing raw input values."""

    details = [
        {
            "location": list(error["loc"]),
            "message": error["msg"],
            "type": error["type"],
        }
        for error in exc.errors()
    ]
    return _error_response(
        status_code=HTTPStatus.UNPROCESSABLE_ENTITY,
        code=ErrorCode.VALIDATION_ERROR,
        message="Request validation failed.",
        request_id=_resolve_request_id(request),
        details=details,
    )


async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """Normalise framework HTTP exceptions into the public error envelope."""

    if exc.status_code == HTTPStatus.NOT_FOUND:
        code = ErrorCode.NOT_FOUND
        message = "The requested resource was not found."
    elif exc.status_code == HTTPStatus.METHOD_NOT_ALLOWED:
        code = ErrorCode.METHOD_NOT_ALLOWED
        message = "The request method is not allowed for this resource."
    else:
        code = ErrorCode.HTTP_ERROR
        try:
            message = HTTPStatus(exc.status_code).phrase
        except ValueError:
            message = "Request failed."

    return _error_response(
        status_code=exc.status_code,
        code=code,
        message=message,
        request_id=_resolve_request_id(request),
        headers=exc.headers,
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Log unexpected failures and return a safe, non-revealing 500 response."""

    request_id = _resolve_request_id(request)
    log_fields: dict[str, Any] = {
        "event": "unhandled_exception",
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status_code": HTTPStatus.INTERNAL_SERVER_ERROR,
    }
    started_at: object = getattr(request.state, "started_at", None)
    if isinstance(started_at, float):
        log_fields["duration_ms"] = round((time.perf_counter() - started_at) * 1000, 2)

    logger.error(
        "unhandled exception",
        extra=log_fields,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return _error_response(
        status_code=HTTPStatus.INTERNAL_SERVER_ERROR,
        code=ErrorCode.INTERNAL_ERROR,
        message="An unexpected error occurred.",
        request_id=request_id,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach all application-wide exception handlers."""

    app.add_exception_handler(AppError, app_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_error_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, unhandled_exception_handler)
