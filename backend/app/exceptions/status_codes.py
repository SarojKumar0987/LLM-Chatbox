"""HTTP status codes: FastAPI's own constants, re-exported (no numbers are redefined here).

from app.exceptions.status_codes import status
status.HTTP_404_NOT_FOUND
"""

from http import HTTPStatus

from fastapi import status

_DEPRECATED: frozenset[str] = frozenset(getattr(status, "__deprecated__", {}))
HTTP_STATUS_NAMES: tuple[str, ...] = tuple(
    name for name in dir(status) if name.startswith("HTTP_") and name not in _DEPRECATED
)


def reason_phrase(code: int) -> str:
    return HTTPStatus(code).phrase


def is_informational(code: int) -> bool:
    return HTTPStatus(code).is_informational


def is_success(code: int) -> bool:
    return HTTPStatus(code).is_success


def is_redirect(code: int) -> bool:
    return HTTPStatus(code).is_redirection


def is_client_error(code: int) -> bool:
    return HTTPStatus(code).is_client_error


def is_server_error(code: int) -> bool:
    return HTTPStatus(code).is_server_error


__all__ = [
    "HTTP_STATUS_NAMES",
    "is_client_error",
    "is_informational",
    "is_redirect",
    "is_server_error",
    "is_success",
    "reason_phrase",
    "status",
]
