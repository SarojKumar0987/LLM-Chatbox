import uuid
from datetime import datetime

from sqlalchemy import exists, select
from sqlalchemy.orm import aliased, joinedload

from app.models import Plan, Subscription, User
from app.models.enums import PaymentProvider, SubscriptionStatus
from app.repositories.base_repository import BaseRepository

CURRENT_STATUSES = (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE)


class SubscriptionRepository(BaseRepository[Subscription]):
    model = Subscription

    async def lock_user(self, user_id: uuid.UUID) -> None:
        await self.session.execute(
            select(User.id).where(User.id == user_id).with_for_update()
        )

    async def get_current(
        self, user_id: uuid.UUID, *, for_update: bool = False
    ) -> Subscription | None:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(
                Subscription.user_id == user_id,
                Subscription.status.in_(CURRENT_STATUSES),
            )
            .limit(1)
        )
        if for_update:
            stmt = stmt.with_for_update(of=Subscription)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_pending(
        self, user_id: uuid.UUID, *, for_update: bool = True
    ) -> Subscription | None:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(
                Subscription.user_id == user_id,
                Subscription.status == SubscriptionStatus.PENDING,
            )
        )
        if for_update:
            stmt = stmt.with_for_update(of=Subscription)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_for_user(
        self, subscription_id: uuid.UUID, user_id: uuid.UUID
    ) -> Subscription | None:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(Subscription.id == subscription_id, Subscription.user_id == user_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_locked(self, subscription_id: uuid.UUID) -> Subscription | None:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(Subscription.id == subscription_id)
            .with_for_update(of=Subscription)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def by_provider_subscription(
        self, provider_subscription_id: str
    ) -> list[Subscription]:
        stmt = (
            select(Subscription)
            .where(Subscription.provider_subscription_id == provider_subscription_id)
            .order_by(Subscription.created_at.desc())
            .with_for_update()
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def owner_of_mandate(self, provider_subscription_id: str) -> uuid.UUID | None:
        stmt = (
            select(Subscription.user_id)
            .where(Subscription.provider_subscription_id == provider_subscription_id)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def history(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Subscription], int]:
        stmt = (
            select(Subscription)
            .options(
                joinedload(Subscription.plan), joinedload(Subscription.scheduled_plan)
            )
            .where(Subscription.user_id == user_id)
            .order_by(Subscription.created_at.desc(), Subscription.id)
            .offset(offset)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, await self.count(Subscription.user_id == user_id)

    async def search(
        self,
        *,
        user_id: uuid.UUID | None,
        plan_code: str | None,
        status: SubscriptionStatus | None,
        provider: PaymentProvider | None,
        paid_only: bool,
        offset: int,
        limit: int,
    ) -> tuple[list[Subscription], int]:
        conditions = []
        if user_id is not None:
            conditions.append(Subscription.user_id == user_id)
        if plan_code:
            conditions.append(Subscription.plan.has(Plan.code == plan_code))
        if status is not None:
            conditions.append(Subscription.status == status)
        if provider is not None:
            conditions.append(Subscription.provider == provider)
        if paid_only:
            conditions.append(Subscription.current_period_end.is_not(None))
        stmt = (
            select(Subscription)
            .options(
                joinedload(Subscription.plan), joinedload(Subscription.scheduled_plan)
            )
            .where(*conditions)
            .order_by(Subscription.created_at.desc(), Subscription.id)
            .offset(offset)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, await self.count(*conditions)

    async def get_with_plan(self, subscription_id: uuid.UUID) -> Subscription | None:
        stmt = (
            select(Subscription)
            .options(
                joinedload(Subscription.plan), joinedload(Subscription.scheduled_plan)
            )
            .where(Subscription.id == subscription_id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def users_without_current(self, limit: int = 1000) -> list[uuid.UUID]:
        current = select(Subscription.user_id).where(
            Subscription.status.in_(CURRENT_STATUSES)
        )
        stmt = select(User.id).where(User.id.not_in(current)).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def claim_period_ended(self, now: datetime, limit: int) -> list[Subscription]:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.current_period_end.is_not(None),
                Subscription.current_period_end <= now,
            )
            .order_by(Subscription.current_period_end)
            .limit(limit)
            .with_for_update(of=Subscription, skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def claim_grace_ended(
        self, cutoff: datetime, limit: int
    ) -> list[Subscription]:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .where(
                Subscription.status == SubscriptionStatus.PAST_DUE,
                Subscription.current_period_end <= cutoff,
            )
            .limit(limit)
            .with_for_update(of=Subscription, skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def claim_stale_pending(
        self, created_before: datetime, limit: int
    ) -> list[Subscription]:
        """Unpaid pending subscriptions older than the cutoff. A pending renewal stays payable
        while the subscription it renews is still current (e.g. past_due in its grace period)."""
        renewed = aliased(Subscription)
        still_current = exists().where(
            renewed.id == Subscription.renews_subscription_id,
            renewed.status.in_(CURRENT_STATUSES),
        )
        stmt = (
            select(Subscription)
            .where(
                Subscription.status == SubscriptionStatus.PENDING,
                Subscription.created_at < created_before,
                ~still_current,
            )
            .limit(limit)
            .with_for_update(of=Subscription, skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def ending_between(
        self, start: datetime, end: datetime
    ) -> list[Subscription]:
        stmt = (
            select(Subscription)
            .options(joinedload(Subscription.plan))
            .join(Plan, Plan.id == Subscription.plan_id)
            .where(
                Subscription.status == SubscriptionStatus.ACTIVE,
                Subscription.current_period_end > start,
                Subscription.current_period_end <= end,
            )
        )
        return list((await self.session.execute(stmt)).scalars().all())
