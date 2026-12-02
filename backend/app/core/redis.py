"""The shared async Redis client: one connection pool per process, created and closed by the
FastAPI lifespan (lazily elsewhere, e.g. in Celery tasks).

- Timeouts on connect and on every command, so a slow or dead Redis can't hang a request.
- Connection errors and timeouts are retried with exponential backoff (REDIS_RETRY_ATTEMPTS).
- Idle connections are health-checked before reuse (REDIS_HEALTH_CHECK_INTERVAL_SECONDS).
- Every key goes through utils.redis_utils.redis_key(), which adds the environment prefix
  ("<app>:<env>:"), so environments sharing a server can't collide.

protocol=2 (RESP2): the local Redis on Windows doesn't support RESP3.
"""

import time
from dataclasses import dataclass

from redis.asyncio import ConnectionPool, Redis
from redis.asyncio.retry import Retry
from redis.backoff import ExponentialBackoff
from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError

from app.core.config import settings

_redis: Redis | None = None


def create_redis(url: str | None = None) -> Redis:
    pool = ConnectionPool.from_url(
        url or settings.REDIS_URL,
        decode_responses=True,
        protocol=2,
        max_connections=settings.REDIS_MAX_CONNECTIONS,
        socket_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
        socket_connect_timeout=settings.REDIS_CONNECT_TIMEOUT_SECONDS,
        health_check_interval=settings.REDIS_HEALTH_CHECK_INTERVAL_SECONDS,
        retry=Retry(
            ExponentialBackoff(cap=1.0, base=0.05), settings.REDIS_RETRY_ATTEMPTS
        ),
        retry_on_error=[RedisConnectionError, RedisTimeoutError],
    )
    return Redis(connection_pool=pool)


def init_redis(url: str | None = None) -> Redis:
    global _redis
    _redis = create_redis(url)
    return _redis


def get_redis() -> Redis:
    if _redis is None:
        return init_redis()
    return _redis


def current_redis() -> Redis | None:
    return _redis


def set_redis(client: Redis | None) -> None:
    global _redis
    _redis = client


async def close_redis() -> None:
    global _redis
    if _redis is not None:
        await _redis.aclose()
        _redis = None


@dataclass(frozen=True)
class RedisHealth:
    ok: bool
    latency_ms: float | None = None
    error: str | None = None  # the exception type only; never the URL or a password


async def check_redis(client: Redis | None = None) -> RedisHealth:
    started = time.perf_counter()
    try:
        await (client or get_redis()).ping()
    except (RedisError, OSError) as exc:
        return RedisHealth(False, error=type(exc).__name__)
    return RedisHealth(True, round((time.perf_counter() - started) * 1000, 2))
