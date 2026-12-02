"""FastAPI dependencies: overridable infrastructure providers (tests swap these through
app.dependency_overrides), the service container, Bearer authentication, and the
identifiers rate limits count by (middleware/rate_limiter.py, graphql/extensions/rate_limit.py).
Used by the GraphQL context getter and the remaining HTTP endpoints."""

import hashlib
import inspect
import uuid
from collections.abc import Callable
from typing import Annotated, Any, cast

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.requests import HTTPConnection

from app.core.database import SessionLocal, get_db
from app.core.redis import get_redis
from app.core.security import decode_access_token
from app.integrations.llm.factory import LLMProviderFactory, llm_factory
from app.integrations.payments.factory import PaymentGatewayFactory, payment_factory
from app.models import User
from app.responses.exceptions import UnauthorizedException
from app.services.cache_service import CacheService
from app.services.container import Infrastructure, ServiceContainer
from app.services.document_service import Enqueue
from app.services.email_service import EmailService
from app.services.embeddings.base_embedding import EmbeddingProvider
from app.services.embeddings.embedding_factory import get_embedding_provider
from app.services.generation_control import GenerationControl
from app.services.google_auth_service import GoogleTokenVerifier, google_verifier
from app.services.rate_limit_service import RateLimitService
from app.services.storage.base_storage import FileStorage
from app.services.storage.storage_factory import get_storage

SessionDep = Annotated[AsyncSession, Depends(get_db)]
bearer_scheme = HTTPBearer(auto_error=False)


async def resolve(app: object, provider: Callable[[], Any]) -> Any:
    """A provider's value for code outside dependency injection (middleware), honouring
    app.dependency_overrides; overrides may be sync (tests use lambdas) or async."""
    overrides = getattr(app, "dependency_overrides", None) or {}
    value = overrides.get(provider, provider)()
    return await value if inspect.isawaitable(value) else value


async def get_cache() -> CacheService:
    return CacheService(get_redis())


async def get_rate_limiter() -> RateLimitService:
    return RateLimitService(get_redis())


async def get_llm_factory() -> LLMProviderFactory:
    return llm_factory


async def get_payment_factory() -> PaymentGatewayFactory:
    return payment_factory


async def get_file_storage() -> FileStorage:
    return get_storage()


async def get_embedder() -> Callable[[], EmbeddingProvider]:
    return get_embedding_provider


async def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return cast("async_sessionmaker[AsyncSession]", SessionLocal)


async def get_enqueue_document() -> Enqueue:
    def enqueue(document_id: uuid.UUID) -> None:
        from app.tasks.document_tasks import process_document

        process_document.delay(str(document_id))

    return enqueue


async def get_generation_control() -> GenerationControl:
    return GenerationControl(get_redis())


async def get_google_verifier() -> GoogleTokenVerifier | None:
    return google_verifier()


async def get_email_service() -> EmailService:
    return EmailService()


async def get_infrastructure(
    session_factory: Annotated[
        async_sessionmaker[AsyncSession], Depends(get_session_factory)
    ],
    cache: Annotated[CacheService, Depends(get_cache)],
    rate_limiter: Annotated[RateLimitService, Depends(get_rate_limiter)],
    llm: Annotated[LLMProviderFactory, Depends(get_llm_factory)],
    payments: Annotated[PaymentGatewayFactory, Depends(get_payment_factory)],
    storage: Annotated[FileStorage, Depends(get_file_storage)],
    embedder: Annotated[Callable[[], EmbeddingProvider], Depends(get_embedder)],
    enqueue: Annotated[Enqueue, Depends(get_enqueue_document)],
    email: Annotated[EmailService, Depends(get_email_service)],
    control: Annotated[GenerationControl, Depends(get_generation_control)],
    google: Annotated[GoogleTokenVerifier | None, Depends(get_google_verifier)],
) -> Infrastructure:
    return Infrastructure(
        session_factory,
        cache,
        rate_limiter,
        llm,
        payments,
        storage,
        embedder,
        enqueue,
        email,
        control,
        google,
    )


InfraDep = Annotated[Infrastructure, Depends(get_infrastructure)]


async def get_services(session: SessionDep, infra: InfraDep) -> ServiceContainer:
    return ServiceContainer(session, infra)


ServicesDep = Annotated[ServiceContainer, Depends(get_services)]


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    services: ServicesDep,
) -> User:
    if credentials is None:
        raise UnauthorizedException()
    return await services.auth.user_from_access_token(credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def bearer_token(connection: HTTPConnection) -> str | None:
    header = connection.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    return token.strip() if scheme.lower() == "bearer" and token.strip() else None


def client_ip(connection: HTTPConnection) -> str:
    """The client's IP. Behind a proxy, run uvicorn with --proxy-headers (and
    --forwarded-allow-ips set to the proxy) so this is the real client, not the proxy."""
    return connection.client.host if connection.client else "unknown"


def token_user_id(token: str | None) -> str | None:
    if not token:
        return None
    try:
        return str(decode_access_token(token)["sub"])
    except UnauthorizedException:
        return None


def client_identifier(connection: HTTPConnection, token: str | None) -> str:
    user_id = token_user_id(token)
    return f"user:{user_id}" if user_id else f"ip:{client_ip(connection)}"


def account_identifier(email: str) -> str:
    """Rate-limit key for an account named in a request (login, reset): a hash, so no
    email address ends up in Redis."""
    return "acct:" + hashlib.sha256(email.strip().lower().encode()).hexdigest()[:32]
