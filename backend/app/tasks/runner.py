"""Runs async service code from (synchronous) Celery tasks: a fresh event loop per run,
with its own database engine and Redis client (async connections are tied to a loop)."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.cache_invalidation import session_factory
from app.core.config import settings
from app.core.database import connect_args
from app.core.redis import create_redis, current_redis, set_redis


def run_with_session[T](work: Callable[[AsyncSession], Awaitable[T]]) -> T:
    async def main() -> T:
        engine = create_async_engine(
            settings.DATABASE_URL,
            poolclass=NullPool,
            connect_args=connect_args(settings.DB_WORKER_STATEMENT_TIMEOUT_MS),
        )
        previous = current_redis()
        redis = create_redis()
        set_redis(redis)
        try:
            async with session_factory(engine)() as session:
                return await work(session)
        finally:
            set_redis(previous)
            await redis.aclose()
            await engine.dispose()

    return asyncio.run(main())


def worker_services(session: AsyncSession):
    """The service container in a worker, with the real providers (the API builds the
    same container from overridable FastAPI dependencies)."""
    from app.core.redis import get_redis
    from app.integrations.llm.factory import llm_factory
    from app.integrations.payments.factory import payment_factory
    from app.services.cache_service import CacheService
    from app.services.container import Infrastructure, ServiceContainer
    from app.services.email_service import EmailService
    from app.services.embeddings.embedding_factory import get_embedding_provider
    from app.services.generation_control import GenerationControl
    from app.services.rate_limit_service import RateLimitService
    from app.services.storage.storage_factory import get_storage

    def enqueue(document_id: uuid.UUID) -> None:
        from app.tasks.document_tasks import process_document

        process_document.delay(str(document_id))

    redis = get_redis()
    infra = Infrastructure(
        session_factory=session_factory(session.bind),  # type: ignore[arg-type]
        cache=CacheService(redis),
        rate_limiter=RateLimitService(redis),
        llm_factory=llm_factory,
        payment_factory=payment_factory,
        storage=get_storage(),
        embedder=get_embedding_provider,
        enqueue_document=enqueue,
        email=EmailService(),
        generation_control=GenerationControl(redis),
    )
    return ServiceContainer(session, infra)
