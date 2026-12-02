"""Token reservations: before calling a model, hold its worst-case usage; afterwards, replace
the hold with what was actually used (UsageService.finalize) or drop it (release).

Two layers:
- UsageMeter (Redis): per user and usage day, messages and tokens (used + held). One Lua
  script checks the daily limits and adds this request atomically, so concurrent requests
  see each other immediately. It only refuses when its numbers were confirmed by PostgreSQL
  within TRUST_SECONDS; older counters might include holds PostgreSQL has since expired,
  so the request goes on to the authoritative check instead of being refused wrongly.
- PostgreSQL (authoritative): under the user's daily_usage row lock, UsageLimitService
  checks every limit and a usage_reservations row holds the usage. The Redis counters are
  then overwritten with PostgreSQL's numbers.

Redis is an optimisation only: when it's down or disabled the meter is skipped and
PostgreSQL enforces the limits alone (never fail-open). usage.reconcile rewrites the
counters from PostgreSQL every few minutes.
"""

import time
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import settings
from app.core.logger import get_logger
from app.models import LLMModel, UsageReservation
from app.repositories.daily_usage_repository import DailyUsageRepository
from app.repositories.usage_reservation_repository import (
    KIND_CHAT,
    KIND_EMBEDDING,
    Reserved,
    UsageReservationRepository,
)
from app.responses.exceptions import UsageLimitException
from app.services.entitlement_service import PlanContext
from app.services.usage_limit_service import UsageLimitService
from app.utils.datetime_utils import seconds_until_next_day, usage_day, utcnow
from app.utils.redis_utils import redis_key, to_int

logger = get_logger(__name__)

METER_TTL_SECONDS = 2 * 24 * 3600
TRUST_SECONDS = 60

TRY_RESERVE = """
local m = tonumber(redis.call('HGET', KEYS[1], 'messages') or '0')
local t = tonumber(redis.call('HGET', KEYS[1], 'tokens') or '0')
local synced = tonumber(redis.call('HGET', KEYS[1], 'synced') or '0')
local trusted = (tonumber(ARGV[6]) - synced) <= tonumber(ARGV[7])
local dm, dt = tonumber(ARGV[1]), tonumber(ARGV[2])
local mlimit, tlimit, need = tonumber(ARGV[3]), tonumber(ARGV[4]), tonumber(ARGV[5])
if trusted and mlimit >= 0 and m + dm > mlimit then return {0, 'messages', m, t} end
if trusted and tlimit >= 0 and t + need > tlimit then return {0, 'tokens', m, t} end
redis.call('HINCRBY', KEYS[1], 'messages', dm)
redis.call('HINCRBY', KEYS[1], 'tokens', dt)
redis.call('EXPIRE', KEYS[1], tonumber(ARGV[8]))
return {1, 'ok', m + dm, t + dt}
"""


@dataclass(frozen=True)
class MeterReading:
    messages: int
    tokens: int
    synced_at: float


@dataclass(frozen=True)
class MeterVerdict:
    allowed: bool
    limit: str | None = None


@dataclass(frozen=True)
class Reservation:
    id: uuid.UUID
    usage_date: date
    max_tokens: int
    subscription_id: uuid.UUID | None = None


@dataclass(frozen=True)
class MeterReconciliation:
    users: int
    changed: int


