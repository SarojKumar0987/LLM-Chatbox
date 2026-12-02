import uuid

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import selectinload

from app.models import LLMModel, Plan, PlanFeature, PlanModel, Subscription
from app.repositories.base_repository import BaseRepository


class PlanRepository(BaseRepository[Plan]):
    model = Plan

    def _with_relations(self):
        return select(Plan).options(
            selectinload(Plan.features),
            selectinload(Plan.models).joinedload(LLMModel.provider),
        )

    async def list_active(self) -> list[Plan]:
        stmt = (
            self._with_relations()
            .where(Plan.is_active)
            .order_by(Plan.sort_order, Plan.price)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_all(self) -> list[Plan]:
        stmt = self._with_relations().order_by(Plan.sort_order, Plan.price)
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_with_relations(self, plan_id: uuid.UUID) -> Plan | None:
        stmt = (
            self._with_relations()
            .where(Plan.id == plan_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_code(self, code: str) -> Plan | None:
        stmt = self._with_relations().where(Plan.code == code)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def allowed_model_ids(self, plan_id: uuid.UUID) -> set[uuid.UUID]:
        stmt = select(PlanModel.model_id).where(PlanModel.plan_id == plan_id)
        return set((await self.session.execute(stmt)).scalars().all())

    async def lock(self, plan_id: uuid.UUID) -> Plan | None:
        stmt = (
            select(Plan)
            .where(Plan.id == plan_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def features(self, plan_id: uuid.UUID) -> dict[str, str]:
        stmt = select(PlanFeature.key, PlanFeature.value).where(
            PlanFeature.plan_id == plan_id
        )
        return dict((await self.session.execute(stmt)).all())

    async def has_subscriptions(self, plan_id: uuid.UUID) -> bool:
        stmt = select(
            exists().where(
                or_(
                    Subscription.plan_id == plan_id,
                    Subscription.scheduled_plan_id == plan_id,
                )
            )
        )
        return bool((await self.session.execute(stmt)).scalar())
