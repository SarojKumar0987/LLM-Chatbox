"""Rate limiting: the sliding window, the rules, the per-process fallback and the
transport-level middleware (no database)."""

import asyncio
import uuid

import httpx
import pytest

from app.api.dependencies import get_rate_limiter
from app.core.config import settings
from app.core.constants import rate_limits
from app.core.redis import set_redis
from app.main import create_app
from app.middleware.rate_limiter import is_exempt
from app.responses.exceptions import RateLimitException
from app.schemas.rate_limit import KeyBy
from app.services.rate_limit_service import RateLimitService
from tests.fakes import BrokenRedis, FakeRedis


async def test_rate_limiter_blocks_after_limit():
    limiter = RateLimitService(FakeRedis())
    for _ in range(3):
        await limiter.hit("t", "user:1", limit=3, window_seconds=60)
    with pytest.raises(RateLimitException) as exc:
        await limiter.hit("t", "user:1", limit=3, window_seconds=60)
    assert 1 <= int(exc.value.headers["Retry-After"]) <= 60
    await limiter.hit("t", "user:2", limit=3, window_seconds=60)


async def test_rate_limiter_falls_back_to_a_local_limit_when_redis_is_down():
    from tests.fakes import BrokenRedis

    limiter = RateLimitService(BrokenRedis())
    identifier = f"user:{uuid.uuid4()}"
    for _ in range(2):
        await limiter.hit("t", identifier, limit=2, window_seconds=60)
    with pytest.raises(RateLimitException):
        await limiter.hit("t", identifier, limit=2, window_seconds=60)


async def test_concurrent_requests_cannot_exceed_the_limit():
    limiter = RateLimitService(FakeRedis())

    async def attempt() -> bool:
        try:
            await limiter.hit("chat", "user:1", 10, 60)
            return True
        except RateLimitException:
            return False

    results = await asyncio.gather(*(attempt() for _ in range(50)))
    assert results.count(True) == 10


async def test_sliding_window_retry_after_and_separate_identifiers():
    limiter = RateLimitService(FakeRedis())
    for _ in range(3):
        await limiter.hit("login", "ip:1.2.3.4", 3, 60)
    with pytest.raises(RateLimitException) as exc:
        await limiter.hit("login", "ip:1.2.3.4", 3, 60)
    assert 55 <= exc.value.retry_after <= 60
    assert exc.value.headers["Retry-After"] == str(exc.value.retry_after)
    await limiter.hit("login", "ip:5.6.7.8", 3, 60)
    await limiter.hit("register", "ip:1.2.3.4", 3, 60)
    assert await limiter.remaining("login", "ip:1.2.3.4", 3, 60) == 0
    assert await limiter.remaining("login", "ip:5.6.7.8", 3, 60) == 2


async def test_sliding_window_frees_slots_as_they_age():
    limiter = RateLimitService(FakeRedis())
    await limiter.hit("t", "u", 2, 1)
    await limiter.hit("t", "u", 2, 1)
    with pytest.raises(RateLimitException):
        await limiter.hit("t", "u", 2, 1)
    await asyncio.sleep(1.1)
    await limiter.hit("t", "u", 2, 1)


async def test_rate_limits_hold_while_redis_is_down():
    limiter = RateLimitService(BrokenRedis())
    who = f"ip:{uuid.uuid4()}"
    results = []
    for _ in range(5):
        try:
            await limiter.hit("login", who, 3, 60)
            results.append(True)
        except RateLimitException:
            results.append(False)
    assert results == [True, True, True, False, False]


def test_rules_read_settings_when_used(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_PER_MINUTE", 3)
    rule = rate_limits.login_rule()
    assert (rule.scope, rule.limit, rule.window_seconds, rule.key_by) == (
        "login",
        3,
        60,
        KeyBy.IP,
    )
    assert rate_limits.chat_rule(None).limit == settings.RATE_LIMIT_CHAT_PER_MINUTE
    assert rate_limits.chat_rule(7).limit == 7
    assert rate_limits.register_rule().window_seconds == 3600
    assert rate_limits.login_account_rule().key_by == KeyBy.ACCOUNT


async def test_check_reports_remaining_without_raising():
    limiter = RateLimitService(FakeRedis())
    first = await limiter.check("t", "u", 2, 60)
    assert first.allowed and first.remaining == 1 and not first.degraded
    await limiter.check("t", "u", 2, 60)
    third = await limiter.check("t", "u", 2, 60)
    assert not third.allowed and third.remaining == 0 and third.retry_after >= 1
    degraded = await RateLimitService(BrokenRedis()).check(
        "t", str(uuid.uuid4()), 2, 60
    )
    assert degraded.allowed and degraded.degraded


def test_exempt_paths():
    assert is_exempt("/health", "GET") and is_exempt("/health/ready", "GET")
    assert is_exempt("/api/webhooks/razorpay", "POST")
    assert is_exempt("/api/webhooks/stripe/", "POST")
    assert is_exempt("/graphql", "OPTIONS")
    assert not is_exempt("/graphql", "POST")
    assert not is_exempt("/api/invoices/1/pdf", "GET")


@pytest.fixture
async def limited_client(monkeypatch):
    redis = FakeRedis()
    set_redis(redis)
    monkeypatch.setattr(settings, "RATE_LIMIT_IP_PER_MINUTE", 2)
    app = create_app()
    limiter = RateLimitService(FakeRedis())
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        yield c
    set_redis(None)


async def test_middleware_returns_429_with_retry_after(limited_client):
    query = {"query": "{ __typename }"}
    statuses = [
        (await limited_client.post("/graphql", json=query)).status_code
        for _ in range(3)
    ]
    assert statuses == [200, 200, 429]
    limited = await limited_client.post("/graphql", json=query)
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    body = limited.json()["error"]
    assert body["code"] == "RATE_LIMITED" and body["request_id"]
    assert limited.headers["x-request-id"] == body["request_id"]
    head = await limited_client.head("/api/invoices/x/pdf")
    assert head.status_code == 429 and head.content == b""


async def test_middleware_never_counts_health_or_webhooks(limited_client):
    for _ in range(5):
        assert (await limited_client.get("/health")).status_code == 200
    for _ in range(3):
        webhook = await limited_client.post("/api/webhooks/razorpay", content=b"{}")
        assert webhook.status_code != 429
    assert (
        await limited_client.post("/graphql", json={"query": "{ __typename }"})
    ).status_code == 200
