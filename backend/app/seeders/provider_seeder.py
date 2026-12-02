"""Initial LLM providers and models. Insert-only: rows that already exist are left alone,
so prices, limits and flags changed in the database survive re-running the seeders."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import LLMModel, LLMProvider
from app.seeders import upsert

PROVIDERS: list[dict] = [
    {"name": "openai", "display_name": "OpenAI", "is_active": True},
    {"name": "anthropic", "display_name": "Anthropic", "is_active": True},
    {"name": "gemini", "display_name": "Google Gemini", "is_active": True},
]

MODELS: dict[str, list[dict]] = {
    "anthropic": [
        {
            "name": "claude-opus-5-5",
            "display_name": "Claude Opus 5.5",
            "context_window": 1_000_000,
            "max_output_tokens": 128_000,
            "input_price_per_million": Decimal("4.00"),
            "output_price_per_million": Decimal("20.00"),
            "supports_vision": True,
            "supports_tools": True,
            "supports_temperature": False,
            "is_default": True,
            "settings": {"fallbacks": "default"},
        },
        {
            "name": "claude-sonnet-5-5",
            "display_name": "Claude Sonnet 5.5",
            "context_window": 1_000_000,
            "max_output_tokens": 128_000,
            "input_price_per_million": Decimal("2.00"),
            "output_price_per_million": Decimal("10.00"),
            "supports_vision": True,
            "supports_tools": True,
            "supports_temperature": False,
            "settings": {"fallbacks": "default"},
        },
        {
            "name": "claude-haiku-5-5",
            "display_name": "Claude Haiku 5.5",
            "context_window": 1_000_000,
            "max_output_tokens": 128_000,
            "input_price_per_million": Decimal("0.10"),
            "output_price_per_million": Decimal("0.50"),
            "supports_vision": True,
            "supports_tools": True,
            "supports_temperature": False,
        },
    ],
    "openai": [],
    "gemini": [],
}


async def seed_providers(session: AsyncSession) -> None:
    await upsert(
        session, LLMProvider, PROVIDERS, conflict_columns=["name"], update_columns=[]
    )

    provider_ids = dict(
        (await session.execute(select(LLMProvider.name, LLMProvider.id))).all()
    )
    rows = [
        {
            "provider_id": provider_ids[provider],
            "is_active": True,
            "is_default": False,
            "settings": None,
            "supports_temperature": True,
            **model,
        }
        for provider, models in MODELS.items()
        for model in models
    ]
    await upsert(
        session,
        LLMModel,
        rows,
        conflict_columns=["provider_id", "name"],
        update_columns=[],
    )
