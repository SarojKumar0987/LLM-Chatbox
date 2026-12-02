"""Administration types: LLM providers and models, the dashboard, subscriptions,
notifications, and audit / API logs. Nested users are loaded through DataLoaders."""

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

import strawberry
from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

from app.graphql.context import GQLInfo
from app.graphql.types.billing_types import _remaining_days
from app.graphql.types.common import convert
from app.graphql.types.usage_type import CacheStatsType
from app.graphql.types.user_types import UserType
from app.models.enums import SubscriptionStatus
from app.schemas.admin_schema import (
    AdminLLMModelOut,
    AdminNotificationOut,
    AdminSubscriptionOut,
    ApiLogOut,
    ApiStats,
    AuditLogOut,
    ChatCounts,
    DashboardStats,
    LLMProviderOut,
    PlanCount,
    ProviderUsage,
    Revenue,
    SubscriptionCounts,
    TokenTotals,
    UserCounts,
)


async def _user(info: GQLInfo, user_id: Any) -> UserType | None:
    if user_id is None:
        return None
    user = await info.context.loaders.user.load(user_id)
    return convert(UserType, user) if user else None


@sp.type(
    model=LLMProviderOut,
    all_fields=True,
    name="LLMProvider",
    description="An LLM provider. API keys are never exposed; `configured` tells "
    "whether the server has one.",
)
class LLMProviderType:
    pass


@sp.type(model=AdminLLMModelOut, all_fields=True, name="AdminLLMModel")
class AdminLLMModelType:
    settings: JSON | None


@sp.type(model=UserCounts, all_fields=True, name="DashboardUsers")
class UserCountsType:
    pass


@sp.type(model=PlanCount, all_fields=True, name="PlanCount")
class PlanCountType:
    pass


@sp.type(model=SubscriptionCounts, all_fields=True, name="DashboardSubscriptions")
class SubscriptionCountsType:
    pass


@sp.type(model=Revenue, all_fields=True, name="Revenue")
class RevenueType:
    pass


@sp.type(model=ChatCounts, all_fields=True, name="DashboardChat")
class ChatCountsType:
    pass


@sp.type(model=TokenTotals, all_fields=True, name="DashboardUsage")
class TokenTotalsType:
    pass


@sp.type(model=ProviderUsage, all_fields=True, name="ProviderUsage")
class ProviderUsageType:
    pass


@sp.type(model=ApiStats, all_fields=True, name="ApiStats")
class ApiStatsType:
    pass


@sp.type(model=DashboardStats, all_fields=True, name="Dashboard")
class DashboardType:
    @strawberry.field(description="Redis health and hit rates (live, not cached)")
    async def cache(self, info: GQLInfo) -> CacheStatsType:
        services = await info.context.services()
        return CacheStatsType.build(await services.stats.cache_stats())


@sp.type(model=AdminSubscriptionOut, all_fields=True, name="AdminSubscription")
class AdminSubscriptionType:
    plan_snapshot: JSON | None
    if TYPE_CHECKING:
        status: SubscriptionStatus
        current_period_end: datetime | None
        user_id: uuid.UUID

    @strawberry.field(description="True for the free plan (no end date)")
    def is_unlimited(self) -> bool:
        return (
            self.status == SubscriptionStatus.ACTIVE and self.current_period_end is None
        )

    @strawberry.field(
        description="Whole days of validity left; null when unlimited or ended"
    )
    def remaining_days(self) -> int | None:
        return _remaining_days(self.status, self.current_period_end)

    @strawberry.field
    async def user(self, info: GQLInfo) -> UserType | None:
        return await _user(info, self.user_id)


@sp.type(model=AdminNotificationOut, all_fields=True, name="AdminNotification")
class AdminNotificationType:
    data: JSON | None
    if TYPE_CHECKING:
        user_id: uuid.UUID

    @strawberry.field
    async def user(self, info: GQLInfo) -> UserType | None:
        return await _user(info, self.user_id)


@strawberry.type
class BulkNotificationResult:
    idempotency_key: str = strawberry.field(
        description="Send again with this key to retry without duplicates"
    )
    created: int


@sp.type(
    model=AuditLogOut,
    all_fields=True,
    name="AuditLog",
    description="Who did what to which resource. Sensitive values are masked.",
)
class AuditLogType:
    old_values: JSON | None
    new_values: JSON | None
    if TYPE_CHECKING:
        user_id: uuid.UUID | None

    @strawberry.field(description="The user who performed the action")
    async def actor(self, info: GQLInfo) -> UserType | None:
        return await _user(info, self.user_id)


@sp.type(model=ApiLogOut, all_fields=True, name="ApiLog")
class ApiLogType:
    if TYPE_CHECKING:
        user_id: uuid.UUID | None

    @strawberry.field
    async def user(self, info: GQLInfo) -> UserType | None:
        return await _user(info, self.user_id)
