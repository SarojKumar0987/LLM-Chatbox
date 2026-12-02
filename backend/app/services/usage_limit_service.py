"""Usage limits: daily messages and tokens, monthly tokens and monthly LLM cost.

check() runs under the user's daily_usage row lock (see TokenReservationService.reserve),
counting used plus held (reservations of replies in progress), and lowers max_tokens to
what every limit leaves, so one reply can't overshoot. remaining() reports what's left.
"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from app.core.config import settings
from app.exceptions.errors import UsageLimitException
from app.models import DailyUsage, LLMModel
from app.models.token_usage import USAGE_EMBEDDING
from app.repositories.daily_usage_repository import DailyUsageRepository
from app.repositories.token_usage_repository import TokenUsageRepository
from app.repositories.usage_reservation_repository import (
    KIND_EMBEDDING,
    Reserved,
    UsageReservationRepository,
)
from app.schemas.usage_schema import RemainingLimits
from app.services.entitlement_service import (
    FEATURE_MONTHLY_EMBEDDING_TOKENS,
    PlanContext,
)
from app.utils.datetime_utils import day_start, seconds_until_next_day, usage_day
from app.utils.token_utils import affordable_output_tokens, compute_cost


class UsageLimitService:
    def __init__(
        self,
        daily: DailyUsageRepository,
        reservations: UsageReservationRepository,
        tokens: TokenUsageRepository | None = None,
    ):
        self.daily = daily
        self.reservations = reservations
        self.tokens = tokens

    async def embedding_tokens_left(
        self, user_id: uuid.UUID, ctx: PlanContext, now: datetime
    ) -> int | None:
        limit = ctx.feature_int(FEATURE_MONTHLY_EMBEDDING_TOKENS, 0)
        if not limit or self.tokens is None:
            return None
        start = ctx.period_start(now)
        used = await self.tokens.tokens_since(
            user_id, USAGE_EMBEDDING, day_start(start)
        )
        held = await self.reservations.reserved(
            user_id, now, since=start, kind=KIND_EMBEDDING
        )
        return max(limit - used - held.tokens, 0)

    async def check_embedding(
        self, user_id: uuid.UUID, ctx: PlanContext, tokens: int, now: datetime
    ) -> None:
        """Raises UsageLimitException when embedding `tokens` would exceed the plan's
        monthly_embedding_tokens. Callers hold the user's usage lock."""
        left = await self.embedding_tokens_left(user_id, ctx, now)
        if left is not None and tokens > left:
            raise UsageLimitException(
                "Monthly document embedding limit reached",
                ctx.period_reset_seconds(now),
                {
                    "limit": ctx.feature_int(FEATURE_MONTHLY_EMBEDDING_TOKENS),
                    "needed": tokens,
                    "left": left,
                    "period": "billing_period",
                },
            )

    async def check(
        self,
        user_id: uuid.UUID,
        ctx: PlanContext,
        today: DailyUsage,
        held_today: Reserved,
        input_tokens: int,
        max_tokens: int,
        model: LLMModel | None,
        messages: int,
        now: datetime,
    ) -> tuple[int, Decimal]:
        """(max_tokens clamped to every limit, worst-case cost) or UsageLimitException
        (RATE_LIMITED, reason USAGE_LIMIT_EXCEEDED, retryAfter until the limit resets)."""
        plan = ctx.plan
        if plan.daily_message_limit is not None:
            used = today.message_count + held_today.messages
            if used + messages > plan.daily_message_limit:
                raise UsageLimitException(
                    "Daily message limit reached",
                    seconds_until_next_day(now),
                    {
                        "limit": plan.daily_message_limit,
                        "used": today.message_count,
                        "period": "day",
                    },
                )

        remaining: int | None = None
        retry_after = 0
        details: dict[str, Any] = {}
        if plan.daily_token_limit is not None:
            used = today.input_tokens + today.output_tokens + held_today.tokens
            remaining = plan.daily_token_limit - used
            retry_after = seconds_until_next_day(now)
            details = {
                "limit": plan.daily_token_limit,
                "used": today.input_tokens + today.output_tokens,
                "period": "day",
            }
        start = ctx.period_start(now)
        if plan.monthly_token_limit is not None:
            used = (
                await self.daily.tokens_since(user_id, start)
                + (await self.reservations.reserved(user_id, now, since=start)).tokens
            )
            left = plan.monthly_token_limit - used
            if remaining is None or left < remaining:
                remaining, retry_after = left, ctx.period_reset_seconds(now)
                details = {
                    "limit": plan.monthly_token_limit,
                    "used": used,
                    "period": "billing_period",
                }

        if remaining is not None:
            if remaining - input_tokens < settings.USAGE_MIN_OUTPUT_TOKENS:
                raise UsageLimitException("Token limit reached", retry_after, details)
            max_tokens = min(max_tokens, remaining - input_tokens)

        if model is None:
            return max_tokens, Decimal(0)
        if plan.monthly_cost_limit is not None:
            spent = (
                await self.daily.cost_since(user_id, start)
                + (await self.reservations.reserved(user_id, now, since=start)).cost
            )
            budget = (
                plan.monthly_cost_limit - spent - compute_cost(model, input_tokens, 0)
            )
            affordable = affordable_output_tokens(model, budget)
            if budget <= 0 or (
                affordable is not None and affordable < settings.USAGE_MIN_OUTPUT_TOKENS
            ):
                raise UsageLimitException(
                    "Monthly cost limit reached",
                    ctx.period_reset_seconds(now),
                    {
                        "limit": str(plan.monthly_cost_limit),
                        "used": str(spent.quantize(Decimal("0.01"))),
                        "period": "billing_period",
                    },
                )
            if affordable is not None:
                max_tokens = min(max_tokens, affordable)
        return max_tokens, compute_cost(model, input_tokens, max_tokens)

    async def remaining(
        self, user_id: uuid.UUID, ctx: PlanContext, now: datetime
    ) -> RemainingLimits:
        plan = ctx.plan
        today = usage_day(now)
        start = ctx.period_start(now)
        daily = await self.daily.get_daily(user_id, today)
        held_today = await self.reservations.reserved(user_id, now, since=today)
        held_period = await self.reservations.reserved(user_id, now, since=start)
        used_messages = (daily.message_count if daily else 0) + held_today.messages
        used_tokens = (
            (daily.input_tokens + daily.output_tokens) if daily else 0
        ) + held_today.tokens

        def left(limit: int | None, used: int) -> int | None:
            return None if limit is None else max(limit - used, 0)

        period_tokens = (
            await self.daily.tokens_since(user_id, start) + held_period.tokens
        )
        cost_left = None
        if plan.monthly_cost_limit is not None:
            spent = await self.daily.cost_since(user_id, start) + held_period.cost
            cost_left = max(plan.monthly_cost_limit - spent, Decimal(0)).quantize(
                Decimal("0.01")
            )
        return RemainingLimits(
            messages_left_today=left(plan.daily_message_limit, used_messages),
            tokens_left_today=left(plan.daily_token_limit, used_tokens),
            tokens_left_this_period=left(plan.monthly_token_limit, period_tokens),
            cost_left_this_period=cost_left,
            requests_per_minute=ctx.requests_per_minute,
            resets_at=now + timedelta(seconds=seconds_until_next_day(now)),
            period_resets_at=now + timedelta(seconds=ctx.period_reset_seconds(now)),
        )
