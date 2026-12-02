import uuid

import strawberry

from app.exceptions import messages as msg
from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.common import OperationResult


@strawberry.type
class NotificationMutation:
    @strawberry.mutation(extensions=[authenticated()])
    async def mark_notification_read(
        self, info: GQLInfo, id: uuid.UUID
    ) -> OperationResult:
        user = await info.context.require_user()
        await (await info.context.services()).notifications.mark_read(user, id)
        return OperationResult(success=True, message=msg.NOTIFICATION_READ)

    @strawberry.mutation(extensions=[authenticated()])
    async def mark_notification_unread(
        self, info: GQLInfo, id: uuid.UUID
    ) -> OperationResult:
        user = await info.context.require_user()
        await (await info.context.services()).notifications.mark_unread(user, id)
        return OperationResult(success=True, message="Marked as unread")

    @strawberry.mutation(extensions=[authenticated()])
    async def mark_all_notifications_read(self, info: GQLInfo) -> OperationResult:
        user = await info.context.require_user()
        count = await (await info.context.services()).notifications.mark_read(
            user, None
        )
        return OperationResult(success=True, message=f"Marked {count} as read")
