"""Usage building blocks without a database: the Redis usage meter, subscription access
rules, plan configs, costs and time helpers."""

import asyncio
import uuid
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from app.core.config import settings
from app.models.enums import SubscriptionStatus
from app.services.entitlement_service import PlanConfig, PlanContext, SubscriptionInfo
from app.services.token_reservation_service import UsageMeter
from app.utils.datetime_utils import seconds_until_next_day, seconds_until_next_month
from app.utils.token_utils import (
    affordable_output_tokens,
    compute_cost,
    estimate_tokens,
)
from tests.fakes import BrokenRedis, FakeRedis


async def test_meter_rejects_only_with_recently_confirmed_counts():
    meter = UsageMeter(FakeRedis(), enabled=True)
    user, day = uuid.uuid4(), date(2026, 12, 1)
    kwargs = {
        "messages": 1,
        "tokens": 100,
        "min_tokens": 50,
        "message_limit": 3,
        "token_limit": 1000,
    }
    await meter.adjust(user, day, 10, 0)
    assert (await meter.try_reserve(user, day, **kwargs)).allowed
    await meter.set_from_database(user, day, 3, 0)
    verdict = await meter.try_reserve(user, day, **kwargs)
    assert not verdict.allowed and verdict.limit == "messages"
    await meter.set_from_database(user, day, 0, 980)
    verdict = await meter.try_reserve(user, day, **kwargs)
    assert not verdict.allowed and verdict.limit == "tokens"
    await meter.set_from_database(user, day, 1, 100)
    assert (await meter.try_reserve(user, day, **kwargs)).allowed
    reading = await meter.read(user, day)
    assert (reading.messages, reading.tokens) == (2, 200)


async def test_meter_reservations_are_atomic():
    meter = UsageMeter(FakeRedis(), enabled=True)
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
                message_limit=5,
                token_limit=None,
            )
            for _ in range(20)
        )
    )
    assert sum(v.allowed for v in verdicts) == 5
    assert (await meter.read(user, day)).messages == 5


async def test_meter_is_skipped_when_redis_is_down_or_disabled():
    user, day = uuid.uuid4(), date(2026, 12, 1)
    kwargs = {
        "messages": 1,
        "tokens": 1,
        "min_tokens": 1,
        "message_limit": 0,
        "token_limit": 0,
    }
    assert (
        await UsageMeter(BrokenRedis(), enabled=True).try_reserve(user, day, **kwargs)
        is None
    )
    assert (
        await UsageMeter(FakeRedis(), enabled=False).try_reserve(user, day, **kwargs)
        is None
    )
    await UsageMeter(BrokenRedis(), enabled=True).adjust(user, day, 1, 1)


def _sub(status: SubscriptionStatus, end: datetime | None, auto_renew: bool = False):
    return SubscriptionInfo(
        uuid.uuid4(),
        uuid.uuid4(),
        status,
        end - timedelta(days=30) if end else None,
        end,
        auto_renew,
    )


def test_paid_access_ends_with_the_period():
    now = datetime(2026, 12, 1, tzinfo=UTC)
    free = _sub(SubscriptionStatus.ACTIVE, None)
    assert free.has_access(now) and free.access_ends_at() is None
    ended = _sub(SubscriptionStatus.ACTIVE, now - timedelta(minutes=1))
    assert not ended.has_access(now)
    renewing = _sub(SubscriptionStatus.ACTIVE, now - timedelta(days=1), auto_renew=True)
    assert renewing.has_access(now)
    past_due = _sub(SubscriptionStatus.PAST_DUE, now - timedelta(days=1))
    assert past_due.has_access(now)
    grace_over = _sub(
        SubscriptionStatus.PAST_DUE,
        now - timedelta(days=settings.SUBSCRIPTION_GRACE_DAYS, minutes=1),
    )
    assert not grace_over.has_access(now)
    assert not _sub(SubscriptionStatus.EXPIRED, now + timedelta(days=5)).has_access(now)
    restored = SubscriptionInfo.from_json(renewing.to_json())
    assert restored == renewing


def test_plan_rate_limit_falls_back_to_the_default():
    plan = PlanConfig(
        uuid.uuid4(), "free", "Free", 10, 10_000, None, {"requests_per_minute": "12"}
    )
    assert PlanContext(plan, None).requests_per_minute == 12
    bare = PlanConfig(uuid.uuid4(), "x", "X", None, None, None, {})
    assert (
        PlanContext(bare, None).requests_per_minute
        == settings.RATE_LIMIT_CHAT_PER_MINUTE
    )
    plan_json = PlanConfig(
        uuid.uuid4(),
        "p",
        "P",
        1,
        2,
        3,
        {"rag": "true"},
        frozenset({uuid.uuid4()}),
        Decimal("9.50"),
    )
    assert PlanConfig.from_json(plan_json.to_json()) == plan_json


def test_costs_are_decimal_and_bound_output():
    model = SimpleNamespace(
        input_price_per_million=Decimal(3), output_price_per_million=Decimal(15)
    )
    cost = compute_cost(model, 1000, 2000)
    assert isinstance(cost, Decimal) and cost == Decimal("0.033")
    assert affordable_output_tokens(model, Decimal("0.015")) == 1000
    assert affordable_output_tokens(model, Decimal(-1)) == 0
    free = SimpleNamespace(
        input_price_per_million=Decimal(0), output_price_per_million=Decimal(0)
    )
    assert affordable_output_tokens(free, Decimal(1)) is None


def test_estimates_and_reset_times():
    assert estimate_tokens("") == 0 and estimate_tokens("abcdef") == 3
    now = datetime(2026, 1, 31, 18, 0, tzinfo=UTC)
    assert seconds_until_next_month(now) > 0
    assert 0 < seconds_until_next_day(now) <= 86_400
