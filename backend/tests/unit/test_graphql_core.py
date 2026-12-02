from types import SimpleNamespace

import pytest
import strawberry
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.config import settings
from app.graphql import schema as schema_module
from app.graphql.error_formatter import ErrorFormatter
from app.responses import (
    BadGatewayException,
    FeatureNotAvailableException,
    NotFoundException,
    RateLimitException,
    UnauthorizedException,
    UsageLimitException,
    messages,
    status,
)
from app.responses.handlers import classify_database_error
from app.responses.status_codes import (
    HTTP_STATUS_NAMES,
    is_client_error,
    is_informational,
    reason_phrase,
)


class Item(BaseModel):
    name: str = Field(min_length=3)


class _DBError(Exception):
    def __init__(self, sqlstate: str):
        super().__init__("secret SQL: INSERT INTO users ... password=hunter2")
        self.sqlstate = sqlstate


@strawberry.type
class Q:
    @strawberry.field
    def missing(self) -> int:
        raise NotFoundException(messages.not_found("Conversation"))

    @strawberry.field
    def limited(self) -> int:
        raise UsageLimitException("Daily message limit reached", 120, {"limit": 10})

    @strawberry.field
    def plan(self) -> int:
        raise FeatureNotAvailableException()

    @strawberry.field
    def crash(self) -> int:
        raise RuntimeError("password=hunter2 at db host 10.0.0.5")

    @strawberry.field
    def invalid(self) -> int:
        Item(name="x")
        return 1

    @strawberry.field
    def duplicate(self) -> int:
        raise IntegrityError("INSERT ...", {"password": "hunter2"}, _DBError("23505"))

    @strawberry.field
    def db_down(self) -> int:
        raise OperationalError("SELECT 1", {}, _DBError("08006"))

    @strawberry.field
    def echo(self, count: int) -> int:
        return count

    @strawberry.field
    def items(self, limit: int = 20) -> list["Q"]:
        return []

    @strawberry.field
    def child(self) -> "Q":
        return Q()


SCHEMA = strawberry.Schema(query=Q, extensions=[ErrorFormatter])


def run(query: str, variables: dict | None = None):
    result = SCHEMA.execute_sync(query, variable_values=variables)
    assert result.errors
    error = result.errors[0]
    return error.message, error.extensions or {}, error.path


def test_app_exceptions_become_coded_graphql_errors():
    assert run("{ missing }") == (
        "Conversation not found",
        {"code": "NOT_FOUND"},
        ["missing"],
    )
    _, ext, _ = run("{ limited }")
    assert (ext["code"], ext["reason"], ext["retryAfter"]) == (
        "RATE_LIMITED",
        "USAGE_LIMIT_EXCEEDED",
        120,
    )
    assert ext["details"]["limit"] == 10
    assert run("{ plan }")[1] == {"code": "FORBIDDEN", "reason": "FEATURE_UNAVAILABLE"}


def test_unexpected_errors_are_masked():
    message, ext, path = run("{ crash }")
    assert (message, ext, path) == (
        messages.INTERNAL_ERROR,
        {"code": "INTERNAL_SERVER_ERROR"},
        ["crash"],
    )


def test_validation_errors_list_fields_without_values():
    _, ext, _ = run("{ invalid }")
    assert ext["code"] == "VALIDATION_ERROR" and ext["details"][0]["field"] == "name"
    assert "x" not in str(ext["details"][0].get("input", ""))


def test_database_errors_are_classified_without_sql():
    message, ext, _ = run("{ duplicate }")
    assert (ext["code"], ext["reason"]) == (
        "CONFLICT",
        "DUPLICATE_RECORD",
    ) and "hunter2" not in message
    assert run("{ dbDown }")[1]["code"] == "SERVICE_UNAVAILABLE"
    fk = classify_database_error(IntegrityError("x", {}, _DBError("23503")))
    assert (fk.code, fk.reason) == ("CONFLICT", "RELATED_RECORD_CONFLICT")
    not_null = classify_database_error(IntegrityError("x", {}, _DBError("23502")))
    assert not_null.code == "INTERNAL_SERVER_ERROR"


