"""Exception handling for the plain HTTP endpoints (health, webhooks, invoice PDF), plus the
error classification the GraphQL error formatter reuses.

HTTP error body: {"error": {"code", "reason", "message", "details", "request_id"}}
Sensitive values (inputs, SQL, credentials, stack traces) never reach the client.
"""

from collections.abc import Mapping, Sequence
from typing import Any, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import DBAPIError, IntegrityError, OperationalError, SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ExceptionHandler

from app.core.config import settings
from app.core.logger import get_logger, request_id_var, safe_request_path
from app.responses import messages as msg
from app.responses.exceptions import (
    AppException,
    ConflictException,
    InternalServerException,
    ServiceUnavailableException,
    ValidationException,
)
from app.responses.status_codes import reason_phrase, status

logger = get_logger(__name__)

UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"
KEPT_HEADERS = {"www-authenticate", "retry-after", "allow"}

_HTTP_CODES = {
    status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
    status.HTTP_401_UNAUTHORIZED: "UNAUTHENTICATED",
    status.HTTP_403_FORBIDDEN: "FORBIDDEN",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_409_CONFLICT: "CONFLICT",
    status.HTTP_413_CONTENT_TOO_LARGE: "BAD_REQUEST",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "BAD_REQUEST",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "VALIDATION_ERROR",
    status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
}


def _sqlstate(exc: DBAPIError) -> str | None:
    orig = getattr(exc, "orig", None)
    return getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)


def classify_database_error(exc: SQLAlchemyError) -> AppException:
    """Maps a database error to a safe application error. Only unique-constraint violations are
    duplicates; other integrity errors are conflicts, connection problems are 503, the rest 500."""
    if isinstance(exc, IntegrityError):
        state = _sqlstate(exc)
        if state == UNIQUE_VIOLATION:
            return ConflictException(msg.DUPLICATE_RECORD, reason="DUPLICATE_RECORD")
        if state == FOREIGN_KEY_VIOLATION:
            return ConflictException(msg.CONFLICT, reason="RELATED_RECORD_CONFLICT")
        return InternalServerException()
    if isinstance(exc, OperationalError) or (
        isinstance(exc, DBAPIError) and exc.connection_invalidated
    ):
        return ServiceUnavailableException(msg.DATABASE_UNAVAILABLE)
    return InternalServerException()


def validation_details(errors: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    return [
        {
            "field": ".".join(
                str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path")
            ),
            "message": err.get("msg", "Invalid value"),
            "type": err.get("type", "value_error"),
        }
        for err in errors
    ]


def error_body(
    code: str, message: str, details: Any = None, reason: str | None = None
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "reason": reason,
            "message": message,
            "details": details,
            "request_id": request_id_var.get(),
        }
    }


def _respond(
    request: Request,
    status_code: int,
    body: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> Response:
    safe_headers = {
        k: v for k, v in (headers or {}).items() if k.lower() in KEPT_HEADERS
    } or None
    if request.method == "HEAD":
        return Response(status_code=status_code, headers=safe_headers)
    return JSONResponse(body, status_code=status_code, headers=safe_headers)


async def app_exception_handler(request: Request, exc: AppException) -> Response:
    if exc.status_code >= status.HTTP_500_INTERNAL_SERVER_ERROR:
        logger.error(
            "app_error",
            extra={"code": exc.code, "reason": exc.reason, "error": exc.message},
        )
    return _respond(
        request,
        exc.status_code,
        error_body(exc.code, exc.message, exc.details, exc.reason),
        exc.headers,
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> Response:
    code = _HTTP_CODES.get(
        exc.status_code,
        "BAD_REQUEST" if exc.status_code < 500 else "INTERNAL_SERVER_ERROR",
    )
    message = (
        exc.detail if isinstance(exc.detail, str) else reason_phrase(exc.status_code)
    )
    return _respond(
        request,
        exc.status_code,
        error_body(code, message),
        getattr(exc, "headers", None),
    )


async def request_validation_handler(
    request: Request, exc: RequestValidationError
) -> Response:
    error = ValidationException()
    return _respond(
        request,
        error.status_code,
        error_body(error.code, error.message, validation_details(exc.errors())),
    )


async def response_validation_handler(
    request: Request, exc: ResponseValidationError
) -> Response:
    logger.error(
        "response_validation_failed",
        extra={
            "path": safe_request_path(request.url.path, settings.API_PREFIX),
            "errors": len(exc.errors()),
        },
    )
    error = InternalServerException()
    return _respond(request, error.status_code, error_body(error.code, error.message))


async def database_error_handler(request: Request, exc: SQLAlchemyError) -> Response:
    error = classify_database_error(exc)
    logger.error(
        "database_error",
        extra={
            "path": safe_request_path(request.url.path, settings.API_PREFIX),
            "error_type": type(exc).__name__,
            "classified_as": error.reason or error.code,
        },
    )
    return await app_exception_handler(request, error)


async def unhandled_exception_handler(request: Request, exc: Exception) -> Response:
    logger.exception(
        "unhandled_error",
        extra={"path": safe_request_path(request.url.path, settings.API_PREFIX)},
    )
    error = InternalServerException()
    return _respond(request, error.status_code, error_body(error.code, error.message))


def register_exception_handlers(app: FastAPI) -> None:
    handlers: list[tuple[type[Exception], Any]] = [
        (AppException, app_exception_handler),
        (StarletteHTTPException, http_exception_handler),
        (RequestValidationError, request_validation_handler),
        (ResponseValidationError, response_validation_handler),
        (SQLAlchemyError, database_error_handler),
        (Exception, unhandled_exception_handler),
    ]
    for exc_class, handler in handlers:
        app.add_exception_handler(exc_class, cast(ExceptionHandler, handler))
