import builtins
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logger import is_sensitive_key, request_id_var
from app.models import AuditLog, Feedback, Notification, Plan, Role, Subscription, User
from app.repositories.conversation_repository import MessageRepository
from app.repositories.misc_repository import (
    APILogRepository,
    AuditLogRepository,
    FeedbackRepository,
    NotificationRepository,
)
from app.repositories.subscription_repository import CURRENT_STATUSES
from app.responses.exceptions import BadRequestException, NotFoundException
from app.schemas.admin_schema import BulkAudience, NotificationSend


class AuditService:
    def __init__(self, audit_logs: AuditLogRepository):
        self.audit_logs = audit_logs

    async def log(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity_type: str,
        entity_id: str | None,
        old_values: dict[str, Any] | None = None,
        new_values: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Records who did what to which resource. Values under sensitive keys
        (passwords, tokens, secrets, keys, card data...) are masked; the request id
        ties the record to the request's logs and api_logs row."""
        await self.audit_logs.add(
            AuditLog(
                user_id=user_id,
                action=action,
                entity_type=entity_type,
                entity_id=entity_id,
                old_values=_masked(old_values),
                new_values=_masked(new_values),
                ip_address=ip_address,
                request_id=request_id_var.get(),
            )
        )


MASK = "[redacted]"


def _audit_sensitive(key: str) -> bool:
    lowered = key.lower()
    if lowered.endswith("tokens") or "token_limit" in lowered:
        return False
    return is_sensitive_key(lowered) or lowered.endswith(("_key", "_hash"))


def mask_values(value: Any) -> Any:
    """Recursively masks values under sensitive keys (passwords, tokens, secrets, keys,
    signatures, card and bank details)."""
    if isinstance(value, dict):
        return {
            k: MASK if isinstance(k, str) and _audit_sensitive(k) else mask_values(v)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [mask_values(v) for v in value]
    return value


def _masked(values: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if values is None else mask_values(values)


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


class LogService:
    """Read-only access to the audit trail and API request logs (they can't be edited
    or deleted through the application; the audit table is also protected by a trigger)."""

    def __init__(self, audit_logs: AuditLogRepository, api_logs: APILogRepository):
        self.audit_logs = audit_logs
        self.api_logs = api_logs

    @staticmethod
    def _check_period(since: datetime | None, until: datetime | None) -> None:
        if since is not None and until is not None and until <= since:
            raise BadRequestException("'until' must be after 'since'")

    async def audit(self, **filters: Any) -> tuple[list[AuditLog], int]:
        self._check_period(filters.get("since"), filters.get("until"))
        return await self.audit_logs.search(**filters)

    async def api(self, **filters: Any):
        self._check_period(filters.get("since"), filters.get("until"))
        return await self.api_logs.search(**filters)


class FeedbackService:
    def __init__(
        self,
        session: AsyncSession,
        feedback: FeedbackRepository,
        messages: MessageRepository,
    ):
        self.session = session
        self.feedback = feedback
        self.messages = messages

    async def rate(
        self, user: User, message_id: uuid.UUID, rating: int, comment: str | None
    ) -> Feedback:
        if await self.messages.get_for_user(message_id, user.id) is None:
            raise NotFoundException("Message not found")
        existing = await self.feedback.get_for_message(user.id, message_id)
        if existing:
            existing.rating, existing.comment = rating, comment
            item = existing
        else:
            item = await self.feedback.add(
                Feedback(
                    user_id=user.id,
                    message_id=message_id,
                    rating=rating,
                    comment=comment,
                )
            )
        await self.session.commit()
        return item