class UsageMeter:
    def __init__(self, redis: Redis, *, enabled: bool | None = None):
        self.redis = redis
        self.enabled = settings.USAGE_REDIS_METER if enabled is None else enabled

    @staticmethod
    def key(user_id: uuid.UUID, day: date) -> str:
        return redis_key("usage", user_id, day.isoformat())

    def _unavailable(self, action: str, exc: Exception) -> None:
        logger.warning(
            "usage_meter_unavailable",
            extra={"action": action, "error": type(exc).__name__},
        )

    async def try_reserve(
        self,
        user_id: uuid.UUID,
        day: date,
        *,
        messages: int,
        tokens: int,
        min_tokens: int,
        message_limit: int | None,
        token_limit: int | None,
    ) -> MeterVerdict | None:
        if not self.enabled:
            return None
        try:
            result = await self.redis.eval(
                TRY_RESERVE,
                1,
                self.key(user_id, day),
                messages,
                tokens,
                -1 if message_limit is None else message_limit,
                -1 if token_limit is None else token_limit,
                min_tokens,
                int(time.time()),
                TRUST_SECONDS,
                METER_TTL_SECONDS,
            )
        except RedisError as exc:
            self._unavailable("try_reserve", exc)
            return None
        if to_int(result[0]):
            return MeterVerdict(True)
        return MeterVerdict(False, str(result[1]))

    async def set_from_database(
        self, user_id: uuid.UUID, day: date, messages: int, tokens: int
    ) -> None:
        if not self.enabled:
            return
        key = self.key(user_id, day)
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.hset(
                    key,
                    mapping={
                        "messages": messages,
                        "tokens": tokens,
                        "synced": int(time.time()),
                    },
                )
                pipe.expire(key, METER_TTL_SECONDS)
                await pipe.execute()
        except RedisError as exc:
            self._unavailable("set", exc)

    async def adjust(
        self, user_id: uuid.UUID, day: date, messages: int, tokens: int
    ) -> None:
        if not self.enabled or (messages == 0 and tokens == 0):
            return
        key = self.key(user_id, day)
        try:
            async with self.redis.pipeline(transaction=True) as pipe:
                pipe.hincrby(key, "messages", messages)
                pipe.hincrby(key, "tokens", tokens)
                pipe.expire(key, METER_TTL_SECONDS)
                await pipe.execute()
        except RedisError as exc:
            self._unavailable("adjust", exc)

    async def read(self, user_id: uuid.UUID, day: date) -> MeterReading | None:
        try:
            data = await self.redis.hgetall(self.key(user_id, day))
        except RedisError as exc:
            self._unavailable("read", exc)
            return None
        if not data:
            return None
        return MeterReading(
            to_int(data.get("messages")),
            to_int(data.get("tokens")),
            float(data.get("synced", 0)),
        )


