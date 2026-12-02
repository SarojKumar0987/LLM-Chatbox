import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.billing_types import SubscriptionDetailType
from app.graphql.types.common import Page, check_page, convert, page
from app.graphql.types.usage_type import EntitlementsType


@strawberry.type
class SubscriptionQuery:
    @strawberry.field(
        extensions=[authenticated()],
        description="Your current subscription (the free plan has no end date)",
    )
    async def current_subscription(self, info: GQLInfo) -> SubscriptionDetailType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            SubscriptionDetailType, await services.subscriptions.current(user)
        )

    @strawberry.field(
        extensions=[authenticated()],
        description="A plan change or renewal waiting for payment",
    )
    async def pending_subscription(
        self, info: GQLInfo
    ) -> SubscriptionDetailType | None:
        user = await info.context.require_user()
        services = await info.context.services()
        pending = await services.subscriptions.pending(user)
        return convert(SubscriptionDetailType, pending) if pending else None

    @strawberry.field(
        extensions=[authenticated()],
        description="Every subscription you've had, newest first",
    )
    async def subscriptions(
        self, info: GQLInfo, offset: int = 0, limit: int = 20
    ) -> Page[SubscriptionDetailType]:
        check_page(offset, limit)
        user = await info.context.require_user()
        services = await info.context.services()
        items, total = await services.subscriptions.history(user, offset, limit)
        return page(SubscriptionDetailType, items, total, offset, limit)

    @strawberry.field(
        extensions=[authenticated()],
        description="What your plan allows right now (models, features, limits) and "
        "what's left; paid access ends with the paid period even before expiry runs",
    )
    async def entitlements(self, info: GQLInfo) -> EntitlementsType:
        user = await info.context.require_user()
        services = await info.context.services()
        return EntitlementsType.from_pydantic(
            await services.entitlements.entitlements(user.id)
        )
