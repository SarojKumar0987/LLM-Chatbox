from datetime import timedelta

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated, requires
from app.graphql.types.common import convert, convert_all
from app.graphql.types.usage_type import (
    CacheStatsType,
    DailyUsageType,
    RemainingLimitsType,
    UsageStatsType,
    UsageSummaryType,
)
from app.responses.exceptions import ValidationException
from app.utils.datetime_utils import usage_day, utcnow


def check_range(name: str, value: int, low: int, high: int) -> None:
    if not low <= value <= high:
        raise ValidationException(
            f"Invalid {name}",
            [
                {
                    "field": name,
                    "message": f"Must be between {low} and {high}",
                    "type": "value_error",
                }
            ],
        )


@strawberry.type
class UsageQuery:
    @strawberry.field(
        extensions=[authenticated()],
        description="Today's usage (and this period's) against your plan's limits",
    )
    async def usage(self, info: GQLInfo) -> UsageSummaryType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(UsageSummaryType, await services.usage.summary(user.id))

    @strawberry.field(
        extensions=[authenticated()], description="Daily usage, oldest first"
    )
    async def usage_history(
        self, info: GQLInfo, days: int = 30
    ) -> list[DailyUsageType]:
        check_range("days", days, 1, 366)
        user = await info.context.require_user()
        services = await info.context.services()
        start = usage_day(utcnow()) - timedelta(days=days - 1)
        return convert_all(DailyUsageType, await services.usage.history(user.id, start))

    @strawberry.field(
        extensions=[authenticated()],
        description="Messages, tokens and cost left today and this billing period",
    )
    async def remaining_limits(self, info: GQLInfo) -> RemainingLimitsType:
        user = await info.context.require_user()
        services = await info.context.services()
        now = utcnow()
        ctx = await services.entitlements.plan_context(user.id, now)
        return RemainingLimitsType.from_pydantic(
            await services.usage_limits.remaining(user.id, ctx, now)
        )

    @strawberry.field(
        extensions=[requires("cache:manage")],
        description="Redis health, cache hit rates and key counts",
    )
    async def cache_stats(self, info: GQLInfo) -> CacheStatsType:
        services = await info.context.services()
        return CacheStatsType.build(await services.stats.cache_stats())

    @strawberry.field(
        extensions=[requires("usage:read")],
        description="Messages, tokens and LLM cost across all users",
    )
    async def usage_stats(
        self, info: GQLInfo, days: int = 30, top: int = 10
    ) -> UsageStatsType:
        check_range("days", days, 1, 366)
        check_range("top", top, 1, 100)
        services = await info.context.services()
        return UsageStatsType.build(await services.stats.usage_stats(days, top))