class TokenReservationService:
    def __init__(
        self,
        daily: DailyUsageRepository,
        reservations: UsageReservationRepository,
        limits: UsageLimitService,
        meter: UsageMeter | None = None,
    ):
        self.daily = daily
        self.reservations = reservations
        self.limits = limits
        self.meter = meter

    async def reserve(
        self,
        user_id: uuid.UUID,
        ctx: PlanContext,
        input_tokens: int,
        max_tokens: int,
        *,
        model: LLMModel | None = None,
        messages: int = 1,
        now: datetime | None = None,
    ) -> Reservation:
        """Checks every limit and holds input_tokens + max_tokens; caller commits.

        max_tokens is lowered to what the limits leave, so one reply can't overshoot them.
        Raises UsageLimitException (RATE_LIMITED, retryAfter) when a limit is used up.
        """
        now = now or utcnow()
        today = usage_day(now)
        plan = ctx.plan
        held_in_redis = 0
        if self.meter is not None:
            verdict = await self.meter.try_reserve(
                user_id,
                today,
                messages=messages,
                tokens=input_tokens + max_tokens,
                min_tokens=input_tokens + settings.USAGE_MIN_OUTPUT_TOKENS,
                message_limit=plan.daily_message_limit,
                token_limit=plan.daily_token_limit,
            )
            if verdict is not None and not verdict.allowed:
                by_messages = verdict.limit == "messages"
                raise UsageLimitException(
                    "Daily message limit reached"
                    if by_messages
                    else "Token limit reached",
                    seconds_until_next_day(now),
                    {
                        "limit": plan.daily_message_limit
                        if by_messages
                        else plan.daily_token_limit,
                        "period": "day",
                    },
                )
            if verdict is not None:
                held_in_redis = input_tokens + max_tokens
        try:
            return await self._reserve_in_database(
                user_id, ctx, input_tokens, max_tokens, model, messages, now, today
            )
        except Exception:
            if self.meter is not None and held_in_redis:
                await self.meter.adjust(user_id, today, -messages, -held_in_redis)
            raise

    async def _reserve_in_database(
        self,
        user_id: uuid.UUID,
        ctx: PlanContext,
        input_tokens: int,
        max_tokens: int,
        model: LLMModel | None,
        messages: int,
        now: datetime,
        today: date,
    ) -> Reservation:
        daily = await self.daily.lock_daily(user_id, today)
        held_today = await self.reservations.reserved(user_id, now, since=today)
        base_messages = daily.message_count + held_today.messages
        base_tokens = daily.input_tokens + daily.output_tokens + held_today.tokens

        async def sync_meter(extra_messages: int = 0, extra_tokens: int = 0) -> None:
            if self.meter is not None:
                await self.meter.set_from_database(
                    user_id,
                    today,
                    base_messages + extra_messages,
                    base_tokens + extra_tokens,
                )

        try:
            max_tokens, cost = await self.limits.check(
                user_id,
                ctx,
                daily,
                held_today,
                input_tokens,
                max_tokens,
                model,
                messages,
                now,
            )
        except UsageLimitException:
            await sync_meter()
            raise

        reservation = await self.reservations.add(
            UsageReservation(
                user_id=user_id,
                usage_date=today,
                message_count=messages,
                tokens=input_tokens + max_tokens,
                cost=cost,
                expires_at=now
                + timedelta(seconds=settings.USAGE_RESERVATION_TTL_SECONDS),
            )
        )
        await sync_meter(messages, input_tokens + max_tokens)
        return Reservation(
            reservation.id,
            today,
            max_tokens,
            ctx.subscription.id if ctx.subscription else None,
        )

    async def reserve_embedding(
        self,
        user_id: uuid.UUID,
        ctx: PlanContext,
        tokens: int,
        now: datetime | None = None,
    ) -> Reservation:
        """Holds `tokens` of the plan's embedding budget (serialized per user, under the
        same lock as chat reservations); caller commits. UsageLimitException when over."""
        now = now or utcnow()
        today = usage_day(now)
        await self.daily.lock_daily(user_id, today)
        await self.limits.check_embedding(user_id, ctx, tokens, now)
        reservation = await self.reservations.add(
            UsageReservation(
                user_id=user_id,
                usage_date=today,
                kind=KIND_EMBEDDING,
                message_count=0,
                tokens=tokens,
                expires_at=now + timedelta(hours=2),
            )
        )
        return Reservation(
            reservation.id,
            today,
            tokens,
            ctx.subscription.id if ctx.subscription else None,
        )

    async def take(self, reservation_id: uuid.UUID | None) -> UsageReservation | None:
        if reservation_id is None:
            return None
        return await self.reservations.release(reservation_id)

    async def settle(
        self,
        user_id: uuid.UUID,
        day: date,
        taken: UsageReservation | None,
        messages: int,
        tokens: int,
    ) -> None:
        if self.meter is None or (taken is not None and taken.kind != KIND_CHAT):
            return
        held_messages = taken.message_count if taken else 0
        held_tokens = taken.tokens if taken else 0
        await self.meter.adjust(
            user_id, day, messages - held_messages, tokens - held_tokens
        )

    async def release(self, reservation_id: uuid.UUID) -> None:
        taken = await self.take(reservation_id)
        if taken is not None and taken.kind == KIND_CHAT:
            await self.settle(taken.user_id, taken.usage_date, taken, 0, 0)

    async def reconcile_meters(
        self, now: datetime | None = None
    ) -> MeterReconciliation:
        """Rewrites today's Redis counters from PostgreSQL (used + unexpired reservations):
        drops what crashed workers or expired reservations left behind."""
        if self.meter is None:
            return MeterReconciliation(0, 0)
        now = now or utcnow()
        today = usage_day(now)
        held = await self.reservations.reserved_by_user(today, now)
        rows = await self.daily.daily_rows(today)
        changed = 0
        for row in rows:
            h = held.get(row.user_id, Reserved(0, 0))
            messages = row.message_count + h.messages
            tokens = row.input_tokens + row.output_tokens + h.tokens
            current = await self.meter.read(row.user_id, today)
            if current is None or (current.messages, current.tokens) != (
                messages,
                tokens,
            ):
                changed += 1
            await self.meter.set_from_database(row.user_id, today, messages, tokens)
        return MeterReconciliation(len(rows), changed)
