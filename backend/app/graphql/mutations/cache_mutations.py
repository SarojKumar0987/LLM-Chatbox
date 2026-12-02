from enum import Enum

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import requires


@strawberry.enum
class CacheNamespace(Enum):
    PLANS = "PLANS"
    MODELS = "MODELS"
    PERMISSIONS = "PERMISSIONS"
    SUBSCRIPTIONS = "SUBSCRIPTIONS"
    DASHBOARD = "DASHBOARD"
    ALL = "ALL"


@strawberry.type
class CacheMutation:
    @strawberry.mutation(
        extensions=[requires("cache:manage")],
        description="Drop cached data (reloaded from the database on next use). Rate-limit "
        "windows and usage counters are never cleared. Returns the number of keys deleted.",
    )
    async def clear_cache(self, info: GQLInfo, namespace: CacheNamespace) -> int:
        services = await info.context.services()
        return await services.stats.clear_cache(namespace.value)
