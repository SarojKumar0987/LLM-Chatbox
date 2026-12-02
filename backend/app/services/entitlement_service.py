"""What a user may use: their current subscription (cached), its plan's limits, features and
models, and access checks.

Paid access ends when the paid period ends (plus the grace period while a renewal is being
collected), even if the expiry job hasn't run yet: the user falls back to the Free plan
straight away. Cached entries are dropped on every subscription/plan change (see
core/cache_invalidation.py), so payments, refunds, upgrades and downgrades apply at once.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from app.core.config import settings
from app.core.constants import cache_keys
from app.core.logger import get_logger
from app.models import LLMModel, Plan, Subscription
from app.models.enums import SubscriptionStatus
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.responses.exceptions import (
    FeatureNotAvailableException,
    ServiceUnavailableException,
)
from app.schemas.usage import Entitlements
from app.services.cache_service import CacheService
from app.utils.datetime_utils import (
    from_iso,
    seconds_until_next_month,
    to_iso,
    usage_day,
    utcnow,
)

if TYPE_CHECKING:
    from app.services.usage_limit_service import UsageLimitService

logger = get_logger(__name__)

FEATURE_DOCUMENT_UPLOAD = "document_upload"
FEATURE_RAG = "rag"
FEATURE_MAX_DOCUMENTS = "max_documents"
FEATURE_MAX_FILE_SIZE_MB = "max_file_size_mb"
FEATURE_PRIORITY_SUPPORT = "priority_support"
FEATURE_REQUESTS_PER_MINUTE = "requests_per_minute"
FEATURE_MAX_STORAGE_MB = "max_storage_mb"
FEATURE_MONTHLY_EMBEDDING_TOKENS = "monthly_embedding_tokens"


def _decimal(value: Any) -> Decimal | None:
    return None if value is None else Decimal(str(value))


@dataclass(frozen=True)
class PlanConfig:
    id: uuid.UUID
    code: str
    name: str
    daily_message_limit: int | None
    daily_token_limit: int | None
    monthly_token_limit: int | None
    features: dict[str, str] = field(default_factory=dict)
    model_ids: frozenset[uuid.UUID] = frozenset()
    monthly_cost_limit: Decimal | None = None

    @classmethod
    def from_plan(
        cls, plan: Plan, features: dict[str, str], model_ids: set[uuid.UUID]
    ) -> PlanConfig:
        return cls(
            plan.id,
            plan.code,
            plan.name,
            plan.daily_message_limit,
            plan.daily_token_limit,
            plan.monthly_token_limit,
            features,
            frozenset(model_ids),
            plan.monthly_cost_limit,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "code": self.code,
            "name": self.name,
            "daily_message_limit": self.daily_message_limit,
            "daily_token_limit": self.daily_token_limit,
            "monthly_token_limit": self.monthly_token_limit,
            "monthly_cost_limit": (
                None
                if self.monthly_cost_limit is None
                else str(self.monthly_cost_limit)
            ),
            "features": self.features,
            "model_ids": sorted(str(m) for m in self.model_ids),
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> PlanConfig:
        return cls(
            uuid.UUID(data["id"]),
            data["code"],
            data["name"],
            data["daily_message_limit"],
            data["daily_token_limit"],
            data["monthly_token_limit"],
            data["features"],
            frozenset(uuid.UUID(m) for m in data["model_ids"]),
            _decimal(data.get("monthly_cost_limit")),
        )


@dataclass(frozen=True)
class SubscriptionInfo:
    id: uuid.UUID
    plan_id: uuid.UUID
    status: SubscriptionStatus
    current_period_start: datetime | None
    current_period_end: datetime | None
    auto_renew: bool

    @classmethod
    def from_model(cls, sub: Subscription) -> SubscriptionInfo:
        return cls(
            sub.id,
            sub.plan_id,
            sub.status,
            sub.current_period_start,
            sub.current_period_end,
            sub.auto_renew,
        )

    def to_json(self) -> dict[str, Any]:
        return {
            "id": str(self.id),
            "plan_id": str(self.plan_id),
            "status": self.status.value,
            "current_period_start": to_iso(self.current_period_start),
            "current_period_end": to_iso(self.current_period_end),
            "auto_renew": self.auto_renew,
        }

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> SubscriptionInfo:
        return cls(
            uuid.UUID(data["id"]),
            uuid.UUID(data["plan_id"]),
            SubscriptionStatus(data["status"]),
            from_iso(data["current_period_start"]),
            from_iso(data["current_period_end"]),
            bool(data["auto_renew"]),
        )

    def access_ends_at(self) -> datetime | None:
        """When paid access stops: the period end, plus the grace period while a renewal is
        being collected (past_due, or auto-renew on). None: no end (the free plan)."""
        if self.current_period_end is None:
            return None
        if self.status == SubscriptionStatus.PAST_DUE or self.auto_renew:
            return self.current_period_end + timedelta(
                days=settings.SUBSCRIPTION_GRACE_DAYS
            )
        return self.current_period_end

    def has_access(self, now: datetime) -> bool:
        if self.status not in (SubscriptionStatus.ACTIVE, SubscriptionStatus.PAST_DUE):
            return False
        ends = self.access_ends_at()
        return ends is None or now < ends


@dataclass
class PlanContext:
    plan: PlanConfig
    subscription: SubscriptionInfo | None

    @property
    def allowed_model_ids(self) -> frozenset[uuid.UUID]:
        return self.plan.model_ids

    @property
    def features(self) -> dict[str, str]:
        return self.plan.features

    def feature_enabled(self, key: str) -> bool:
        return self.plan.features.get(key, "").lower() == "true"

    def feature_int(self, key: str, default: int = 0) -> int:
        try:
            return int(self.plan.features.get(key, default))
        except ValueError:
            return default

    @property
    def requests_per_minute(self) -> int:
        return (
            self.feature_int(
                FEATURE_REQUESTS_PER_MINUTE, settings.RATE_LIMIT_CHAT_PER_MINUTE
            )
            or settings.RATE_LIMIT_CHAT_PER_MINUTE
        )

    def period_start(self, now: datetime):
        if (
            self.subscription
            and self.subscription.current_period_start
            and self.subscription.current_period_end
        ):
            return usage_day(self.subscription.current_period_start)
        return usage_day(now).replace(day=1)

    def period_reset_seconds(self, now: datetime) -> int:
        if self.subscription and self.subscription.current_period_end:
            return max(
                int((self.subscription.current_period_end - now).total_seconds()), 1
            )
        return seconds_until_next_month(now)


class EntitlementService:
    def __init__(
        self,
        plans: PlanRepository,
        subscriptions: SubscriptionRepository,
        cache: CacheService | None = None,
        limits: UsageLimitService | None = None,
    ):
        self.plans = plans
        self.subscriptions = subscriptions
        self.cache = cache
        self.limits = limits

    async def plan_config(self, plan_id: uuid.UUID) -> PlanConfig:
        async def load() -> dict[str, Any]:
            plan = await self.plans.get(plan_id)
            if plan is None:
                raise ServiceUnavailableException("Subscription plan not found")
            features = await self.plans.features(plan_id)
            return PlanConfig.from_plan(
                plan, features, await self.plans.allowed_model_ids(plan_id)
            ).to_json()

        data = (
            await self.cache.get_or_set(
                cache_keys.plan_config(plan_id), load, settings.CACHE_TTL_PLANS_SECONDS
            )
            if self.cache
            else await load()
        )
        return PlanConfig.from_json(data)

    async def current_subscription(self, user_id: uuid.UUID) -> SubscriptionInfo | None:
        async def load() -> dict[str, Any]:
            sub = await self.subscriptions.get_current(user_id)
            return {
                "subscription": SubscriptionInfo.from_model(sub).to_json()
                if sub
                else None
            }

        data = (
            await self.cache.get_or_set(
                cache_keys.user_subscription(user_id),
                load,
                settings.CACHE_TTL_SUBSCRIPTION_SECONDS,
            )
            if self.cache
            else await load()
        )
        raw = data.get("subscription")
        return SubscriptionInfo.from_json(raw) if raw else None

    async def plan_context(
        self, user_id: uuid.UUID, now: datetime | None = None
    ) -> PlanContext:
        """The current subscription and its plan; the Free plan when there's none, or when
        the paid period (plus any grace) is over and the expiry job hasn't run yet."""
        now = now or utcnow()
        subscription = await self.current_subscription(user_id)
        if subscription is not None:
            if subscription.has_access(now):
                return PlanContext(
                    await self.plan_config(subscription.plan_id), subscription
                )
            logger.info(
                "subscription_access_ended",
                extra={
                    "subscription_id": str(subscription.id),
                    "user_id": str(user_id),
                },
            )
        free = await self.plans.get_by(Plan.code == settings.FREE_PLAN_CODE)
        if free is None:
            raise ServiceUnavailableException(
                f"No '{settings.FREE_PLAN_CODE}' plan found. Run the seeders: python -m app.seeders.run"
            )
        return PlanContext(await self.plan_config(free.id), None)

    @staticmethod
    def require_model(ctx: PlanContext, model: LLMModel) -> None:
        if model.id not in ctx.allowed_model_ids:
            raise FeatureNotAvailableException(
                f"{model.display_name} isn't included in your {ctx.plan.name} plan",
                {"plan": ctx.plan.code, "model": model.name},
            )

    @staticmethod
    def require_feature(ctx: PlanContext, key: str, message: str) -> None:
        if not ctx.feature_enabled(key):
            raise FeatureNotAvailableException(
                message, {"plan": ctx.plan.code, "feature": key}
            )

    async def entitlements(self, user_id: uuid.UUID) -> Entitlements:
        if self.limits is None:
            raise RuntimeError("EntitlementService needs a UsageLimitService for this")
        now = utcnow()
        ctx = await self.plan_context(user_id, now)
        plan = ctx.plan
        return Entitlements(
            plan_code=plan.code,
            plan_name=plan.name,
            subscription_id=ctx.subscription.id if ctx.subscription else None,
            subscription_status=ctx.subscription.status if ctx.subscription else None,
            access_ends_at=ctx.subscription.access_ends_at()
            if ctx.subscription
            else None,
            allowed_model_ids=sorted(plan.model_ids, key=str),
            rag_enabled=ctx.feature_enabled(FEATURE_RAG),
            document_upload_enabled=ctx.feature_enabled(FEATURE_DOCUMENT_UPLOAD),
            max_documents=ctx.feature_int(FEATURE_MAX_DOCUMENTS),
            max_file_size_mb=ctx.feature_int(FEATURE_MAX_FILE_SIZE_MB),
            features=dict(plan.features),
            daily_message_limit=plan.daily_message_limit,
            daily_token_limit=plan.daily_token_limit,
            monthly_token_limit=plan.monthly_token_limit,
            monthly_cost_limit=plan.monthly_cost_limit,
            remaining=await self.limits.remaining(user_id, ctx, now),
        )
