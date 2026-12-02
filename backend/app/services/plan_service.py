import uuid
from typing import cast

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import cache_keys
from app.models import Plan, PlanFeature, PlanModel, User
from app.models.enums import BillingInterval
from app.repositories.llm_repository import LLMModelRepository, LLMProviderRepository
from app.repositories.plan_repository import PlanRepository
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.schemas.billing_schema import PlanCreate, PlanOut, PlanUpdate
from app.services.cache_service import CacheService
from app.services.misc_service import AuditService


def plan_to_out(plan: Plan) -> PlanOut:
    free = plan.price <= 0 or plan.code == settings.FREE_PLAN_CODE
    return PlanOut(
        id=plan.id,
        code=plan.code,
        name=plan.name,
        description=plan.description,
        price=plan.price,
        currency=plan.currency,
        billing_interval=plan.billing_interval,
        validity="unlimited"
        if free
        else (
            "1 month" if plan.billing_interval == BillingInterval.MONTH else "12 months"
        ),
        daily_message_limit=plan.daily_message_limit,
        daily_token_limit=plan.daily_token_limit,
        monthly_token_limit=plan.monthly_token_limit,
        monthly_cost_limit=plan.monthly_cost_limit,
        features={f.key: f.value for f in plan.features},
        model_ids=sorted((m.id for m in plan.models), key=str),
        providers=sorted({m.provider.name for m in plan.models}),
        is_active=plan.is_active,
        sort_order=plan.sort_order,
    )


