"""Usage accounting: records what each LLM call actually used, and reports usage.

Flow for every AI request:
  1. EntitlementService.plan_context()       the plan in effect (cached subscription)
  2. EntitlementService.require_model/feature  FORBIDDEN when the plan doesn't include it
  3. TokenReservationService.reserve()        Redis pre-check, then PostgreSQL decides
                                              (UsageLimitService) and holds the worst case
  4. UsageService.finalize()                  replaces the hold with the actual usage, once
     (or TokenReservationService.release()    when the model produced nothing)
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.models import LLMModel, TokenUsage
from app.models.token_usage import (
    USAGE_EMBEDDING,
    USAGE_QUERY_EMBEDDING,
    USAGE_REPLY,
)
from app.repositories.daily_usage_repository import DailyUsageRepository
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.repositories.token_usage_repository import TokenUsageRepository
from app.repositories.usage_reservation_repository import UsageReservationRepository
from app.schemas.usage_schema import UsageSummary
from app.services.cache_service import CacheService
from app.services.entitlement_service import EntitlementService
from app.services.token_reservation_service import TokenReservationService, UsageMeter
from app.services.usage_limit_service import UsageLimitService
from app.utils.datetime_utils import (
    day_start,
    seconds_until_next_day,
    usage_day,
    utcnow,
)
from app.utils.token_utils import compute_cost

if TYPE_CHECKING:
    from app.services.chat_service import ModelInfo

logger = get_logger(__name__)


def embedding_cost(tokens: int) -> Decimal:
    return Decimal(tokens) * settings.EMBEDDING_PRICE_PER_MILLION / Decimal(1_000_000)


class UsageService:
    def __init__(
        self,
        tokens: TokenUsageRepository,
        daily: DailyUsageRepository,
        reservations: TokenReservationService,
        entitlements: EntitlementService,
    ):
        self.tokens = tokens
        self.daily = daily
        self.reservations = reservations
        self.entitlements = entitlements

    async def finalize(
        self,
        reservation_id: uuid.UUID | None,
        user_id: uuid.UUID,
        model: "LLMModel | ModelInfo",
        input_tokens: int,
        output_tokens: int,
        *,
        conversation_id: uuid.UUID | None = None,
        message_id: uuid.UUID | None = None,
        subscription_id: uuid.UUID | None = None,
        usage_type: str = USAGE_REPLY,
        count_message: bool = True,
    ) -> Decimal | None:
        """Releases the reservation and records what was actually used; caller commits.

        Returns the cost, or None when this message's usage was already recorded (a retried
        save): then nothing is counted twice.
        """
        taken = await self.reservations.take(reservation_id)
        day = taken.usage_date if taken else usage_day(utcnow())
        cost = compute_cost(model, input_tokens, output_tokens)
        recorded = await self.tokens.add_once(
            TokenUsage(
                user_id=user_id,
                conversation_id=conversation_id,
                message_id=message_id,
                model_id=model.id,
                subscription_id=subscription_id,
                usage_type=usage_type,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                total_tokens=input_tokens + output_tokens,
                cost=cost,
            )
        )
        if not recorded:
            logger.warning(
                "duplicate_usage_ignored",
                extra={"message_id": str(message_id), "usage_type": usage_type},
            )
            await self.reservations.settle(user_id, day, taken, 0, 0)
            return None
        messages = 1 if count_message else 0
        await self.daily.increment_daily(
            user_id, day, messages, input_tokens, output_tokens, cost
        )
        await self.reservations.settle(
            user_id, day, taken, messages, input_tokens + output_tokens
        )
        return cost

    async def record_embedding(
        self,
        reservation_id: uuid.UUID | None,
        user_id: uuid.UUID,
        document_id: uuid.UUID | None,
        model_id: str,
        tokens: int,
        idempotency_key: str,
        subscription_id: uuid.UUID | None = None,
    ) -> Decimal | None:
        """Replaces an embedding reservation with the tokens actually embedded (once per
        idempotency_key, e.g. per document processing run); caller commits."""
        await self.reservations.take(reservation_id)
        if tokens <= 0:
            return Decimal(0)
        cost = embedding_cost(tokens)
        recorded = await self.tokens.add_once(
            TokenUsage(
                user_id=user_id,
                document_id=document_id,
                subscription_id=subscription_id,
                usage_type=USAGE_EMBEDDING,
                idempotency_key=idempotency_key,
                input_tokens=tokens,
                output_tokens=0,
                total_tokens=tokens,
                cost=cost,
            )
        )
        if not recorded:
            logger.info(
                "duplicate_embedding_usage_ignored", extra={"key": idempotency_key}
            )
            return None
        logger.info(
            "embedding_usage_recorded",
            extra={
                "document_id": str(document_id),
                "model": model_id,
                "tokens": tokens,
            },
        )
        return cost

    async def record_query_embedding(
        self,
        user_id: uuid.UUID,
        message_id: uuid.UUID | None,
        conversation_id: uuid.UUID | None,
        tokens: int,
        subscription_id: uuid.UUID | None = None,
    ) -> None:
        if tokens <= 0:
            return
        await self.tokens.add_once(
            TokenUsage(
                user_id=user_id,
                conversation_id=conversation_id,
                message_id=message_id,
                subscription_id=subscription_id,
                usage_type=USAGE_QUERY_EMBEDDING,
                input_tokens=tokens,
                output_tokens=0,
                total_tokens=tokens,
                cost=embedding_cost(tokens),
            )
        )

    async def summary(self, user_id: uuid.UUID) -> UsageSummary:
        now = utcnow()
        ctx = await self.entitlements.plan_context(user_id, now)
        daily = await self.daily.get_daily(user_id, usage_day(now))
        start = ctx.period_start(now)
        return UsageSummary(
            plan_code=ctx.plan.code,
            plan_name=ctx.plan.name,
            subscription_ends_at=ctx.subscription.current_period_end
            if ctx.subscription
            else None,
            daily_message_limit=ctx.plan.daily_message_limit,
            messages_today=daily.message_count if daily else 0,
            daily_token_limit=ctx.plan.daily_token_limit,
            tokens_today=(daily.input_tokens + daily.output_tokens) if daily else 0,
            monthly_token_limit=ctx.plan.monthly_token_limit,
            tokens_this_period=await self.daily.tokens_since(user_id, start),
            cost_today=daily.cost if daily else Decimal(0),
            monthly_cost_limit=ctx.plan.monthly_cost_limit,
            cost_this_period=await self.daily.cost_since(user_id, start),
            period_start=start,
            timezone=settings.USAGE_TIMEZONE,
            resets_at=now + timedelta(seconds=seconds_until_next_day(now)),
        )

    async def history(self, user_id: uuid.UUID, start: date):
        return await self.daily.daily_history(user_id, start)

    async def check_daily_totals(self, day: date) -> int:
        """Users whose daily_usage row for `day` disagrees with their token_usage rows
        (logged, not changed: a reply that started before midnight counts on the day it
        started, so a small difference around midnight is expected)."""
        start = day_start(day)
        by_usage = await self.tokens.by_user_between(start, start + timedelta(days=1))
        mismatched = 0
        for row in await self.daily.daily_rows(day):
            replies, tokens, _cost = by_usage.get(row.user_id, (0, 0, Decimal(0)))
            if (row.message_count, row.input_tokens + row.output_tokens) != (
                replies,
                tokens,
            ):
                mismatched += 1
        if mismatched:
            logger.warning(
                "daily_usage_mismatch",
                extra={"day": day.isoformat(), "users": mismatched},
            )
        return mismatched


@dataclass(frozen=True)
class UsageServices:
    entitlements: EntitlementService
    limits: UsageLimitService
    reservations: TokenReservationService
    usage: UsageService


def build_usage_services(
    session: AsyncSession, redis: Redis | None, cache: CacheService | None = None
) -> UsageServices:
    daily = DailyUsageRepository(session)
    held = UsageReservationRepository(session)
    tokens = TokenUsageRepository(session)
    limits = UsageLimitService(daily, held, tokens)
    entitlements = EntitlementService(
        PlanRepository(session), SubscriptionRepository(session), cache, limits
    )
    reservations = TokenReservationService(
        daily, held, limits, UsageMeter(redis) if redis is not None else None
    )
    usage = UsageService(tokens, daily, reservations, entitlements)
    return UsageServices(entitlements, limits, reservations, usage)
