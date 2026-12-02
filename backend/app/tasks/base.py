"""Shared task plumbing: retry policy, single-run locks for scheduled jobs and idempotency
marks. Celery tasks are synchronous, so this uses a small synchronous Redis client.

- RETRY: transient failures (database or Redis connection errors, timeouts) are retried
  with exponential backoff and jitter, up to CELERY_TASK_MAX_RETRIES times.
- single_run(): a scheduled job runs at most once at a time across all workers (a Redis
  lock with expiry), so a slow run and the next beat tick, or two beat processes by
  mistake, can't overlap. The jobs are idempotent too (rows claimed with SKIP LOCKED),
  so if Redis is down the job still runs.
- once(): records that a task with this key finished, so a redelivered or retried
  message (acks_late) doesn't repeat a side effect such as sending an email.
"""

import contextlib
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import wraps
from typing import Any

import redis
from redis.exceptions import RedisError
from sqlalchemy.exc import DBAPIError, OperationalError

from app.core.config import settings
from app.core.logger import get_logger
from app.utils.redis_utils import redis_key

logger = get_logger(__name__)

RETRYABLE: tuple[type[BaseException], ...] = (
    OperationalError,
    DBAPIError,
    RedisError,
    ConnectionError,
    TimeoutError,
)
RETRY: dict[str, Any] = {
    "autoretry_for": RETRYABLE,
    "retry_backoff": 5,
    "retry_backoff_max": settings.CELERY_RETRY_BACKOFF_MAX_SECONDS,
    "retry_jitter": True,
    "max_retries": settings.CELERY_TASK_MAX_RETRIES,
}

_RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then return redis.call('DEL', KEYS[1]) end
return 0
"""

_client: redis.Redis | None = None


def sync_redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            protocol=2,
            socket_timeout=settings.REDIS_SOCKET_TIMEOUT_SECONDS,
            socket_connect_timeout=settings.REDIS_CONNECT_TIMEOUT_SECONDS,
        )
    return _client


def set_sync_redis(client: redis.Redis | None) -> None:
    global _client
    _client = client


@contextmanager
def task_lock(name: str, ttl_seconds: int) -> Iterator[bool]:
    """Yields True when this process holds the lock, False when another run holds it.
    Redis down: yields True (the jobs are idempotent; better to run than to stall)."""
    key, token = redis_key("lock", "task", name), uuid.uuid4().hex
    client = sync_redis()
    try:
        acquired = bool(client.set(key, token, nx=True, ex=ttl_seconds))
    except RedisError:
        logger.warning("task_lock_unavailable", extra={"task": name})
        yield True
        return
    try:
        yield acquired
    finally:
        if acquired:
            with contextlib.suppress(RedisError):
                client.eval(_RELEASE, 1, key, token)


def single_run(name: str, ttl_seconds: int | None = None) -> Callable:
    """Decorator for scheduled task bodies: skip (return {"skipped": True}) while another
    run of the same job holds the lock. The lock outlives the task's hard time limit."""
    ttl = ttl_seconds or settings.CELERY_TASK_TIME_LIMIT_SECONDS + 60

    def decorate(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with task_lock(name, ttl) as acquired:
                if not acquired:
                    logger.info("task_skipped_already_running", extra={"task": name})
                    return {"skipped": True}
                return fn(*args, **kwargs)

        return wrapper

    return decorate


def already_done(kind: str, key: str) -> bool:
    try:
        return bool(sync_redis().exists(redis_key("done", kind, key)))
    except RedisError:
        return False


def mark_done(kind: str, key: str, ttl_seconds: int = 7 * 24 * 3600) -> None:
    try:
        sync_redis().set(redis_key("done", kind, key), "1", ex=ttl_seconds)
    except RedisError:
        logger.warning("task_done_mark_failed", extra={"kind": kind})
