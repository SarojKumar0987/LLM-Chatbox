import builtins
import uuid
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.errors import BadRequestException, NotFoundException
from app.models import Notification, Plan, Role, Subscription, User
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.subscription_repository import CURRENT_STATUSES
from app.schemas.admin_schema import BulkAudience, NotificationSend
from app.services.audit_service import AuditService


class NotificationService:
    def __init__(
        self,
        session: AsyncSession,
        notifications: NotificationRepository,
        audit: AuditService | None = None,
    ):
        self.session = session
        self.notifications = notifications
        self.audit = audit or AuditService(AuditLogRepository(session))

    async def notify(
        self,
        user_id: uuid.UUID,
        type: str,
        title: str,
        body: str | None = None,
        data: dict | None = None,
    ) -> Notification:
        return await self.notifications.add(
            Notification(user_id=user_id, type=type, title=title, body=body, data=data)
        )

    async def notify_once(
        self,
        dedupe_key: str,
        user_id: uuid.UUID,
        type: str,
        title: str,
        body: str | None = None,
        data: dict | None = None,
    ) -> bool:
        return await self.notifications.add_once(
            {
                "user_id": user_id,
                "type": type,
                "title": title,
                "body": body,
                "data": data,
                "dedupe_key": dedupe_key,
            }
        )

    async def list(self, user: User, unread_only: bool, offset: int, limit: int):
        return await self.notifications.list_for_user(
            user.id, unread_only, offset, limit
        )

    async def mark_read(self, user: User, notification_id: uuid.UUID | None) -> int:
        count = await self.notifications.mark_read(user.id, notification_id)
        await self.session.commit()
        return count

    async def mark_unread(self, user: User, notification_id: uuid.UUID) -> int:
        count = await self.notifications.mark_unread(user.id, notification_id)
        if not count:
            raise NotFoundException("Notification not found")
        await self.session.commit()
        return count

    async def admin_list(
        self, **filters: Any
    ) -> tuple[builtins.list[Notification], int]:
        return await self.notifications.admin_search(**filters)

    async def send(
        self, actor: User, user_id: uuid.UUID, data: NotificationSend
    ) -> Notification:
        if await self.session.get(User, user_id) is None:
            raise NotFoundException("User not found")
        notification = await self.notify(
            user_id, data.type, data.title, data.body, data.data
        )
        await self.audit.log(
            actor.id,
            "send_notification",
            "notification",
            str(notification.id),
            None,
            {"user_id": str(user_id), "type": data.type, "title": data.title},
        )
        await self.session.commit()
        return notification

    async def send_bulk(
        self,
        actor: User,
        audience: BulkAudience,
        data: NotificationSend,
        idempotency_key: str | None,
    ) -> tuple[str, int]:
        """Sends to every active user matching the audience, in one INSERT ... SELECT.
        Repeating the idempotency key never notifies anyone twice (and reaches users who
        joined the audience since). Returns (key, notifications created)."""
        key = idempotency_key or uuid.uuid4().hex
        recipients = select(User.id).where(User.is_active.is_(True))
        if audience.verified_only:
            recipients = recipients.where(User.is_verified.is_(True))
        if audience.role:
            recipients = recipients.where(User.role.has(Role.name == audience.role))
        if audience.plan_code:
            recipients = recipients.where(
                exists().where(
                    Subscription.user_id == User.id,
                    Subscription.status.in_(CURRENT_STATUSES),
                    Subscription.plan.has(Plan.code == audience.plan_code),
                )
            )
        if audience.user_ids is not None:
            if not audience.user_ids:
                raise BadRequestException("userIds is empty")
            recipients = recipients.where(User.id.in_(set(audience.user_ids)))
        created = await self.notifications.add_for_users(
            recipients,
            type=data.type,
            title=data.title,
            body=data.body,
            data=data.data,
            dedupe_prefix=f"bulk:{key}:",
        )
        await self.audit.log(
            actor.id,
            "send_bulk_notification",
            "notification",
            key,
            None,
            {
                "audience": audience.model_dump(mode="json", exclude_none=True),
                "type": data.type,
                "title": data.title,
                "created": created,
            },
        )
        await self.session.commit()
        return key, created
