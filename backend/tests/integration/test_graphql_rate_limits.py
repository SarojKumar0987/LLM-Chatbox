"""GraphQL authorization and rate limits: admin cache/usage statistics, plan-based chat
limits, login/registration/password-reset limits, transport-level 429s and batching."""

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.constants import cache_keys
from app.models import Plan, PlanFeature
from tests.fakes import FakeRedis
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import cache, make_admin, new_conversation, send_chat
from tests.integration.test_graphql_chat import SEND, stream

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"


async def test_admin_cache_and_usage_statistics_need_permissions(client, ctx):
    user = await register_and_login(client)
    await send_chat(ctx, EMAIL, await new_conversation(ctx, EMAIL))
    admin = await make_admin(client, ctx)
    stats = """{ cacheStats { redisOk latencyMs processHits processMisses hitRate keys { group keys } }
      usageStats(days: 7) { activeUsers messages inputTokens outputTokens cost
        averageCostPerMessage byModel { model requests cost } topUsers { email messages } } }"""
    clear = "mutation { clearCache(namespace: PLANS) }"
    for query in (stats, clear):
        assert (await gql(client, query, headers=user)).code == "FORBIDDEN"

    await gql(client, "{ plans { code } }")
    data = (await gql(client, stats, headers=admin)).ok()
    cache_stats, usage = data["cacheStats"], data["usageStats"]
    assert cache_stats["redisOk"] is True
    assert {k["group"] for k in cache_stats["keys"]} >= {
        "plans",
        "subscriptions",
        "usage_meters",
    }
    assert usage["activeUsers"] == 1 and usage["messages"] == 1
    assert usage["byModel"][0]["model"] == "claude-haiku-5-5"
    assert usage["topUsers"][0]["email"] == EMAIL
    assert (await gql(client, clear, headers=admin)).ok()["clearCache"] >= 1
    assert not await cache().exists(cache_keys.ACTIVE_PLANS)
    bad = await gql(client, "{ usageStats(days: 0) { messages } }", headers=admin)
    assert bad.code == "VALIDATION_ERROR"


async def test_chat_rate_limit_comes_from_the_plan(client, ctx, shared_limiter):
    headers = await register_and_login(client)
    async with ctx.session_factory() as session:
        feature = (
            await session.execute(
                select(PlanFeature)
                .join(Plan)
                .where(Plan.code == "free", PlanFeature.key == "requests_per_minute")
            )
        ).scalar_one()
        feature.value = "2"
        await session.commit()
    conversation_id = str(await new_conversation(ctx, EMAIL))
    results = [
        await stream(
            ctx, headers, SEND, {"c": conversation_id, "i": {"content": f"hi {i}"}}
        )
        for i in range(3)
    ]
    assert [r.code for r in results] == [None, None, "RATE_LIMITED"]
    assert 1 <= results[2].errors[0]["extensions"]["retryAfter"] <= 60


async def test_login_register_and_reset_limits(
    client, ctx, shared_limiter, monkeypatch
):
    await register_and_login(client)
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_PER_ACCOUNT_PER_HOUR", 3)
    login = "mutation($i: LoginInput!) { login(input: $i) { accessToken } }"
    codes = [
        (
            await gql(client, login, {"i": {"email": EMAIL, "password": "wrong-pass"}})
        ).code
        for _ in range(4)
    ]
    assert codes == ["UNAUTHENTICATED"] * 2 + ["RATE_LIMITED"] * 2
    other = await gql(
        client, login, {"i": {"email": "x@example.com", "password": "wrong-pass"}}
    )
    assert other.code == "UNAUTHENTICATED"

    register = "mutation($i: RegisterInput!) { register(input: $i) { id } }"
    results = [
        (
            await gql(
                client,
                register,
                {"i": {"email": f"n{i}@example.com", "password": "password123"}},
            )
        ).code
        for i in range(settings.RATE_LIMIT_REGISTER_PER_HOUR)
    ]
    assert results[-1] == "RATE_LIMITED"

    forgot = (
        "mutation($i: ForgotPasswordInput!) { forgotPassword(input: $i) { success } }"
    )
    codes = [
        (await gql(client, forgot, {"i": {"email": EMAIL}})).code
        for _ in range(settings.RATE_LIMIT_PASSWORD_RESET_PER_HOUR + 1)
    ]
    assert codes[-1] == "RATE_LIMITED" and codes[0] is None


async def test_transport_rate_limits_return_429(
    client, ctx, shared_limiter, monkeypatch
):
    headers = await register_and_login(client)
    monkeypatch.setattr(settings, "RATE_LIMIT_DEFAULT_PER_MINUTE", 2)
    statuses = [
        (
            await client.post(
                "/graphql",
                json={"query": "{ me { id } }"},
                headers={"Authorization": headers["Authorization"]},
            )
        ).status_code
        for _ in range(3)
    ]
    assert statuses == [200, 200, 429]
    limited = await client.post(
        "/graphql",
        json={"query": "{ me { id } }"},
        headers={"Authorization": headers["Authorization"]},
    )
    assert limited.status_code == 429 and int(limited.headers["retry-after"]) >= 1
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert (
        await client.post("/graphql", json={"query": "{ plans { code } }"})
    ).status_code == 200

    monkeypatch.setattr(settings, "RATE_LIMIT_IP_PER_MINUTE", 1)
    shared_limiter.redis = FakeRedis()
    assert (
        await client.post("/graphql", json={"query": "{ plans { code } }"})
    ).status_code == 200
    assert (
        await client.post("/graphql", json={"query": "{ plans { code } }"})
    ).status_code == 429


async def test_batched_graphql_requests_are_rejected(client):
    response = await client.post(
        "/graphql",
        json=[{"query": "{ plans { code } }"}, {"query": "{ plans { code } }"}],
    )
    assert response.status_code == 400
