from collections.abc import Callable

from app.core.config import Settings, settings
from app.integrations.llm.base import BaseProvider
from app.responses.exceptions import ServiceUnavailableException


def _anthropic(s: Settings) -> BaseProvider:
    from app.integrations.llm.anthropic_client import AnthropicProvider

    return AnthropicProvider(
        s.ANTHROPIC_API_KEY, s.LLM_TIMEOUT_SECONDS, s.LLM_MAX_RETRIES
    )


def _openai(s: Settings) -> BaseProvider:
    from app.integrations.llm.openai_client import OpenAIProvider

    return OpenAIProvider(s.OPENAI_API_KEY, s.LLM_TIMEOUT_SECONDS, s.LLM_MAX_RETRIES)


def _gemini(s: Settings) -> BaseProvider:
    from app.integrations.llm.gemini_client import GeminiProvider

    return GeminiProvider(s.GEMINI_API_KEY, s.LLM_TIMEOUT_SECONDS, s.LLM_MAX_RETRIES)


_REGISTRY: dict[str, tuple[str, Callable[[Settings], BaseProvider]]] = {
    "anthropic": ("ANTHROPIC_API_KEY", _anthropic),
    "openai": ("OPENAI_API_KEY", _openai),
    "gemini": ("GEMINI_API_KEY", _gemini),
}


class LLMProviderFactory:
    def __init__(self, config: Settings = settings):
        self.config = config
        self._providers: dict[str, BaseProvider] = {}

    def register(self, name: str, provider: BaseProvider) -> None:
        self._providers[name] = provider

    def get(self, name: str) -> BaseProvider:
        if name in self._providers:
            return self._providers[name]
        if name not in _REGISTRY:
            raise ServiceUnavailableException(f"Unknown LLM provider '{name}'")
        key_field, builder = _REGISTRY[name]
        if not getattr(self.config, key_field):
            raise ServiceUnavailableException(
                f"{name} is not configured ({key_field} is empty)"
            )
        self._providers[name] = builder(self.config)
        return self._providers[name]

    def is_configured(self, name: str) -> bool:
        if name in self._providers:
            return True
        entry = _REGISTRY.get(name)
        return bool(entry and getattr(self.config, entry[0]))


llm_factory = LLMProviderFactory()
