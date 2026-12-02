"""Distributed rate limiting: a sliding window per (scope, identifier) in Redis.

The check and the update run in one Lua script, so concurrent requests (on any number of
workers) can't both see "one left": Redis runs scripts one at a time. The window slides,
so there's no burst of 2x the limit at a fixed-window boundary. Time comes from the Redis
server (TIME), so app servers' clocks don't matter.

While Redis is unreachable, limits are enforced per process by an in-memory sliding
window instead of being dropped, so login and registration limits never fail open.
Usage (paid) limits don't depend on this: they're enforced in PostgreSQL.
Rules are defined in core/constants/rate_limits.py.
"""

import asyncio
import math
import time
import uuid
from collections import defaultdict, deque

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.logger import get_logger
from app.responses.exceptions import RateLimitException
from app.schemas.rate_limit import RateLimitResult, RateLimitRule
from app.utils.redis_utils import redis_key, to_int

logger = get_logger(__name__)

SLIDING_WINDOW = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local limit = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  local retry = window
  if oldest[2] then retry = tonumber(oldest[2]) + window - now end
  return {0, count, retry}
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return {1, count + 1, 0}
"""


class LocalSlidingWindow:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = asyncio.Lock()

    async def hit(self, key: str, limit: int, window_seconds: int) -> tuple[int, int]:
        async with self._lock:
            now = time.monotonic()
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return len(hits), max(math.ceil(hits[0] + window_seconds - now), 1)
            hits.append(now)
            if len(self._hits) > 50_000:
                for stale in [k for k, v in self._hits.items() if not v][:10_000]:
                    del self._hits[stale]
            return len(hits), 0


_local = LocalSlidingWindow()


class RateLimitService:
    def __init__(self, redis: Redis, namespace: str = "ratelimit"):
        self.redis = redis
        self.namespace = namespace

    def key(self, scope: str, identifier: str) -> str:
        return redis_key(self.namespace, scope, identifier)

    async def check(
        self, scope: str, identifier: str, limit: int, window_seconds: int
    ) -> RateLimitResult:
        key = self.key(scope, identifier)
        try:
            allowed, count, retry_ms = await self.redis.eval(
                SLIDING_WINDOW, 1, key, limit, window_seconds * 1000, uuid.uuid4().hex
            )
        except RedisError as exc:
            logger.warning(
                "rate_limit_redis_unavailable",
                extra={"scope": scope, "error": type(exc).__name__},
            )
            count, retry_after = await _local.hit(key, limit, window_seconds)
            return RateLimitResult(
                allowed=retry_after == 0,
                limit=limit,
                remaining=max(limit - count, 0),
                retry_after=retry_after,
                degraded=True,
            )
        ok = bool(to_int(allowed))
        return RateLimitResult(
            allowed=ok,
            limit=limit,
            remaining=max(limit - to_int(count), 0),
            retry_after=0 if ok else max(math.ceil(to_int(retry_ms) / 1000), 1),
        )

    async def hit(
        self, scope: str, identifier: str, limit: int, window_seconds: int
    ) -> RateLimitResult:
        result = await self.check(scope, identifier, limit, window_seconds)
        if not result.allowed:
            raise RateLimitException(retry_after=result.retry_after)
        return result

    async def enforce(self, rule: RateLimitRule, identifier: str) -> RateLimitResult:
        return await self.hit(rule.scope, identifier, rule.limit, rule.window_seconds)

    async def remaining(
        self, scope: str, identifier: str, limit: int, window_seconds: int
    ) -> int | None:
        key = self.key(scope, identifier)
        try:
            now_s, now_us = await self.redis.time()
            now_ms = int(now_s) * 1000 + int(now_us) // 1000
            used = await self.redis.zcount(
                key, now_ms - window_seconds * 1000 + 1, "+inf"
            )
        except RedisError:
            return None
        return max(limit - int(used), 0)
