"""Redis: cache invalidation driven by database changes, behaviour while Redis is down,
and the Lua scripts and cache against a real server.

Real-server tests run when TEST_REDIS_URL is set (use a spare database, e.g.
redis://127.0.0.1:6379/15); only keys under a random test prefix are touched."""

import asyncio
import os
import uuid
from datetime import date

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.constants import cache_keys
from app.core.redis import check_redis, create_redis, get_redis, set_redis
from app.models import LLMModel
from app.models.enums import SubscriptionStatus
from app.responses.exceptions import RateLimitException, UsageLimitException
from app.services.cache_service import CacheService
from app.services.rate_limit_service import RateLimitService
from app.services.token_reservation_service import UsageMeter
from tests.fakes import BrokenRedis
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import (
    cache,
    entitlements,
    new_conversation,
    plan_context,
    send_chat,
    subscribe,
)

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"
URL = os.environ.get("TEST_REDIS_URL") or "redis://127.0.0.1:6379/15"


async def test_subscription_cache_is_dropped_when_payments_change_the_plan(client, ctx):
    headers = await register_and_login(client)
    user_id, plan = await plan_context(ctx)
    assert plan.plan.code == "free"
    assert await cache().exists(cache_keys.user_subscription(user_id))

    await subscribe(ctx, EMAIL, "monthly")
    assert not await cache().exists(cache_keys.user_subscription(user_id))
    _, plan = await plan_context(ctx)
    assert (
        plan.plan.code == "monthly"
        and plan.subscription.status == SubscriptionStatus.ACTIVE
    )
    assert (await entitlements(client, headers))["planCode"] == "monthly"

    cancel = "mutation { cancelSubscription(immediately: true) { status } }"
    (await gql(client, cancel, headers=headers)).ok()
    assert (await entitlements(client, headers))["planCode"] == "free"


async def test_model_catalog_cache_follows_model_changes(client, ctx):
    headers = await register_and_login(client)
    query = "{ models { name displayName available } }"
    first = (await gql(client, query, headers=headers)).ok()["models"]
    assert await cache().exists(cache_keys.ACTIVE_MODELS)
    async with ctx.session_factory() as session:
        haiku = (
            await session.execute(
                select(LLMModel).where(LLMModel.name == "claude-haiku-5-5")
            )
        ).scalar_one()
        haiku.display_name = "Haiku (renamed)"
        await session.commit()
    assert not await cache().exists(cache_keys.ACTIVE_MODELS)
    models = {
        m["name"]: m for m in (await gql(client, query, headers=headers)).ok()["models"]
    }
    assert models["claude-haiku-5-5"]["displayName"] == "Haiku (renamed)"
    assert len(models) == len(first)


async def test_usage_limits_hold_while_redis_is_down(client, ctx):
    headers = await register_and_login(client)
    conversation_id = await new_conversation(ctx, EMAIL)
    working = get_redis()
    set_redis(BrokenRedis())
    try:
        for _ in range(10):
            await send_chat(ctx, EMAIL, conversation_id)
        with pytest.raises(UsageLimitException, match="Daily message limit"):
            await send_chat(ctx, EMAIL, conversation_id)
        assert (await gql(client, "{ plans { code } }")).ok()["plans"]
        assert (await entitlements(client, headers))["messagesLeftToday"] == 0
        health = await client.get("/health/ready")
        assert health.status_code == 503 and health.json()["checks"][
            "redis"
        ].startswith("error")
    finally:
        set_redis(working)


@pytest.fixture
async def real_redis(monkeypatch):
    prefix = f"test-{uuid.uuid4().hex[:8]}:"
    monkeypatch.setattr(settings, "REDIS_KEY_PREFIX", prefix)
    client = create_redis(URL)
    try:
        yield client
    finally:
        try:
            async for key in client.scan_iter(match=prefix + "*"):
                await client.delete(key)
        finally:
            await client.aclose()


async def test_real_redis_health_and_cache(real_redis):
    assert (await check_redis(real_redis)).ok
    cache = CacheService(real_redis)
    await cache.set("a", {"x": 1}, ttl=30)
    assert await cache.get("a") == {"x": 1}
    assert await cache.delete_by_pattern("*") == 1


async def test_real_redis_rate_limit_is_atomic_across_connections(real_redis):
    limiter = RateLimitService(real_redis)

    async def attempt() -> bool:
        try:
            await limiter.hit("chat", "user:1", 10, 60)
            return True
        except RateLimitException:
            return False

    results = await asyncio.gather(*(attempt() for _ in range(40)))
    assert results.count(True) == 10


async def test_real_redis_usage_meter_is_atomic(real_redis):
    meter = UsageMeter(real_redis, enabled=True)
    user, day = uuid.uuid4(), date(2026, 12, 1)
    await meter.set_from_database(user, day, 0, 0)
    verdicts = await asyncio.gather(
        *(
            meter.try_reserve(
                user,
                day,
                messages=1,
                tokens=10,
                min_tokens=10,
                message_limit=7,
                token_limit=None,
            )
            for _ in range(30)
        )
    )
    assert sum(v.allowed for v in verdicts) == 7
