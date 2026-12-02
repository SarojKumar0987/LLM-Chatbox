from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.cache_invalidation import session_factory
from app.core.config import settings


def connect_args(statement_timeout_ms: int) -> dict[str, Any]:
    """asyncpg connection options: connect timeout and server-side time limits, so a slow
    query or a forgotten open transaction can't hold a connection (or locks) forever."""
    server_settings = {
        "application_name": settings.APP_NAME[:60],
        "idle_in_transaction_session_timeout": str(
            settings.DB_IDLE_IN_TRANSACTION_TIMEOUT_MS
        ),
    }
    if statement_timeout_ms:
        server_settings["statement_timeout"] = str(statement_timeout_ms)
    return {
        "timeout": settings.DB_CONNECT_TIMEOUT_SECONDS,
        "server_settings": server_settings,
    }


engine = create_async_engine(
    settings.DATABASE_URL,
    pool_pre_ping=settings.DB_POOL_PRE_PING,
    pool_size=settings.DB_POOL_SIZE,
    max_overflow=settings.DB_MAX_OVERFLOW,
    pool_timeout=settings.DB_POOL_TIMEOUT_SECONDS,
    pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
    connect_args=connect_args(settings.DB_STATEMENT_TIMEOUT_MS),
)

SessionLocal = session_factory(engine)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
