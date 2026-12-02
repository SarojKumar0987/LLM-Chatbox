"""Per-request GraphQL context: a lazily opened database session, the authenticated user,
DataLoaders and the service container.

HTTP: one session per request, closed after the response. Root fields run one after another
(see schema.SerialExecutionContext), so the session is never used concurrently.
WebSocket: only subscriptions run there; each subscription opens its own short-lived sessions,
so nothing holds a database connection for the lifetime of the socket.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import cached_property
from typing import Annotated, Any

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import HTTPConnection
from starlette.websockets import WebSocket
from strawberry.fastapi import BaseContext
from strawberry.types import Info

from app.api.dependencies import InfraDep, bearer_token, client_identifier
from app.graphql.loaders import Loaders
from app.models import User
from app.responses import messages as msg
from app.responses.exceptions import BadRequestException, UnauthorizedException
from app.services.container import Infrastructure, ServiceContainer


class GraphQLContext(BaseContext):
    def __init__(self, connection: HTTPConnection, infra: Infrastructure):
        super().__init__()
        self.connection = connection
        self.infra = infra
        self.is_websocket = isinstance(connection, WebSocket)
        self.connection_params: dict[str, Any] = {}
        self._session: AsyncSession | None = None
        self._user: User | None = None
        self._user_loaded = False

    async def session(self) -> AsyncSession:
        if self.is_websocket:
            raise BadRequestException(msg.SUBSCRIPTIONS_ONLY_OVER_WEBSOCKET)
        if self._session is None:
            self._session = self.infra.session_factory()
        return self._session

    async def services(self) -> ServiceContainer:
        return ServiceContainer(await self.session(), self.infra)

    @asynccontextmanager
    async def isolated_services(self) -> AsyncGenerator[ServiceContainer]:
        async with self.infra.session_factory() as session:
            yield ServiceContainer(session, self.infra)

    @cached_property
    def loaders(self) -> Loaders:
        return Loaders(self.infra.session_factory)

    async def close(self) -> None:
        if self._session is not None:
            await self._session.close()
            self._session = None

    @property
    def token(self) -> str | None:
        if self.is_websocket:
            raw = (
                self.connection_params.get("Authorization")
                or self.connection_params.get("authorization")
                or ""
            )
            scheme, _, token = str(raw).partition(" ")
            return (
                token.strip() if scheme.lower() == "bearer" and token.strip() else None
            )
        return bearer_token(self.connection)

    @property
    def client_id(self) -> str:
        return client_identifier(self.connection, self.token)

    async def user(self) -> User | None:
        if self.is_websocket:
            token = self.token
            if token is None:
                return None
            async with self.isolated_services() as services:
                return await services.auth.user_from_access_token(token)
        if not self._user_loaded:
            token = self.token
            if token:
                self._user = await (await self.services()).auth.user_from_access_token(
                    token
                )
            self._user_loaded = True
        return self._user

    async def require_user(self) -> User:
        user = await self.user()
        if user is None:
            raise UnauthorizedException()
        return user


Context = GraphQLContext
GQLInfo = Info[GraphQLContext, None]


async def get_context(
    connection: HTTPConnection, infra: InfraDep
) -> AsyncGenerator[GraphQLContext]:
    context = GraphQLContext(connection, infra)
    try:
        yield context
    finally:
        await context.close()


ContextDep = Annotated[GraphQLContext, Depends(get_context)]
