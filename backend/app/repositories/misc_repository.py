import typing
import uuid
from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CursorResult,
    Select,
    String,
    cast,
    delete,
    func,
    literal,
    null,
    or_,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.sql import ColumnElement

from app.models import APILog, AuditLog, Feedback, Notification
from app.repositories.base_repository import BaseRepository, like_pattern
from app.responses import messages as msg
from app.responses.exceptions import ForbiddenException


def _period(
    column: Any, since: datetime | None, until: datetime | None
) -> list[ColumnElement[bool]]:
    conditions = []
    if since is not None:
        conditions.append(column >= since)
    if until is not None:
        conditions.append(column < until)
    return conditions


class NotificationRepository(BaseRepository[Notification]):
    model = Notification

    async def list_for_user(
        self, user_id: uuid.UUID, unread_only: bool, offset: int, limit: int
    ) -> tuple[list[Notification], int]:
        conditions = [Notification.user_id == user_id]
        if unread_only:
            conditions.append(Notification.read_at.is_(None))
        items = await self.list(
            *conditions,
            order_by=(Notification.created_at.desc(),),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def created_since(
        self,
        user_id: uuid.UUID,
        since: datetime,
        exclude: Collection[uuid.UUID],
        limit: int,
    ) -> list[Notification]:
        """A user's notifications created at or after `since`, oldest first, minus `exclude`
        (the notificationReceived subscription's already-delivered ids)."""
        conditions = [Notification.user_id == user_id, Notification.created_at >= since]
        if exclude:
            conditions.append(Notification.id.notin_(list(exclude)))
        return await self.list(
            *conditions,
            order_by=(Notification.created_at.asc(), Notification.id.asc()),
            offset=0,
            limit=limit,
        )

    async def admin_search(
        self,
        *,
        user_id: uuid.UUID | None,
        type: str | None,
        unread_only: bool,
        search: str | None,
        since: datetime | None,
        until: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Notification], int]:
        conditions = _period(Notification.created_at, since, until)
        if user_id is not None:
            conditions.append(Notification.user_id == user_id)
        if type:
            conditions.append(Notification.type == type)
        if unread_only:
            conditions.append(Notification.read_at.is_(None))
        if search:
            pattern = like_pattern(search)
            conditions.append(
                or_(
                    Notification.title.ilike(pattern, escape="\\"),
                    Notification.body.ilike(pattern, escape="\\"),
                )
            )
        items = await self.list(
            *conditions,
            order_by=(Notification.created_at.desc(), Notification.id),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def add_for_users(
        self,
        recipients: Select[uuid.UUID],
        *,
        type: str,
        title: str,
        body: str | None,
        data: dict[str, Any] | None,
        dedupe_prefix: str,
    ) -> int:
        """One INSERT ... SELECT for every recipient; the dedupe key (prefix + user id)
        makes a repeated send a no-op. Returns the number of notifications created."""
        rows = recipients.subquery()
        source = select(
            func.gen_random_uuid(),
            rows.c[0],
            literal(type),
            literal(title),
            literal(body) if body is not None else null(),
            literal(data, JSONB) if data is not None else null(),
            literal(dedupe_prefix) + cast(rows.c[0], String),
        )
        stmt = (
            insert(Notification)
            .from_select(
                ["id", "user_id", "type", "title", "body", "data", "dedupe_key"], source
            )
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
        )
        return (
            typing.cast("CursorResult[Any]", await self.session.execute(stmt)).rowcount
            or 0
        )

    async def add_once(self, values: dict) -> bool:
        stmt = (
            insert(Notification)
            .values(**values)
            .on_conflict_do_nothing(index_elements=["dedupe_key"])
            .returning(Notification.id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def mark_read(
        self, user_id: uuid.UUID, notification_id: uuid.UUID | None = None
    ) -> int:
        stmt = (
            update(Notification)
            .where(Notification.user_id == user_id, Notification.read_at.is_(None))
            .values(read_at=datetime.now(UTC))
        )
        if notification_id is not None:
            stmt = stmt.where(Notification.id == notification_id)
        result = await self.session.execute(stmt)
        return typing.cast("CursorResult[Any]", result).rowcount

    async def mark_unread(self, user_id: uuid.UUID, notification_id: uuid.UUID) -> int:
        result = await self.session.execute(
            update(Notification)
            .where(Notification.user_id == user_id, Notification.id == notification_id)
            .values(read_at=None)
        )
        return typing.cast("CursorResult[Any]", result).rowcount or 0

    async def delete_read_before(self, before: datetime) -> int:
        result = await self.session.execute(
            delete(Notification).where(
                Notification.read_at.is_not(None), Notification.read_at < before
            )
        )
        return typing.cast("CursorResult[Any]", result).rowcount or 0


class FeedbackRepository(BaseRepository[Feedback]):
    model = Feedback

    async def get_for_message(
        self, user_id: uuid.UUID, message_id: uuid.UUID
    ) -> Feedback | None:
        return await self.get_by(
            Feedback.user_id == user_id, Feedback.message_id == message_id
        )


class AuditLogRepository(BaseRepository[AuditLog]):
    model = AuditLog

    async def search(
        self,
        *,
        user_id: uuid.UUID | None,
        action: str | None,
        entity_type: str | None,
        entity_id: str | None,
        request_id: str | None,
        search: str | None,
        since: datetime | None,
        until: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[AuditLog], int]:
        conditions = _period(AuditLog.created_at, since, until)
        for column, value in (
            (AuditLog.user_id, user_id),
            (AuditLog.action, action),
            (AuditLog.entity_type, entity_type),
            (AuditLog.entity_id, entity_id),
            (AuditLog.request_id, request_id),
        ):
            if value is not None:
                conditions.append(column == value)
        if search:
            pattern = like_pattern(search)
            conditions.append(
                or_(
                    AuditLog.action.ilike(pattern, escape="\\"),
                    AuditLog.entity_type.ilike(pattern, escape="\\"),
                    AuditLog.entity_id.ilike(pattern, escape="\\"),
                )
            )
        items = await self.list(
            *conditions,
            order_by=(AuditLog.created_at.desc(), AuditLog.id),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def update(self, obj: AuditLog, values: dict[str, Any]) -> AuditLog:
        raise ForbiddenException(msg.AUDIT_LOG_IMMUTABLE)

    async def delete(self, obj: AuditLog) -> None:
        raise ForbiddenException(msg.AUDIT_LOG_IMMUTABLE)


class APILogRepository(BaseRepository[APILog]):
    model = APILog

    async def delete_before(self, before: datetime, batch: int) -> int:
        oldest = (
            select(APILog.id).where(APILog.created_at < before).limit(batch)
        ).scalar_subquery()
        result = await self.session.execute(delete(APILog).where(APILog.id.in_(oldest)))
        return typing.cast("CursorResult[Any]", result).rowcount or 0

    async def search(
        self,
        *,
        user_id: uuid.UUID | None,
        method: str | None,
        path: str | None,
        status_code: int | None,
        errors_only: bool,
        request_id: str | None,
        since: datetime | None,
        until: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[APILog], int]:
        conditions = _period(APILog.created_at, since, until)
        if user_id is not None:
            conditions.append(APILog.user_id == user_id)
        if method:
            conditions.append(APILog.method == method.upper())
        if path:
            conditions.append(APILog.path.ilike(like_pattern(path), escape="\\"))
        if status_code is not None:
            conditions.append(APILog.status_code == status_code)
        if errors_only:
            conditions.append(APILog.status_code >= 400)
        if request_id:
            conditions.append(APILog.request_id == request_id)
        items = await self.list(
            *conditions,
            order_by=(APILog.created_at.desc(), APILog.id),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)
