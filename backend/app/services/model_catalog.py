"""The active LLM models and their providers, cached (dropped automatically when a model
or provider row changes; see cache_invalidation). Per-user availability is added by the
caller, never cached."""

from typing import Any

from app.core.config import settings
from app.core.constants import cache_keys
from app.repositories.llm_repository import LLMModelRepository
from app.services.cache_service import CacheService


class ModelCatalog:
    def __init__(self, models: LLMModelRepository, cache: CacheService):
        self.models = models
        self.cache = cache

    async def active(self) -> list[dict[str, Any]]:
        async def load() -> list[dict[str, Any]]:
            return [
                {
                    "id": str(m.id),
                    "provider": m.provider.name,
                    "name": m.name,
                    "display_name": m.display_name,
                    "context_window": m.context_window,
                    "max_output_tokens": m.max_output_tokens,
                    "supports_vision": m.supports_vision,
                    "supports_tools": m.supports_tools,
                    "supports_temperature": m.supports_temperature,
                    "default_temperature": (
                        None
                        if m.default_temperature is None
                        else str(m.default_temperature)
                    ),
                    "is_default": m.is_default,
                    "input_price_per_million": str(m.input_price_per_million),
                    "output_price_per_million": str(m.output_price_per_million),
                }
                for m in await self.models.list_active()
            ]

        return await self.cache.get_or_set(
            cache_keys.ACTIVE_MODELS, load, settings.CACHE_TTL_MODELS_SECONDS
        )
