from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import StrEnum


class EmbeddingKind(StrEnum):
    DOCUMENT = "document"
    QUERY = "query"


@dataclass(frozen=True)
class EmbeddingResult:
    vectors: list[list[float]]
    input_tokens: int


class EmbeddingProvider(ABC):
    name: str
    model: str
    dimensions: int

    @property
    def model_id(self) -> str:
        """Identifier stored with every vector: provider, model and dimensions. Vectors
        are only compared with vectors of the same model_id."""
        return f"{self.name}:{self.model}:{self.dimensions}"

    @abstractmethod
    async def embed(
        self, texts: list[str], kind: EmbeddingKind = EmbeddingKind.DOCUMENT
    ) -> EmbeddingResult:
        """One request for up to a batch of texts (EmbeddingService does the batching,
        retries and timeouts). Provider errors raise BadGateway/GatewayTimeout."""
