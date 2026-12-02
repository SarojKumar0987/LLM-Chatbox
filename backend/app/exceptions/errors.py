"""Application exceptions, shared by GraphQL resolvers, services and the remaining HTTP endpoints.

Each exception carries:
- status_code: the HTTP status used by plain HTTP endpoints (webhooks, invoice PDF, health)
- code: the GraphQL error category returned in extensions.code
- reason: a more specific machine-readable cause (extensions.reason), e.g. FEATURE_UNAVAILABLE
- message, details (safe for clients), headers (e.g. Retry-After, WWW-Authenticate)
"""

from typing import Any

from app.exceptions import messages as msg
from app.exceptions.status_codes import status


class AppException(Exception):
    status_code: int = status.HTTP_400_BAD_REQUEST
    code: str = "BAD_REQUEST"
    reason: str | None = None
    default_message: str = msg.BAD_REQUEST

    def __init__(
        self,
        message: str | None = None,
        details: Any = None,
        headers: dict[str, str] | None = None,
        *,
        reason: str | None = None,
    ):
        self.message = message or self.default_message
        super().__init__(self.message)
        self.details = details
        self.headers = headers
        if reason is not None:
            self.reason = reason


class BadRequestException(AppException):
    pass


class ValidationException(AppException):
    status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    code = "VALIDATION_ERROR"
    default_message = msg.VALIDATION_FAILED


class UnauthorizedException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    code = "UNAUTHENTICATED"
    default_message = msg.NOT_AUTHENTICATED

    def __init__(self, message: str | None = None, details: Any = None, **kwargs: Any):
        super().__init__(message, details, {"WWW-Authenticate": "Bearer"}, **kwargs)


class ForbiddenException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    code = "FORBIDDEN"
    default_message = msg.FORBIDDEN


class FeatureNotAvailableException(ForbiddenException):
    reason = "FEATURE_UNAVAILABLE"
    default_message = msg.FEATURE_UNAVAILABLE


class NotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    code = "NOT_FOUND"
    default_message = msg.NOT_FOUND


class ConflictException(AppException):
    status_code = status.HTTP_409_CONFLICT
    code = "CONFLICT"
    default_message = msg.CONFLICT


class InvalidStatusTransitionException(ConflictException):
    reason = "INVALID_STATUS_TRANSITION"


class PayloadTooLargeException(AppException):
    status_code = status.HTTP_413_CONTENT_TOO_LARGE
    code = "BAD_REQUEST"
    reason = "PAYLOAD_TOO_LARGE"
    default_message = msg.FILE_TOO_LARGE


class UnsupportedMediaTypeException(AppException):
    status_code = status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    code = "BAD_REQUEST"
    reason = "UNSUPPORTED_MEDIA_TYPE"
    default_message = msg.UNSUPPORTED_FILE_TYPE


class RateLimitException(AppException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    code = "RATE_LIMITED"
    default_message = msg.RATE_LIMITED

    def __init__(
        self,
        retry_after: int,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        self.retry_after = max(int(retry_after), 1)
        super().__init__(
            message,
            {**(details or {}), "retry_after": self.retry_after},
            {"Retry-After": str(self.retry_after)},
        )


class UsageLimitException(RateLimitException):
    reason = "USAGE_LIMIT_EXCEEDED"
    default_message = msg.USAGE_LIMIT_REACHED

    def __init__(
        self, message: str, retry_after: int, details: dict[str, Any] | None = None
    ):
        super().__init__(retry_after, message, details)


class InternalServerException(AppException):
    status_code = status.HTTP_500_INTERNAL_SERVER_ERROR
    code = "INTERNAL_SERVER_ERROR"
    default_message = msg.INTERNAL_ERROR


def require[T](value: T | None) -> T:
    """Narrow a value an invariant guarantees; unlike assert, survives python -O."""
    if value is None:
        raise InternalServerException()
    return value


class BadGatewayException(AppException):
    status_code = status.HTTP_502_BAD_GATEWAY
    code = "BAD_GATEWAY"
    default_message = msg.EXTERNAL_SERVICE_FAILED


class ServiceUnavailableException(AppException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    code = "SERVICE_UNAVAILABLE"
    default_message = msg.SERVICE_UNAVAILABLE


class GatewayTimeoutException(AppException):
    status_code = status.HTTP_504_GATEWAY_TIMEOUT
    code = "GATEWAY_TIMEOUT"
    default_message = msg.EXTERNAL_SERVICE_TIMEOUT
