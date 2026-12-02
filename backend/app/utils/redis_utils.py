from collections.abc import AsyncIterator

from redis.asyncio import Redis

from app.core.config import settings

SCAN_BATCH = 500


def redis_key(*parts: object) -> str:
    """A namespaced key with the environment prefix ("<app>:<env>:"), so environments
    sharing a server can't collide: redis_key("cache", "plans") ->
    "llm_chatbox:development:cache:plans"."""
    return settings.redis_prefix + ":".join(str(p) for p in parts)


async def scan_keys(
    redis: Redis, pattern: str, batch: int = SCAN_BATCH
) -> AsyncIterator[str]:
    """Keys matching a full (already prefixed) glob pattern, with SCAN (never KEYS, which
    blocks the server)."""
    async for key in redis.scan_iter(match=pattern, count=batch):
        yield key


async def unlink_matching(redis: Redis, pattern: str, batch: int = SCAN_BATCH) -> int:
    """Deletes keys matching a full glob pattern in batches (UNLINK frees memory in the
    background). Returns how many were deleted."""
    deleted, pending = 0, []
    async for key in scan_keys(redis, pattern, batch):
        pending.append(key)
        if len(pending) >= batch:
            deleted += int(await redis.unlink(*pending))
            pending = []
    if pending:
        deleted += int(await redis.unlink(*pending))
    return deleted


def to_int(value: object, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bytes):
        value = value.decode()
    return int(float(value))  # type: ignore[arg-type]
