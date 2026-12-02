"""Embedding generation with mocked providers: batching, retries, timeouts, dimension
checks and the provider factory."""

import pytest

from app.core.config import Settings
from app.responses.exceptions import (
    BadGatewayException,
    GatewayTimeoutException,
    ServiceUnavailableException,
)
from app.services.embeddings.base_embedding import EmbeddingKind, EmbeddingResult
from app.services.embeddings.embedding_factory import build_embedding_provider
from app.services.rag.embedding_service import EmbeddingService
from tests.fakes import FakeEmbeddingProvider


class Sleeps:
    def __init__(self):
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)


async def test_documents_are_embedded_in_batches_with_token_counts():
    provider = FakeEmbeddingProvider()
    service = EmbeddingService(provider, batch_size=4)
    batch = await service.embed_documents([f"text number {i}" for i in range(10)])
    assert len(batch.vectors) == 10 and all(len(v) == 1536 for v in batch.vectors)
    assert provider.calls == [("document", 4), ("document", 4), ("document", 2)]
    assert batch.input_tokens > 0
    assert batch.model_id == "fake:fake-embedding:1536" == service.model_id


async def test_queries_use_the_query_kind():
    provider = FakeEmbeddingProvider()
    batch = await EmbeddingService(provider).embed_query("how many days?")
    assert provider.calls == [("query", 1)] and len(batch.vectors) == 1


async def test_retries_with_exponential_backoff():
    sleeps = Sleeps()
    provider = FakeEmbeddingProvider(fail_times=2)
    service = EmbeddingService(
        provider, max_retries=3, backoff_seconds=0.5, sleep=sleeps
    )
    batch = await service.embed_documents(["a", "b"])
    assert len(batch.vectors) == 2
    assert sleeps.delays == [0.5, 1.0]


async def test_gives_up_after_max_retries():
    sleeps = Sleeps()
    service = EmbeddingService(
        FakeEmbeddingProvider(fail_times=10), max_retries=2, sleep=sleeps
    )
    with pytest.raises(BadGatewayException):
        await service.embed_documents(["a"])
    assert len(sleeps.delays) == 2


async def test_timeouts_become_gateway_timeouts():
    service = EmbeddingService(
        FakeEmbeddingProvider(timeout=True), timeout=0.05, max_retries=0
    )
    with pytest.raises(GatewayTimeoutException):
        await service.embed_query("slow")


async def test_dimensions_must_match_the_database():
    with pytest.raises(ServiceUnavailableException):
        EmbeddingService(FakeEmbeddingProvider(dimensions=768))

    class Wrong(FakeEmbeddingProvider):
        async def embed(self, texts, kind=EmbeddingKind.DOCUMENT):
            return EmbeddingResult([[0.0] * 10 for _ in texts], 1)

    with pytest.raises(BadGatewayException):
        await EmbeddingService(Wrong(), max_retries=0).embed_documents(["a"])

    class Short(FakeEmbeddingProvider):
        async def embed(self, texts, kind=EmbeddingKind.DOCUMENT):
            return EmbeddingResult([], 1)

    with pytest.raises(BadGatewayException):
        await EmbeddingService(Short(), max_retries=0).embed_documents(["a"])


def _settings(**values) -> Settings:
    return Settings(_env_file=None, DATABASE_URL="x", **values)


def test_factory_builds_each_provider():
    openai = build_embedding_provider(
        _settings(EMBEDDING_PROVIDER="openai", OPENAI_API_KEY="sk-test")
    )
    assert openai.model_id == "openai:text-embedding-3-small:1536"
    gemini = build_embedding_provider(
        _settings(
            EMBEDDING_PROVIDER="gemini",
            GEMINI_API_KEY="g-test",
            EMBEDDING_MODEL="gemini-embedding-001",
        )
    )
    assert gemini.model_id == "gemini:gemini-embedding-001:1536"
    with pytest.raises(ServiceUnavailableException, match="Unknown"):
        build_embedding_provider(_settings(EMBEDDING_PROVIDER="cohere"))
    with pytest.raises(ServiceUnavailableException, match="API key"):
        build_embedding_provider(
            _settings(EMBEDDING_PROVIDER="openai", OPENAI_API_KEY="")
        )