class PlanService:
    """Admin plan management. Every change is audit-logged and drops the cached plan config,
    so limit checks see it on the next request."""

    def __init__(
        self,
        session: AsyncSession,
        plans: PlanRepository,
        models: LLMModelRepository,
        providers: LLMProviderRepository,
        cache: CacheService,
        audit: AuditService,
    ):
        self.session = session
        self.plans = plans
        self.models = models
        self.providers = providers
        self.cache = cache
        self.audit = audit

    async def list_active(self) -> list[PlanOut]:
        async def load() -> list[dict]:
            return [
                plan_to_out(p).model_dump(mode="json")
                for p in await self.plans.list_active()
            ]

        return [
            PlanOut.model_validate(p)
            for p in await self.cache.get_or_set(
                cache_keys.ACTIVE_PLANS, load, settings.CACHE_TTL_PLANS_SECONDS
            )
        ]

    async def list_all(self) -> list[PlanOut]:
        return [plan_to_out(p) for p in await self.plans.list_all()]

    async def get(
        self, plan_id: uuid.UUID, *, include_inactive: bool = True
    ) -> PlanOut:
        plan = await self.plans.get_with_relations(plan_id)
        if plan is None or (not include_inactive and not plan.is_active):
            raise NotFoundException("Plan not found")
        return plan_to_out(plan)

    async def create(self, actor: User, data: PlanCreate) -> PlanOut:
        if await self.plans.get_by_code(data.code):
            raise ConflictException(f"Plan code '{data.code}' already exists")
        model_ids = await self._resolve_models(data.model_ids, data.provider_names)
        values = data.model_dump(exclude={"features", "model_ids", "provider_names"})
        plan = await self.plans.add(Plan(**values))
        await self._replace_features(plan.id, data.features)
        await self._replace_models(plan.id, model_ids)
        await self.audit.log(
            actor.id, "create", "plan", str(plan.id), None, data.model_dump(mode="json")
        )
        await self.session.commit()
        await self._invalidate(plan.id)
        return await self.get(plan.id)

    async def update(
        self, actor: User, plan_id: uuid.UUID, data: PlanUpdate
    ) -> PlanOut:
        old = (await self.get(plan_id)).model_dump(mode="json")
        plan = await self.plans.lock(plan_id)
        if plan is None:
            raise NotFoundException("Plan not found")
        changes = data.model_dump(
            exclude_unset=True, exclude={"features", "model_ids", "provider_names"}
        )
        if plan.code == settings.FREE_PLAN_CODE and changes.get("price", 0) > 0:
            raise BadRequestException("The free plan must stay free")
        if ("price" in changes and changes["price"] != plan.price) or (
            "billing_interval" in changes
            and changes["billing_interval"] != plan.billing_interval
        ):
            changes["razorpay_plan_id"] = None
            changes["stripe_price_id"] = None
        await self.plans.update(plan, changes)
        if data.features is not None:
            await self._replace_features(plan.id, data.features)
        if data.model_ids is not None or data.provider_names is not None:
            model_ids = await self._resolve_models(
                data.model_ids or [], data.provider_names or []
            )
            await self._replace_models(plan.id, model_ids)
        await self.audit.log(
            actor.id,
            "update",
            "plan",
            str(plan.id),
            old,
            data.model_dump(mode="json", exclude_unset=True),
        )
        await self.session.commit()
        await self._invalidate(plan.id)
        return await self.get(plan.id)

    async def set_active(
        self, actor: User, plan_id: uuid.UUID, active: bool
    ) -> PlanOut:
        plan = await self.plans.lock(plan_id)
        if plan is None:
            raise NotFoundException("Plan not found")
        if not active and plan.code == settings.FREE_PLAN_CODE:
            raise BadRequestException(
                "The free plan can't be deactivated: new users are assigned to it"
            )
        if plan.is_active != active:
            plan.is_active = active
            await self.audit.log(
                actor.id,
                "activate" if active else "deactivate",
                "plan",
                str(plan.id),
                {"is_active": not active},
                {"is_active": active},
            )
            await self.session.commit()
            await self._invalidate(plan.id)
        return await self.get(plan.id)

    async def delete(self, actor: User, plan_id: uuid.UUID) -> None:
        plan = await self.plans.lock(plan_id)
        if plan is None:
            raise NotFoundException("Plan not found")
        if plan.code == settings.FREE_PLAN_CODE:
            raise BadRequestException("The free plan can't be deleted")
        if await self.plans.has_subscriptions(plan.id):
            raise ConflictException(
                "This plan has subscriptions; deactivate it instead to keep their history"
            )
        old = plan_to_out(
            cast("Plan", await self.plans.get_with_relations(plan.id))
        ).model_dump(mode="json")
        await self.session.delete(plan)
        await self.audit.log(actor.id, "delete", "plan", str(plan_id), old, None)
        await self.session.commit()
        await self._invalidate(plan_id)

    async def _invalidate(self, plan_id: uuid.UUID) -> None:
        await self.cache.delete(
            cache_keys.ACTIVE_PLANS, cache_keys.plan_config(plan_id)
        )

    async def _resolve_models(
        self, model_ids: list[uuid.UUID], provider_names: list[str]
    ) -> set[uuid.UUID]:
        wanted = set(model_ids)
        if wanted:
            missing = wanted - await self.models.existing_ids(wanted)
            if missing:
                raise BadRequestException(
                    "Unknown model IDs", {"unknown": sorted(str(m) for m in missing)}
                )
        if provider_names:
            unknown = set(provider_names) - await self.providers.existing_names(
                provider_names
            )
            if unknown:
                raise BadRequestException(
                    "Unknown providers", {"unknown": sorted(unknown)}
                )
            wanted |= set(await self.models.ids_for_providers(provider_names))
        return wanted

    async def _replace_features(
        self, plan_id: uuid.UUID, features: dict[str, str]
    ) -> None:
        await self.session.execute(
            delete(PlanFeature).where(PlanFeature.plan_id == plan_id)
        )
        if features:
            await self.session.execute(
                insert(PlanFeature).values(
                    [
                        {"plan_id": plan_id, "key": k, "value": v}
                        for k, v in features.items()
                    ]
                )
            )

    async def _replace_models(
        self, plan_id: uuid.UUID, model_ids: set[uuid.UUID]
    ) -> None:
        await self.session.execute(
            delete(PlanModel).where(PlanModel.plan_id == plan_id)
        )
        if model_ids:
            await self.session.execute(
                insert(PlanModel).values(
                    [{"plan_id": plan_id, "model_id": m} for m in model_ids]
                )
            )
