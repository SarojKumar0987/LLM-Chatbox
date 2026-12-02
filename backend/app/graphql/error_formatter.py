"""Turns resolver exceptions into standard GraphQL errors: message, path and extensions.

    {"message": "...", "path": [...], "extensions": {"code": "NOT_FOUND", "reason": ..., "details": ...}}

Codes: BAD_REQUEST, UNAUTHENTICATED, FORBIDDEN, NOT_FOUND, CONFLICT, VALIDATION_ERROR,
RATE_LIMITED, BAD_GATEWAY, GATEWAY_TIMEOUT, SERVICE_UNAVAILABLE, INTERNAL_SERVER_ERROR.
GraphQL keeps HTTP 200 for execution errors. Anything unexpected is masked as
INTERNAL_SERVER_ERROR and only logged server-side.
"""

import re
from typing import Any

from graphql import GraphQLError
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from strawberry.extensions import MaskErrors

from app.core.logger import get_logger
from app.core.metrics import GRAPHQL_ERRORS
from app.responses import messages as msg
from app.responses.exceptions import (
    AppException,
    InternalServerException,
    ValidationException,
)
from app.responses.handlers import classify_database_error, validation_details

logger = get_logger("app.graphql")

# graphql-core echoes rejected variable values ("... invalid value: ... 'secret'"); never send them back.
_VARIABLE_ERROR = re.compile(r"^Variable '(\$\w+)'")


def _request_error_message(message: str) -> str:
    if match := _VARIABLE_ERROR.match(message):
        return f"Variable '{match.group(1)}' has an invalid value"
    return message


def _is_request_error(error: GraphQLError) -> bool:
    original = error.original_error
    return original is None or (
        isinstance(original, GraphQLError) and error.path is None
    )


def to_app_exception(error: Exception | None) -> AppException | None:
    if isinstance(error, AppException):
        return error
    if isinstance(error, ValidationError):
        return ValidationException(
            msg.VALIDATION_FAILED, validation_details(error.errors())
        )
    if isinstance(error, SQLAlchemyError):
        return classify_database_error(error)
    return None


def extensions_for(exc: AppException) -> dict[str, Any]:
    extensions: dict[str, Any] = {"code": exc.code}
    if exc.reason:
        extensions["reason"] = exc.reason
    if exc.details is not None:
        extensions["details"] = exc.details
    if retry_after := getattr(exc, "retry_after", None):
        extensions["retryAfter"] = retry_after
    return extensions


def is_unexpected(error: GraphQLError) -> bool:
    return (
        not _is_request_error(error) and to_app_exception(error.original_error) is None
    )


class ErrorFormatter(MaskErrors):
    def __init__(self) -> None:
        super().__init__(
            should_mask_error=lambda _: False, error_message=msg.INTERNAL_ERROR
        )

    def _format(self, error: GraphQLError) -> GraphQLError:
        common: dict[str, Any] = {
            "nodes": error.nodes,
            "source": error.source,
            "positions": error.positions,
            "path": error.path,
        }
        if _is_request_error(error):
            return GraphQLError(
                _request_error_message(error.message),
                extensions={"code": "BAD_REQUEST"},
                **common,
            )
        exc = to_app_exception(error.original_error)
        if exc is None:
            exc = InternalServerException()
        return GraphQLError(
            exc.message, extensions=extensions_for(exc), original_error=None, **common
        )

    def _process_errors(self, errors: list[GraphQLError]) -> list[GraphQLError]:
        formatted = [self._format(error) for error in errors]
        for error in formatted:
            GRAPHQL_ERRORS.labels((error.extensions or {}).get("code", "UNKNOWN")).inc()
        return formatted


def log_errors(errors: list[GraphQLError]) -> None:
    for error in errors:
        original = error.original_error
        if is_unexpected(error):
            logger.error(
                "graphql_unexpected_error",
                exc_info=original,
                extra={"path": error.path, "error_type": type(original).__name__},
            )
        else:
            exc = to_app_exception(original) if original is not None else None
            if exc is not None and exc.code in (
                "INTERNAL_SERVER_ERROR",
                "SERVICE_UNAVAILABLE",
                "BAD_GATEWAY",
                "GATEWAY_TIMEOUT",
            ):
                logger.warning(
                    "graphql_service_error",
                    extra={
                        "path": error.path,
                        "code": exc.code,
                        "error_type": type(original).__name__,
                    },
                )
