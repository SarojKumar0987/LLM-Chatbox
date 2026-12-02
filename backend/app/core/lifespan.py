from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from app.core.config import settings
from app.core.database import engine
from app.core.logger import get_logger, setup_logging
from app.core.redis import check_redis, close_redis, init_redis
from app.core.security import validate_jwt_keys
from app.models.document_chunk import EMBEDDING_DIMENSIONS

logger = get_logger(__name__)


async def _warm_up_database() -> None:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
            column_type = await conn.scalar(
                text(
                    "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                    "WHERE attrelid = to_regclass('document_chunks') "
                    "AND attname = 'embedding'"
                )
            )
    except Exception:
        logger.warning("database_unreachable_at_startup", exc_info=True)
        return
    if column_type is None:
        return
    if column_type.startswith("vector") != settings.PGVECTOR_ENABLED:
        logger.error(
            "pgvector_setting_mismatch",
            extra={
                "pgvector_enabled": settings.PGVECTOR_ENABLED,
                "embedding_column": column_type,
            },
        )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    setup_logging(settings.LOG_LEVEL, settings.LOG_JSON)
    if settings.EMBEDDING_DIMENSIONS != EMBEDDING_DIMENSIONS:
        raise RuntimeError(
            f"EMBEDDING_DIMENSIONS={settings.EMBEDDING_DIMENSIONS} but the database column "
            f"has {EMBEDDING_DIMENSIONS} dimensions"
        )
    validate_jwt_keys()
    init_redis()
    redis = await check_redis()
    if redis.ok:
        logger.info("redis_connected", extra={"latency_ms": redis.latency_ms})
    else:
        logger.warning("redis_unreachable_at_startup", extra={"error": redis.error})
    await _warm_up_database()
    logger.info("startup", extra={"env": settings.APP_ENV})
    try:
        yield
    finally:
        try:
            await close_redis()
        finally:
            await engine.dispose()
        logger.info("shutdown")
