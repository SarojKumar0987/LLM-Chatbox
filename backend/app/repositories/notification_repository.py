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

from app.models import Notification
from app.repositories.base_repository import (
    BaseRepository,
    like_pattern,
    period_conditions,
)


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
        conditions = period_conditions(Notification.created_at, since, until)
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