def test_bad_variables_are_not_echoed():
    message, ext, _ = run(
        "query($c: Int!) { echo(count: $c) }", {"c": "super-secret-value"}
    )
    assert ext["code"] == "BAD_REQUEST" and "super-secret-value" not in message


def test_limits_reject_deep_wide_and_aliased_queries(monkeypatch):
    monkeypatch.setattr(
        schema_module,
        "_discover",
        lambda package, suffix: (Q,) if suffix == "Query" else (),
    )
    limited = schema_module.build_schema()
    deep = "{ " + "child { " * 12 + "echo(count: 1)" + " }" * 12 + " }"
    assert limited.execute_sync(deep).errors
    wide = (
        "{ "
        + " ".join(
            f"a{i}: items(limit: 100) {{ items(limit: 100) {{ echo(count: 1) }} }}"
            for i in range(3)
        )
        + " }"
    )
    errors = limited.execute_sync(wide).errors
    assert errors and "too complex" in errors[0].message
    aliases = "{ " + " ".join(f"e{i}: echo(count: {i})" for i in range(20)) + " }"
    assert limited.execute_sync(aliases).errors
    bad_literal = limited.execute_sync('{ items(limit: "abc") { echo(count: 1) } }')
    assert (
        bad_literal.errors
        and "Something went wrong" not in bad_literal.errors[0].message
    )
    assert not limited.execute_sync("{ items(limit: 5) { echo(count: 1) } }").errors


def test_introspection_can_be_disabled(monkeypatch):
    monkeypatch.setattr(
        schema_module,
        "_discover",
        lambda package, suffix: (Q,) if suffix == "Query" else (),
    )
    monkeypatch.setattr(settings, "GRAPHQL_INTROSPECTION", False)
    restricted = schema_module.build_schema()
    assert restricted.execute_sync("{ __schema { types { name } } }").errors
    monkeypatch.setattr(settings, "GRAPHQL_INTROSPECTION", True)
    development = schema_module.build_schema()
    assert not development.execute_sync("{ __schema { queryType { name } } }").errors


def test_exceptions_carry_status_headers_and_codes():
    unauthorized = UnauthorizedException()
    assert (unauthorized.status_code, unauthorized.code, unauthorized.headers) == (
        status.HTTP_401_UNAUTHORIZED,
        "UNAUTHENTICATED",
        {"WWW-Authenticate": "Bearer"},
    )
    limited = RateLimitException(30)
    assert limited.headers == {"Retry-After": "30"} and limited.details == {
        "retry_after": 30
    }
    assert BadGatewayException().status_code == status.HTTP_502_BAD_GATEWAY
    assert (
        NotFoundException("x").message == "x"
        and NotFoundException().message == messages.NOT_FOUND
    )


def test_status_codes_are_fastapis_own():
    assert (
        "HTTP_100_CONTINUE" in HTTP_STATUS_NAMES
        and "HTTP_511_NETWORK_AUTHENTICATION_REQUIRED" in HTTP_STATUS_NAMES
    )
    assert all(getattr(status, name) for name in HTTP_STATUS_NAMES)
    assert is_informational(status.HTTP_103_EARLY_HINTS) and is_client_error(
        status.HTTP_429_TOO_MANY_REQUESTS
    )
    assert reason_phrase(status.HTTP_404_NOT_FOUND) == "Not Found"


def test_context_rejects_database_use_over_websocket():
    import asyncio

    from starlette.websockets import WebSocket

    from app.graphql.context import GraphQLContext

    socket = WebSocket(
        {"type": "websocket", "headers": [], "path": "/graphql"},
        receive=None,
        send=None,
    )
    context = GraphQLContext(socket, SimpleNamespace())  # type: ignore[arg-type]
    with pytest.raises(Exception, match="Only subscriptions"):
        asyncio.run(context.session())
