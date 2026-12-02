import uuid
from datetime import datetime
from decimal import Decimal

import strawberry
from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

import app.graphql.types.billing_type  # noqa: F401 - registers the model enums
from app.schemas.usage_schema import (
    DailyUsageOut,
    Entitlements,
    RemainingLimits,
    UsageSummary,
)
from app.services.stats_service import CacheStats, UsageStats


@sp.type(model=UsageSummary, all_fields=True, name="UsageSummary")
class UsageSummaryType:
    pass


@sp.type(model=DailyUsageOut, all_fields=True, name="DailyUsage")
class DailyUsageType:
    pass


@sp.type(
    model=RemainingLimits,
    all_fields=True,
    name="RemainingLimits",
    description="What's left now (used plus held by replies in progress); null: no limit",
)
class RemainingLimitsType:
    pass


@sp.type(
    model=Entitlements,
    all_fields=True,
    name="Entitlements",
    description="What your plan allows (models, features, limits) and what's left",
)
class EntitlementsType:
    features: JSON


@strawberry.type
class CacheKeyCount:
    group: str
    keys: int


@strawberry.type(name="CacheStats")
class CacheStatsType:
    redis_ok: bool
    latency_ms: float | None
    error: str | None
    used_memory: str | None
    connected_clients: int | None
    keyspace_hits: int | None = strawberry.field(
        description="Server-wide, since Redis started"
    )
    keyspace_misses: int | None
    process_hits: int = strawberry.field(
        description="This API process, since it started"
    )
    process_misses: int
    process_errors: int
    hit_rate: float | None
    keys: list[CacheKeyCount]

    @classmethod
    def build(cls, s: CacheStats) -> CacheStatsType:
        return cls(
            redis_ok=s.redis_ok,
            latency_ms=s.latency_ms,
            error=s.error,
            used_memory=s.used_memory,
            connected_clients=s.connected_clients,
            keyspace_hits=s.keyspace_hits,
            keyspace_misses=s.keyspace_misses,
            process_hits=s.process_hits,
            process_misses=s.process_misses,
            process_errors=s.process_errors,
            hit_rate=s.hit_rate,
            keys=[CacheKeyCount(group=k, keys=v) for k, v in s.keys.items()],
        )


@strawberry.type
class ModelUsageType:
    model: str
    requests: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


@strawberry.type
class UserUsageType:
    user_id: uuid.UUID
    email: str
    messages: int
    tokens: int
    cost: Decimal


@strawberry.type(name="UsageStats")
class UsageStatsType:
    since: datetime
    active_users: int
    messages: int
    input_tokens: int
    output_tokens: int
    cost: Decimal
    average_cost_per_message: Decimal | None
    by_model: list[ModelUsageType]
    top_users: list[UserUsageType]

    @classmethod
    def build(cls, s: UsageStats) -> UsageStatsType:
        t = s.totals
        return cls(
            since=s.since,
            active_users=t.users,
            messages=t.messages,
            input_tokens=t.input_tokens,
            output_tokens=t.output_tokens,
            cost=t.cost,
            average_cost_per_message=s.average_cost_per_message,
            by_model=[
                ModelUsageType(
                    model=m.model,
                    requests=m.requests,
                    input_tokens=m.input_tokens,
                    output_tokens=m.output_tokens,
                    cost=m.cost,
                )
                for m in s.by_model
            ],
            top_users=[
                UserUsageType(
                    user_id=u.user_id,
                    email=u.email,
                    messages=u.messages,
                    tokens=u.tokens,
                    cost=u.cost,
                )
                for u in s.top_users
            ],
        )
