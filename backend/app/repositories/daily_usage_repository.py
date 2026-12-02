import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.models import DailyUsage, User
from app.repositories.base_repository import BaseRepository


@dataclass(frozen=True)
class UsageTotals:
    users: int
    messages: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


@dataclass(frozen=True)
class UserUsage:
    user_id: uuid.UUID
    email: str
    messages: int
    tokens: int
    cost: Decimal


class DailyUsageRepository(BaseRepository[DailyUsage]):
    model = DailyUsage

    async def get_daily(self, user_id: uuid.UUID, day: date) -> DailyUsage | None:
        stmt = select(DailyUsage).where(
            DailyUsage.user_id == user_id, DailyUsage.usage_date == day
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def lock_daily(self, user_id: uuid.UUID, day: date) -> DailyUsage:
        """Returns the day's row, locked until the transaction ends.

        Every limit check for this user runs under this lock, so two parallel
        requests can't both see the same remaining allowance.
        """
        await self.session.execute(
            insert(DailyUsage)
            .values(user_id=user_id, usage_date=day)
            .on_conflict_do_nothing(index_elements=["user_id", "usage_date"])
        )
        stmt = (
            select(DailyUsage)
            .where(DailyUsage.user_id == user_id, DailyUsage.usage_date == day)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one()

    async def increment_daily(
        self,
        user_id: uuid.UUID,
        day: date,
        messages: int,
        input_tokens: int,
        output_tokens: int,
        cost: Decimal,
    ) -> None:
        stmt = insert(DailyUsage).values(
            user_id=user_id,
            usage_date=day,
            message_count=messages,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost=cost,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["user_id", "usage_date"],
            set_={
                "message_count": DailyUsage.message_count + stmt.excluded.message_count,
                "input_tokens": DailyUsage.input_tokens + stmt.excluded.input_tokens,
                "output_tokens": DailyUsage.output_tokens + stmt.excluded.output_tokens,
                "cost": DailyUsage.cost + stmt.excluded.cost,
                "updated_at": func.now(),
            },
        )
        await self.session.execute(stmt)

    async def tokens_since(self, user_id: uuid.UUID, start: date) -> int:
        stmt = select(
            func.coalesce(
                func.sum(DailyUsage.input_tokens + DailyUsage.output_tokens), 0
            )
        ).where(DailyUsage.user_id == user_id, DailyUsage.usage_date >= start)
        return int((await self.session.execute(stmt)).scalar_one())

    async def cost_since(self, user_id: uuid.UUID, start: date) -> Decimal:
        stmt = select(func.coalesce(func.sum(DailyUsage.cost), 0)).where(
            DailyUsage.user_id == user_id, DailyUsage.usage_date >= start
        )
        return Decimal((await self.session.execute(stmt)).scalar_one())

    async def daily_history(self, user_id: uuid.UUID, start: date) -> list[DailyUsage]:
        stmt = (
            select(DailyUsage)
            .where(DailyUsage.user_id == user_id, DailyUsage.usage_date >= start)
            .order_by(DailyUsage.usage_date)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def daily_rows(self, day: date) -> list[DailyUsage]:
        stmt = select(DailyUsage).where(DailyUsage.usage_date == day)
        return list((await self.session.execute(stmt)).scalars().all())

    async def totals(self, start: date) -> UsageTotals:
        stmt = select(
            func.count(func.distinct(DailyUsage.user_id)),
            func.coalesce(func.sum(DailyUsage.message_count), 0),
            func.coalesce(func.sum(DailyUsage.input_tokens), 0),
            func.coalesce(func.sum(DailyUsage.output_tokens), 0),
            func.coalesce(func.sum(DailyUsage.cost), 0),
        ).where(DailyUsage.usage_date >= start)
        users, messages, inp, out, cost = (await self.session.execute(stmt)).one()
        return UsageTotals(int(users), int(messages), int(inp), int(out), Decimal(cost))

    async def top_users(self, start: date, limit: int) -> list[UserUsage]:
        tokens = func.sum(DailyUsage.input_tokens + DailyUsage.output_tokens)
        stmt = (
            select(
                DailyUsage.user_id,
                User.email,
                func.sum(DailyUsage.message_count),
                tokens,
                func.sum(DailyUsage.cost),
            )
            .join(User, User.id == DailyUsage.user_id)
            .where(DailyUsage.usage_date >= start)
            .group_by(DailyUsage.user_id, User.email)
            .order_by(tokens.desc())
            .limit(limit)
        )
        return [
            UserUsage(r[0], r[1], int(r[2]), int(r[3]), Decimal(r[4]))
            for r in (await self.session.execute(stmt)).all()
        ]
