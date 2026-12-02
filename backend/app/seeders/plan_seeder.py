"""Default plans. Insert-only: a plan that already exists (by code) is never changed, so
prices, limits, features and models edited by admins survive re-running the seeders."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LLMModel, Plan, PlanFeature, PlanModel
from app.models.enums import BillingInterval

PLANS: list[dict] = [
    {
        "code": "free",
        "name": "Free",
        "description": "Basic models with a small daily allowance. No expiry.",
        "price": Decimal("0.00"),
        "currency": "INR",
        "billing_interval": BillingInterval.MONTH,
        "daily_message_limit": 10,
        "daily_token_limit": 10_000,
        "monthly_token_limit": None,
        "is_active": True,
        "sort_order": 1,
    },
    {
        "code": "monthly",
        "name": "Monthly",
        "description": "Premium models, document chat (RAG) and higher limits, billed monthly.",
        "price": Decimal("499.00"),
        "currency": "INR",
        "billing_interval": BillingInterval.MONTH,
        "daily_message_limit": 500,
        "daily_token_limit": 500_000,
        "monthly_token_limit": None,
        "is_active": True,
        "sort_order": 2,
    },
    {
        "code": "yearly",
        "name": "Yearly",
        "description": "Everything in Monthly, larger files and priority support, billed yearly.",
        "price": Decimal("4999.00"),
        "currency": "INR",
        "billing_interval": BillingInterval.YEAR,
        "daily_message_limit": 500,
        "daily_token_limit": 500_000,
        "monthly_token_limit": None,
        "is_active": True,
        "sort_order": 3,
    },
]

PLAN_FEATURES: dict[str, dict[str, str]] = {
    "free": {
        "document_upload": "false",
        "rag": "false",
        "max_documents": "0",
        "max_file_size_mb": "0",
        "priority_support": "false",
        "requests_per_minute": "10",
        "max_storage_mb": "0",
        "monthly_embedding_tokens": "0",
    },
    "monthly": {
        "document_upload": "true",
        "rag": "true",
        "max_documents": "100",
        "max_file_size_mb": "20",
        "priority_support": "false",
        "requests_per_minute": "30",
        "max_storage_mb": "1024",
        "monthly_embedding_tokens": "2000000",
    },
    "yearly": {
        "document_upload": "true",
        "rag": "true",
        "max_documents": "100",
        "max_file_size_mb": "50",
        "priority_support": "true",
        "requests_per_minute": "60",
        "max_storage_mb": "5120",
        "monthly_embedding_tokens": "10000000",
    },
}

PLAN_MODELS: dict[str, list[str]] = {
    "free": ["claude-haiku-5-5"],
    "monthly": ["*"],
    "yearly": ["*"],
}


async def seed_plans(session: AsyncSession) -> None:
    existing = set((await session.execute(select(Plan.code))).scalars().all())
    new_plans = [p for p in PLANS if p["code"] not in existing]
    if not new_plans:
        return
    await session.execute(
        insert(Plan).values(new_plans).on_conflict_do_nothing(index_elements=["code"])
    )
    codes = [p["code"] for p in new_plans]
    plan_ids = dict(
        (
            await session.execute(
                select(Plan.code, Plan.id).where(Plan.code.in_(codes))
            )
        ).all()
    )

    feature_rows = [
        {"plan_id": plan_ids[code], "key": key, "value": value}
        for code in codes
        for key, value in PLAN_FEATURES.get(code, {}).items()
    ]
    if feature_rows:
        await session.execute(
            insert(PlanFeature).values(feature_rows).on_conflict_do_nothing()
        )

    active_models = dict(
        (
            await session.execute(
                select(LLMModel.name, LLMModel.id).where(LLMModel.is_active)
            )
        ).all()
    )
    links = []
    for code in codes:
        names = PLAN_MODELS.get(code, [])
        wanted = active_models.keys() if names == ["*"] else names
        for name in wanted:
            if name not in active_models:
                raise ValueError(
                    f"Model '{name}' for plan '{code}' not found. Run provider_seeder first."
                )
            links.append({"plan_id": plan_ids[code], "model_id": active_models[name]})
    if links:
        await session.execute(insert(PlanModel).values(links).on_conflict_do_nothing())
