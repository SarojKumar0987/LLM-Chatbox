"""Embedding generation on top of a provider: batching, timeouts, retries with exponential
backoff, token counting and dimension checks (vectors must fit the pgvector column)."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app.core.config import settings
from app.core.logger import get_logger
from app.models.document_chunk import EMBEDDING_DIMENSIONS
from app.responses.exceptions import (
    BadGatewayException,
    GatewayTimeoutException,
    ServiceUnavailableException,
)
from app.services.embeddings.base_embedding import (
    EmbeddingKind,
    EmbeddingProvider,
    EmbeddingResult,
)

logger = get_logger(__name__)
RETRYABLE = (BadGatewayException, GatewayTimeoutException)


@dataclass(frozen=True)
class EmbeddingBatch:
    vectors: list[list[float]]
    input_tokens: int
    model_id: str


class EmbeddingService:
    def __init__(
        self,
        provider: EmbeddingProvider,
        *,
        batch_size: int | None = None,
        timeout: float | None = None,
        max_retries: int | None = None,
        backoff_seconds: float = 0.5,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self.provider = provider
        self.batch_size = batch_size or settings.EMBEDDING_BATCH_SIZE
        self.timeout = timeout or settings.EMBEDDING_TIMEOUT_SECONDS
        self.max_retries = (
            settings.EMBEDDING_MAX_RETRIES if max_retries is None else max_retries
        )
        self.backoff_seconds = backoff_seconds
        self.sleep = sleep
        if provider.dimensions != EMBEDDING_DIMENSIONS:
            raise ServiceUnavailableException(
                f"The embedding model has {provider.dimensions} dimensions but the "
                f"database stores {EMBEDDING_DIMENSIONS}"
            )

    @property
    def model_id(self) -> str:
        return self.provider.model_id

    async def _call(self, texts: list[str], kind: EmbeddingKind) -> EmbeddingResult:
        attempt = 0
        while True:
            try:
                result = await asyncio.wait_for(
                    self.provider.embed(texts, kind), self.timeout
                )
            except TimeoutError:
                error: Exception = GatewayTimeoutException(
                    "Embedding request timed out"
                )
            except RETRYABLE as exc:
                error = exc
            else:
                self._check(result, len(texts))
                return result
            if attempt >= self.max_retries:
                raise error
            attempt += 1
            delay = self.backoff_seconds * 2 ** (attempt - 1)
            logger.warning(
                "embedding_retry",
                extra={"attempt": attempt, "error": type(error).__name__},
            )
            await self.sleep(delay)

    def _check(self, result: EmbeddingResult, expected: int) -> None:
        if len(result.vectors) != expected:
            raise BadGatewayException("The embedding provider returned too few vectors")
        for vector in result.vectors:
            if len(vector) != EMBEDDING_DIMENSIONS:
                raise BadGatewayException(
                    f"The embedding provider returned {len(vector)} dimensions, "
                    f"expected {EMBEDDING_DIMENSIONS}"
                )

    async def embed_documents(self, texts: list[str]) -> EmbeddingBatch:
        vectors: list[list[float]] = []
        tokens = 0
        for start in range(0, len(texts), self.batch_size):
            result = await self._call(
                texts[start : start + self.batch_size], EmbeddingKind.DOCUMENT
            )
            vectors.extend(result.vectors)
            tokens += result.input_tokens
        return EmbeddingBatch(vectors, tokens, self.model_id)

    async def embed_query(self, text: str) -> EmbeddingBatch:
        result = await self._call([text], EmbeddingKind.QUERY)
        return EmbeddingBatch(result.vectors, result.input_tokens, self.model_id)
