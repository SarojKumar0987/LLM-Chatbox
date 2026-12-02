"""Token usage and plan limits against PostgreSQL: entitlements, subscription expiry,
duplicate-proof usage, reservations and Redis/PostgreSQL reconciliation, concurrent daily
limits, monthly token and cost limits, and the maintenance jobs."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.redis import get_redis
from app.models import (
    DailyUsage,
    LLMModel,
    Notification,
    PasswordResetToken,
    Plan,
    RefreshToken,
    Subscription,
    TokenUsage,
)
from app.models.enums import SubscriptionStatus
from app.models.token_usage import USAGE_REPLY, USAGE_TITLE
from app.responses.exceptions import UsageLimitException
from app.services.token_reservation_service import UsageMeter
from app.tasks.cleanup_tasks import cleanup_tokens
from app.tasks.notification_tasks import create_notification, purge_read_notifications
from app.tasks.usage_tasks import reconcile_usage
from app.utils.datetime_utils import usage_day
from tests.integration.conftest import gql, register_and_login
from tests.integration.helpers import (
    entitlements,
    new_conversation,
    plan_context,
    run_expirations,
    send_chat,
    services,
    subscribe,
    user_by_email,
)
from tests.integration.test_graphql_chat import SEND, stream

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"


async def test_expired_paid_access_falls_back_to_free_before_the_job_runs(client, ctx):
    headers = await register_and_login(client)
    sub = await subscribe(ctx, EMAIL, "monthly")
    async with ctx.session_factory() as session:
        row = await session.get(Subscription, sub.id)
        row.current_period_end = datetime.now(UTC) - timedelta(hours=1)
        row.auto_renew = True
        await session.commit()
    assert (await entitlements(client, headers))["planCode"] == "monthly"

    async with ctx.session_factory() as session:
        row = await session.get(Subscription, sub.id)
        row.auto_renew = False
        await session.commit()
    ent = await entitlements(client, headers)
    assert ent["planCode"] == "free" and ent["ragEnabled"] is False
    conversation_id = await new_conversation(ctx, EMAIL)
    with pytest.raises(Exception, match="included in your plan"):
        await send_chat(ctx, EMAIL, conversation_id, use_documents=True)

    await run_expirations(ctx, datetime.now(UTC))
    async with ctx.session_factory() as session:
        assert (
            await session.get(Subscription, sub.id)
        ).status == SubscriptionStatus.EXPIRED
    _, plan = await plan_context(ctx)
    assert plan.plan.code == "free" and plan.subscription is not None


async def test_entitlements_show_what_is_left(client, ctx):
    headers = await register_and_login(client)
    ent = await entitlements(client, headers)
    assert ent["planCode"] == "free" and ent["subscriptionStatus"] == "ACTIVE"
    assert ent["accessEndsAt"] is None and ent["documentUploadEnabled"] is False
    assert (ent["messagesLeftToday"], ent["tokensLeftToday"]) == (10, 10_000)
    assert ent["tokensLeftThisPeriod"] is None and ent["costLeftThisPeriod"] is None
    assert ent["requestsPerMinute"] == 10 and len(ent["allowedModelIds"]) == 1

    await send_chat(ctx, EMAIL, await new_conversation(ctx, EMAIL))
    after = await entitlements(client, headers)
    assert after["messagesLeftToday"] == 9 and after["tokensLeftToday"] < 10_000

    await subscribe(ctx, EMAIL, "yearly")
    paid = await entitlements(client, headers)
    assert paid["planCode"] == "yearly" and paid["ragEnabled"] is True
    assert paid["maxFileSizeMb"] == 50 and paid["accessEndsAt"] is not None
    assert paid["requestsPerMinute"] == 60


async def test_usage_is_recorded_once_per_message_with_its_subscription(client, ctx):
    await register_and_login(client)
    conversation_id = await new_conversation(ctx, EMAIL)
    await send_chat(ctx, EMAIL, conversation_id)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        rows = (await session.execute(select(TokenUsage))).scalars().all()
        free_sub = (await session.execute(select(Subscription))).scalar_one()
    reply = next(r for r in rows if r.usage_type == USAGE_REPLY)
    assert reply.subscription_id == free_sub.id and reply.message_id is not None
    assert reply.cost > 0 and isinstance(reply.cost, Decimal)
    assert {r.usage_type for r in rows} == {USAGE_REPLY, USAGE_TITLE}

    async with ctx.session_factory() as session:
        model = await session.get(LLMModel, reply.model_id)
        usage = services(session, ctx).usage
        again = await usage.finalize(
            None,
            user.id,
            model,
            500,
            500,
            conversation_id=conversation_id,
            message_id=reply.message_id,
        )
        await session.commit()
    assert again is None
    async with ctx.session_factory() as session:
        replies = await session.scalar(
            select(func.count())
            .select_from(TokenUsage)
            .where(TokenUsage.usage_type == USAGE_REPLY)
        )
        daily = (await session.execute(select(DailyUsage))).scalar_one()
    assert replies == 1 and daily.message_count == 1


async def test_reservations_keep_redis_and_postgres_in_step(client, ctx):
    await register_and_login(client)
    today = usage_day(datetime.now(UTC))
    meter = UsageMeter(get_redis())
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        container = services(session, ctx)
        model = (
            await session.execute(
                select(LLMModel).where(LLMModel.name == "claude-haiku-5-5")
            )
        ).scalar_one()
        plan = await container.entitlements.plan_context(user.id)
        held = await container.reservations.reserve(
            user.id, plan, 100, 400, model=model
        )
        await session.commit()
    reading = await meter.read(user.id, today)
    assert (reading.messages, reading.tokens) == (1, 500)

    async with ctx.session_factory() as session:
        await services(session, ctx).reservations.release(held.id)
        await session.commit()
    reading = await meter.read(user.id, today)
    assert (reading.messages, reading.tokens) == (0, 0)

    async with ctx.session_factory() as session:
        container = services(session, ctx)
        held = await container.reservations.reserve(
            user.id, plan, 100, 400, model=model
        )
        cost = await container.usage.finalize(held.id, user.id, model, 100, 50)
        await session.commit()
    assert cost == (
        Decimal(100) * model.input_price_per_million
        + Decimal(50) * model.output_price_per_million
    ) / Decimal(1_000_000)
    reading = await meter.read(user.id, today)
    assert (reading.messages, reading.tokens) == (1, 150)

    await meter.set_from_database(user.id, today, 99, 99_999)
    async with ctx.session_factory() as session:
        result = await reconcile_usage(session)
    assert result["meters"] == 1 and result["meters_corrected"] == 1
    reading = await meter.read(user.id, today)
    assert (reading.messages, reading.tokens) == (1, 150)


async def test_concurrent_requests_cannot_exceed_the_daily_message_limit(client, ctx):
    await register_and_login(client)
    _, plan = await plan_context(ctx)
    async with ctx.session_factory() as session:
        user_id = (await user_by_email(session, EMAIL)).id

    async def attempt() -> bool:
        async with ctx.session_factory() as session:
            try:
                await services(session, ctx).reservations.reserve(
                    user_id, plan, 10, 100
                )
            except UsageLimitException:
                return False
            await session.commit()
            return True

    results = await asyncio.gather(*(attempt() for _ in range(15)))
    assert results.count(True) == 10


async def test_monthly_token_and_cost_limits(client, ctx):
    headers = await register_and_login(client)
    conversation_id = await new_conversation(ctx, EMAIL)
    async with ctx.session_factory() as session:
        free = (
            await session.execute(select(Plan).where(Plan.code == "free"))
        ).scalar_one()
        free.monthly_cost_limit = Decimal("0.000001")
        await session.commit()
    with pytest.raises(UsageLimitException, match="Monthly cost limit"):
        await send_chat(ctx, EMAIL, conversation_id)
    result = await stream(
        ctx, headers, SEND, {"c": str(conversation_id), "i": {"content": "hi"}}
    )
    extensions = result.errors[0]["extensions"]
    assert (
        extensions["code"] == "RATE_LIMITED"
        and extensions["reason"] == "USAGE_LIMIT_EXCEEDED"
    )
    assert (
        extensions["retryAfter"] > 0
        and extensions["details"]["period"] == "billing_period"
    )

    async with ctx.session_factory() as session:
        free = await session.get(Plan, free.id)
        free.monthly_cost_limit, free.monthly_token_limit = Decimal(5), 100
        await session.commit()
    with pytest.raises(UsageLimitException, match="Token limit"):
        await send_chat(ctx, EMAIL, conversation_id)
    ent = await entitlements(client, headers)
    assert ent["tokensLeftThisPeriod"] == 100 and ent["costLeftThisPeriod"] == "5.00"


async def test_token_cleanup_keeps_anything_still_useful(client, ctx):
    await register_and_login(client)
    now = datetime.now(UTC)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
        session.add_all(
            [
                RefreshToken(
                    user_id=user.id,
                    token_hash="old",
                    expires_at=now - timedelta(days=40),
                ),
                RefreshToken(
                    user_id=user.id,
                    token_hash="revoked",
                    revoked_at=now,
                    expires_at=now + timedelta(days=5),
                ),
                PasswordResetToken(
                    user_id=user.id,
                    token_hash="used",
                    used_at=now - timedelta(days=40),
                    expires_at=now - timedelta(days=40),
                ),
                PasswordResetToken(
                    user_id=user.id,
                    token_hash="fresh",
                    expires_at=now + timedelta(minutes=30),
                ),
            ]
        )
        await session.commit()
    async with ctx.session_factory() as session:
        counts = await cleanup_tokens(session)
    assert counts == {"refresh_tokens": 1, "password_reset_tokens": 1}
    async with ctx.session_factory() as session:
        hashes = set((await session.execute(select(RefreshToken.token_hash))).scalars())
        resets = set(
            (await session.execute(select(PasswordResetToken.token_hash))).scalars()
        )
    assert "revoked" in hashes and "old" not in hashes and resets == {"fresh"}


async def test_remaining_limits_query(client, ctx):
    headers = await register_and_login(client)
    query = """{ remainingLimits { messagesLeftToday tokensLeftToday tokensLeftThisPeriod
      costLeftThisPeriod requestsPerMinute resetsAt periodResetsAt } }"""
    left = (await gql(client, query, headers=headers)).ok()["remainingLimits"]
    assert (left["messagesLeftToday"], left["tokensLeftToday"]) == (10, 10_000)
    assert left["tokensLeftThisPeriod"] is None and left["costLeftThisPeriod"] is None
    assert left["resetsAt"] < left["periodResetsAt"]
    assert (await gql(client, query)).code == "UNAUTHENTICATED"


async def test_notification_jobs(client, ctx):
    await register_and_login(client)
    async with ctx.session_factory() as session:
        user = await user_by_email(session, EMAIL)
    async with ctx.session_factory() as session:
        assert await create_notification(session, "job:1", user.id, "info", "Hello")
    async with ctx.session_factory() as session:
        assert not await create_notification(session, "job:1", user.id, "info", "Hello")
    async with ctx.session_factory() as session:
        rows = (
            (
                await session.execute(
                    select(Notification).where(Notification.dedupe_key == "job:1")
                )
            )
            .scalars()
            .all()
        )
        assert len(rows) == 1
        rows[0].read_at = datetime.now(UTC) - timedelta(
            days=settings.NOTIFICATION_RETENTION_DAYS + 1
        )
        await session.commit()
    async with ctx.session_factory() as session:
        assert await purge_read_notifications(session) == 1
