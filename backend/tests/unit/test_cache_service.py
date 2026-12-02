import asyncio
import time
import uuid

import pytest

from app.core.config import Settings, settings
from app.core.constants import cache_keys
from app.core.redis import check_redis, create_redis
from app.services.cache_service import CacheService, SensitiveDataError, counters
from app.utils.redis_utils import redis_key
from tests.fakes import BrokenRedis, FakeRedis


def _settings(**values) -> Settings:
    return Settings(_env_file=None, DATABASE_URL="x", **values)


def test_keys_are_prefixed_per_environment():
    assert redis_key("cache", "plans") == settings.redis_prefix + "cache:plans"
    assert _settings(APP_ENV="testing").redis_prefix == "llm_chatbox:testing:"
    assert _settings(REDIS_KEY_PREFIX="tenant1:").redis_prefix == "tenant1:"
    assert (
        _settings(APP_NAME="My Bot!", APP_ENV="testing").redis_prefix
        == "my_bot:testing:"
    )


async def test_client_uses_a_bounded_pool_with_timeouts_and_retries():
    client = create_redis("redis://127.0.0.1:6379/0")
    kwargs = client.connection_pool.connection_kwargs
    assert client.connection_pool.max_connections == settings.REDIS_MAX_CONNECTIONS
    assert kwargs["socket_timeout"] == settings.REDIS_SOCKET_TIMEOUT_SECONDS
    assert kwargs["socket_connect_timeout"] == settings.REDIS_CONNECT_TIMEOUT_SECONDS
    assert kwargs["retry"].get_retries() == settings.REDIS_RETRY_ATTEMPTS
    assert (
        kwargs["health_check_interval"] == settings.REDIS_HEALTH_CHECK_INTERVAL_SECONDS
    )
    await client.aclose()


async def test_health_check_reports_up_and_down_without_secrets():
    up = await check_redis(FakeRedis())
    assert up.ok and up.latency_ms is not None and up.error is None
    down = await check_redis(BrokenRedis())
    assert not down.ok and down.error == "ConnectionError"
    unreachable = create_redis("redis://:hunter2@127.0.0.1:1/0")
    started = time.perf_counter()
    result = await check_redis(unreachable)
    assert not result.ok and "hunter2" not in str(result)
    assert time.perf_counter() - started < 15
    await unreachable.aclose()


async def test_cache_operations():
    redis = FakeRedis()
    cache = CacheService(redis)
    assert await cache.get("a") is None and not await cache.exists("a")
    assert await cache.set("a", {"x": 1}, ttl=60)
    assert await cache.get("a") == {"x": 1} and await cache.exists("a")
    assert await redis.get(settings.redis_prefix + "cache:a") == '{"x": 1}'
    assert 0 < await cache.ttl("a") <= 60
    assert await cache.expire("a", 5) and await cache.ttl("a") <= 5
    assert await cache.increment("n") == 1 and await cache.increment("n", 4) == 5
    assert await cache.decrement("n", 2) == 3
    assert await cache.delete("a", "n") == 2 and await cache.get("a") is None

    calls = []

    async def load():
        calls.append(1)
        return [1, 2]

    assert await cache.get_or_set("l", load) == [1, 2]
    assert await cache.get_or_set("l", load) == [1, 2] and len(calls) == 1

    async def nothing():
        return None

    assert await cache.get_or_set("none", nothing) is None
    assert not await cache.exists("none")


async def test_delete_by_pattern_only_touches_its_namespace():
    redis = FakeRedis()
    cache = CacheService(redis)
    for plan in range(3):
        await cache.set(cache_keys.plan_config(uuid.uuid4()), {"p": plan})
    await cache.set(cache_keys.ACTIVE_MODELS, [1])
    await redis.set(redis_key("ratelimit", "x"), "1")
    await redis.set("other-app:cache:plan:config:1", "1")
    assert await cache.count("plan:config:*") == 3
    assert await cache.delete_by_pattern(cache_keys.PLAN_CONFIG_PATTERN) == 3
    assert await cache.exists(cache_keys.ACTIVE_MODELS)
    assert await redis.get(redis_key("ratelimit", "x")) == "1"
    assert await redis.get("other-app:cache:plan:config:1") == "1"


async def test_cache_entries_expire():
    cache = CacheService(FakeRedis())
    await cache.set("short", 1, ttl=1)
    assert await cache.get("short") == 1
    await asyncio.sleep(1.2)
    assert await cache.get("short") is None


async def test_secrets_are_never_cached():
    cache = CacheService(FakeRedis())
    for value in (
        {"email": "a@b.c", "password_hash": "x"},
        {"user": {"refresh_token": "abc"}},
        [{"card_number": "4111"}],
        {"razorpay": {"key_secret": "s"}},
    ):
        with pytest.raises(SensitiveDataError):
            await cache.set("k", value)
    assert await cache.set("k", {"tokens_today": 5, "token_limit": 9})


async def test_cache_survives_a_redis_outage():
    cache = CacheService(BrokenRedis())
    errors = counters.errors
    assert await cache.get("a") is None
    assert not await cache.set("a", 1)
    assert await cache.delete("a") == 0 and not await cache.exists("a")
    assert (
        await cache.increment("n") is None and await cache.delete_by_pattern("*") == 0
    )

    async def load():
        return {"from": "database"}

    assert await cache.get_or_set("a", load) == {"from": "database"}
    assert counters.errors > errors
