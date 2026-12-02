import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import CursorResult, delete, func, select

from app.models import UsageReservation
from app.repositories.base_repository import BaseRepository

KIND_CHAT = "chat"
KIND_EMBEDDING = "embedding"


@dataclass(frozen=True)
class Reserved:
    messages: int
    tokens: int
    cost: Decimal = Decimal(0)


class UsageReservationRepository(BaseRepository[UsageReservation]):
    model = UsageReservation

    async def reserved(
        self,
        user_id: uuid.UUID,
        now: datetime,
        since: date | None = None,
        kind: str = KIND_CHAT,
    ) -> Reserved:
        """Usage held by unexpired reservations of one kind (optionally only those dated
        on/after `since`). Chat limits only count chat holds."""
        conditions = [
            UsageReservation.user_id == user_id,
            UsageReservation.expires_at > now,
            UsageReservation.kind == kind,
        ]
        if since is not None:
            conditions.append(UsageReservation.usage_date >= since)
        stmt = select(
            func.coalesce(func.sum(UsageReservation.message_count), 0),
            func.coalesce(func.sum(UsageReservation.tokens), 0),
            func.coalesce(func.sum(UsageReservation.cost), 0),
        ).where(*conditions)
        messages, tokens, cost = (await self.session.execute(stmt)).one()
        return Reserved(int(messages), int(tokens), Decimal(cost))

    async def reserved_by_user(
        self, day: date, now: datetime
    ) -> dict[uuid.UUID, Reserved]:
        stmt = (
            select(
                UsageReservation.user_id,
                func.sum(UsageReservation.message_count),
                func.sum(UsageReservation.tokens),
                func.sum(UsageReservation.cost),
            )
            .where(
                UsageReservation.usage_date == day,
                UsageReservation.expires_at > now,
                UsageReservation.kind == KIND_CHAT,
            )
            .group_by(UsageReservation.user_id)
        )
        return {
            row[0]: Reserved(int(row[1]), int(row[2]), Decimal(row[3]))
            for row in (await self.session.execute(stmt)).all()
        }

    async def release(self, reservation_id: uuid.UUID) -> UsageReservation | None:
        stmt = (
            delete(UsageReservation)
            .where(UsageReservation.id == reservation_id)
            .returning(UsageReservation)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def delete_expired(self, now: datetime) -> int:
        result = await self.session.execute(
            delete(UsageReservation).where(UsageReservation.expires_at <= now)
        )
        return cast("CursorResult[Any]", result).rowcount or 0
