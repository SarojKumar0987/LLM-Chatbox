import typing
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CursorResult,
    delete,
    or_,
    select,
)

from app.exceptions import messages as msg
from app.exceptions.errors import ForbiddenException
from app.models import APILog, AuditLog
from app.repositories.base_repository import (
    BaseRepository,
    like_pattern,
    period_conditions,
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
        conditions = period_conditions(AuditLog.created_at, since, until)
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
        conditions = period_conditions(APILog.created_at, since, until)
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
