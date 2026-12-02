import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.common import Page, check_page, page
from app.graphql.types.notification_type import NotificationType


@strawberry.type
class NotificationQuery:
    @strawberry.field(extensions=[authenticated()])
    async def notifications(
        self, info: GQLInfo, unread_only: bool = False, offset: int = 0, limit: int = 20
    ) -> Page[NotificationType]:
        check_page(offset, limit)
        user = await info.context.require_user()
        items, total = await (await info.context.services()).notifications.list(
            user, unread_only, offset, limit
        )
        return page(NotificationType, items, total, offset, limit)
