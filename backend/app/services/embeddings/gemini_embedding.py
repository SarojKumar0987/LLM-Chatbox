from typing import cast

from google import genai
from google.genai import errors, types

from app.responses.exceptions import BadGatewayException
from app.services.embeddings.base_embedding import (
    EmbeddingKind,
    EmbeddingProvider,
    EmbeddingResult,
)
from app.utils.token_utils import estimate_tokens

TASK_TYPES = {
    EmbeddingKind.DOCUMENT: "RETRIEVAL_DOCUMENT",
    EmbeddingKind.QUERY: "RETRIEVAL_QUERY",
}


class GeminiEmbeddingProvider(EmbeddingProvider):
    name = "gemini"

    def __init__(self, api_key: str, model: str, dimensions: int, timeout: float = 60):
        self.client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=int(timeout * 1000)),
        )
        self.model = model
        self.dimensions = dimensions

    async def embed(
        self, texts: list[str], kind: EmbeddingKind = EmbeddingKind.DOCUMENT
    ) -> EmbeddingResult:
        config = types.EmbedContentConfig(
            output_dimensionality=self.dimensions, task_type=TASK_TYPES[kind]
        )
        try:
            result = await self.client.aio.models.embed_content(
                model=self.model,
                contents=cast("types.ContentListUnionDict", texts),
                config=config,
            )
        except errors.APIError as exc:
            raise BadGatewayException("Gemini embedding request failed") from exc
        vectors = [list(e.values or []) for e in result.embeddings or []]
        return EmbeddingResult(vectors, sum(estimate_tokens(t) for t in texts))
