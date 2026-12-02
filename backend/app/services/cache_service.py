"""The cache: JSON values in Redis under "<prefix>cache:<key>", with expiry.

Redis being down never breaks a request: reads miss (the caller loads from PostgreSQL),
writes and deletes are skipped and logged. Keys are listed in core/constants/cache_keys.py;
invalidation on commit is in core/cache_invalidation.py.
"""

import json
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.logger import get_logger
from app.utils.redis_utils import redis_key, scan_keys, unlink_matching

logger = get_logger(__name__)

NAMESPACE = "cache"

SENSITIVE_FIELDS = frozenset(
    {
        "password",
        "password_hash",
        "hashed_password",
        "token",
        "access_token",
        "refresh_token",
        "token_hash",
        "secret",
        "api_key",
        "key_secret",
        "webhook_secret",
        "signature",
        "card",
        "card_number",
        "cvv",
        "vpa",
        "bank_account",
    }
)


class SensitiveDataError(ValueError):
    pass


def check_safe(value: Any, path: str = "") -> None:
    if isinstance(value, dict):
        for k, v in value.items():
            if str(k).lower() in SENSITIVE_FIELDS:
                raise SensitiveDataError(
                    f"Refusing to cache sensitive field '{path}{k}'"
                )
            check_safe(v, f"{path}{k}.")
    elif isinstance(value, list | tuple):
        for item in value:
            check_safe(item, path)


@dataclass
class CacheCounters:
    hits: int = 0
    misses: int = 0
    errors: int = 0


counters = CacheCounters()


class CacheService:
    def __init__(self, redis: Redis, namespace: str = NAMESPACE):
        self.redis = redis
        self.namespace = namespace

    def key(self, key: str) -> str:
        return redis_key(self.namespace, key)

    def _failed(self, action: str, key: str | Iterable[str], exc: Exception) -> None:
        counters.errors += 1
        logger.warning(
            "cache_unavailable",
            extra={"action": action, "key": key, "error": type(exc).__name__},
        )

    async def get(self, key: str) -> Any | None:
        try:
            raw = await self.redis.get(self.key(key))
        except RedisError as exc:
            self._failed("get", key, exc)
            return None
        if raw is None:
            counters.misses += 1
            return None
        counters.hits += 1
        try:
            return json.loads(raw)
        except ValueError:
            await self.delete(key)
            return None

    async def set(self, key: str, value: Any, ttl: int | None = None) -> bool:
        check_safe(value)
        try:
            await self.redis.set(
                self.key(key),
                json.dumps(value, default=str),
                ex=ttl or settings.CACHE_TTL_SECONDS,
            )
        except RedisError as exc:
            self._failed("set", key, exc)
            return False
        return True

    async def delete(self, *keys: str) -> int:
        if not keys:
            return 0
        try:
            return int(await self.redis.delete(*(self.key(k) for k in keys)))
        except RedisError as exc:
            self._failed("delete", keys, exc)
            return 0

    async def exists(self, key: str) -> bool:
        try:
            return bool(await self.redis.exists(self.key(key)))
        except RedisError as exc:
            self._failed("exists", key, exc)
            return False

    async def increment(
        self, key: str, amount: int = 1, ttl: int | None = None
    ) -> int | None:
        try:
            value = int(await self.redis.incrby(self.key(key), amount))
            if ttl and value == amount:
                await self.redis.expire(self.key(key), ttl)
        except RedisError as exc:
            self._failed("increment", key, exc)
            return None
        return value

    async def decrement(self, key: str, amount: int = 1) -> int | None:
        try:
            return int(await self.redis.decrby(self.key(key), amount))
        except RedisError as exc:
            self._failed("decrement", key, exc)
            return None

    async def expire(self, key: str, ttl: int) -> bool:
        try:
            return bool(await self.redis.expire(self.key(key), ttl))
        except RedisError as exc:
            self._failed("expire", key, exc)
            return False

    async def ttl(self, key: str) -> int | None:
        try:
            left = int(await self.redis.ttl(self.key(key)))
        except RedisError as exc:
            self._failed("ttl", key, exc)
            return None
        return left if left >= 0 else None

    async def get_or_set[T](
        self, key: str, loader: Callable[[], Awaitable[T]], ttl: int | None = None
    ) -> T:
        cached = await self.get(key)
        if cached is not None:
            return cached
        value = await loader()
        if value is not None:
            await self.set(key, value, ttl)
        return value

    async def delete_by_pattern(self, pattern: str) -> int:
        try:
            return await unlink_matching(self.redis, self.key(pattern))
        except RedisError as exc:
            self._failed("delete_by_pattern", pattern, exc)
            return 0

    async def count(self, pattern: str = "*", limit: int = 100_000) -> int:
        total = 0
        try:
            async for _ in scan_keys(self.redis, self.key(pattern), 1000):
                total += 1
                if total >= limit:
                    break
        except RedisError as exc:
            self._failed("count", pattern, exc)
            return 0
        return total
