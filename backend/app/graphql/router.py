"""The /graphql endpoint: HTTP queries/mutations (with multipart uploads), WebSocket subscriptions
(graphql-transport-ws), GraphiQL in development.

Security on the transport:
- WebSocket: the connection must authenticate in connection_init ({"Authorization": "Bearer ..."})
  and come from an allowed origin; at most GRAPHQL_MAX_SUBSCRIPTIONS_PER_CONNECTION operations.
- Multipart uploads: only with a CSRF preflight header (browsers can't send it cross-site
  without CORS approval) and within MAX_UPLOAD_MB.
- Every HTTP request counts against the transport rate limits (RateLimitMiddleware).
- Subscriptions run only over the WebSocket; over HTTP they're a BAD_REQUEST GraphQL error.
"""

from typing import Any, cast

from fastapi import Depends
from graphql import GraphQLError, GraphQLSyntaxError, OperationDefinitionNode, parse
from graphql.language import OperationType as AstOperationType
from starlette.requests import HTTPConnection
from strawberry.exceptions import ConnectionRejectionError
from strawberry.fastapi import GraphQLRouter
from strawberry.http import GraphQLRequestData
from strawberry.subscriptions import GRAPHQL_TRANSPORT_WS_PROTOCOL
from strawberry.types import ExecutionResult

from app.core.config import settings
from app.graphql.context import GraphQLContext, get_context
from app.graphql.schema import schema
from app.responses import messages as msg
from app.responses.exceptions import (
    AppException,
    BadRequestException,
    PayloadTooLargeException,
    UnauthorizedException,
)

CSRF_HEADERS = (
    "graphql-require-preflight",
    "apollo-require-preflight",
    "x-apollo-operation-name",
)
MULTIPART_OVERHEAD_BYTES = 1024 * 1024


async def upload_guard(connection: HTTPConnection) -> None:
    if connection.scope["type"] != "http":
        return
    content_type = connection.headers.get("content-type", "")
    if not content_type.startswith("multipart/form-data"):
        return
    if not any(connection.headers.get(h) for h in CSRF_HEADERS):
        raise BadRequestException(
            msg.CSRF_HEADER_REQUIRED, reason="CSRF_PREFLIGHT_REQUIRED"
        )
    length = connection.headers.get("content-length")
    limit = settings.MAX_UPLOAD_MB * 1024 * 1024 + MULTIPART_OVERHEAD_BYTES
    if length is None or not length.isdigit() or int(length) > limit:
        raise PayloadTooLargeException(
            f"Uploads can be at most {settings.MAX_UPLOAD_MB} MB",
            {"max_file_size_mb": settings.MAX_UPLOAD_MB},
        )


async def http_guards(connection: HTTPConnection) -> None:
    if connection.scope["type"] == "http":
        await upload_guard(connection)


def is_subscription(data: GraphQLRequestData) -> bool:
    """Whether the request selects a subscription operation (invalid documents: False, so
    Strawberry reports their errors as usual)."""
    if not data.query:
        return False
    try:
        document = parse(data.query)
    except GraphQLSyntaxError:
        return False
    operations = [
        d for d in document.definitions if isinstance(d, OperationDefinitionNode)
    ]
    if data.operation_name is not None:
        operations = [
            o for o in operations if o.name and o.name.value == data.operation_name
        ]
    return (
        len(operations) == 1
        and operations[0].operation == AstOperationType.SUBSCRIPTION
    )


class AppGraphQLRouter(GraphQLRouter):
    async def execute_operation(self, *, request_data: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        requests = request_data if isinstance(request_data, list) else [request_data]
        if any(is_subscription(data) for data in requests):
            error = GraphQLError(
                msg.SUBSCRIPTIONS_REQUIRE_WEBSOCKET, extensions={"code": "BAD_REQUEST"}
            )
            return ExecutionResult(data=None, errors=[error])
        return await super().execute_operation(request_data=request_data, **kwargs)

    async def on_ws_connect(self, context: GraphQLContext) -> dict[str, object] | None:  # type: ignore[override]
        params: Any = (
            context.connection_params
            if isinstance(context.connection_params, dict)
            else {}
        )
        context.connection_params = params
        try:
            await context.require_user()
        except AppException as exc:
            code = (
                exc.code
                if isinstance(exc, UnauthorizedException)
                else "UNAUTHENTICATED"
            )
            raise ConnectionRejectionError(
                {"code": code, "message": exc.message}
            ) from exc
        return None


def build_router() -> AppGraphQLRouter:
    return AppGraphQLRouter(
        schema,
        path="",
        context_getter=cast(Any, get_context),
        graphql_ide="graphiql" if settings.GRAPHQL_IDE else None,
        allow_queries_via_get=False,
        subscription_protocols=[GRAPHQL_TRANSPORT_WS_PROTOCOL],
        max_subscriptions_per_connection=settings.GRAPHQL_MAX_SUBSCRIPTIONS_PER_CONNECTION,
        multipart_uploads_enabled=True,
        allowed_origins=settings.cors_origins,
        dependencies=[Depends(http_guards)],
    )
