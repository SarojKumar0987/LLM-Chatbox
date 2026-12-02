import openai

from app.responses.exceptions import BadGatewayException, GatewayTimeoutException
from app.services.embeddings.base_embedding import (
    EmbeddingKind,
    EmbeddingProvider,
    EmbeddingResult,
)
from app.utils.token_utils import estimate_tokens


class OpenAIEmbeddingProvider(EmbeddingProvider):
    name = "openai"

    def __init__(self, api_key: str, model: str, dimensions: int, timeout: float = 60):
        self.client = openai.AsyncOpenAI(
            api_key=api_key, timeout=timeout, max_retries=0
        )
        self.model = model
        self.dimensions = dimensions

    async def embed(
        self, texts: list[str], kind: EmbeddingKind = EmbeddingKind.DOCUMENT
    ) -> EmbeddingResult:
        try:
            result = await self.client.embeddings.create(
                model=self.model, input=texts, dimensions=self.dimensions
            )
        except openai.APITimeoutError as exc:
            raise GatewayTimeoutException("OpenAI embedding request timed out") from exc
        except openai.OpenAIError as exc:
            raise BadGatewayException("OpenAI embedding request failed") from exc
        vectors = [
            item.embedding for item in sorted(result.data, key=lambda d: d.index)
        ]
        tokens = (
            result.usage.prompt_tokens
            if result.usage
            else sum(estimate_tokens(t) for t in texts)
        )
        return EmbeddingResult(vectors, tokens)
