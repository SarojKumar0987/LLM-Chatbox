"""Builds the configured embedding provider (EMBEDDING_PROVIDER / _MODEL / _DIMENSIONS).

The dimensions must equal the document_chunks.embedding column; the app refuses to start
otherwise (core/lifespan.py), so query and document vectors are always comparable.
"""

from app.core.config import Settings, settings
from app.responses.exceptions import ServiceUnavailableException
from app.services.embeddings.base_embedding import EmbeddingProvider

_provider: EmbeddingProvider | None = None
PROVIDERS = ("openai", "gemini")


def build_embedding_provider(config: Settings = settings) -> EmbeddingProvider:
    name = config.EMBEDDING_PROVIDER
    if name not in PROVIDERS:
        raise ServiceUnavailableException(f"Unknown embedding provider '{name}'")
    api_key = {"openai": config.OPENAI_API_KEY, "gemini": config.GEMINI_API_KEY}[name]
    if not api_key:
        raise ServiceUnavailableException(
            f"Embeddings need an API key for '{name}' (document chat is unavailable)"
        )
    if name == "openai":
        from app.services.embeddings.openai_embedding import OpenAIEmbeddingProvider

        return OpenAIEmbeddingProvider(
            api_key,
            config.EMBEDDING_MODEL,
            config.EMBEDDING_DIMENSIONS,
            config.EMBEDDING_TIMEOUT_SECONDS,
        )
    from app.services.embeddings.gemini_embedding import GeminiEmbeddingProvider

    return GeminiEmbeddingProvider(
        api_key,
        config.EMBEDDING_MODEL,
        config.EMBEDDING_DIMENSIONS,
        config.EMBEDDING_TIMEOUT_SECONDS,
    )


def get_embedding_provider() -> EmbeddingProvider:
    global _provider
    if _provider is None:
        _provider = build_embedding_provider()
    return _provider
