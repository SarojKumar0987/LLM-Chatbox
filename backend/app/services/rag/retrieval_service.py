"""Retrieval: embed the question with the documents' model, search the user's chunks,
rank them (hybrid fusion, then relevance), drop near-duplicates."""

import uuid
from dataclasses import dataclass, field

from app.core.config import settings
from app.repositories.document_chunk_repository import ChunkMatch, SearchFilters
from app.services.rag.embedding_service import EmbeddingService
from app.services.rag.vector_store import VectorStore
from app.utils.file_hash import sha256_text


@dataclass
class RetrievalResult:
    matches: list[ChunkMatch] = field(default_factory=list)
    query_tokens: int = 0
    model_id: str | None = None


def deduplicate(matches: list[ChunkMatch]) -> list[ChunkMatch]:
    seen: set[str] = set()
    kept = []
    for match in matches:
        key = sha256_text(" ".join(match.content.split()).lower())
        if key not in seen:
            seen.add(key)
            kept.append(match)
    return kept


class RetrievalService:
    def __init__(self, embeddings: EmbeddingService, store: VectorStore):
        self.embeddings = embeddings
        self.store = store

    async def retrieve(
        self,
        user_id: uuid.UUID,
        question: str,
        filters: SearchFilters,
        *,
        top_k: int | None = None,
        min_score: float | None = None,
        hybrid: bool | None = None,
    ) -> RetrievalResult:
        if filters.document_ids is not None and not filters.document_ids:
            return RetrievalResult()
        batch = await self.embeddings.embed_query(question)
        matches = await self.store.search(
            user_id,
            question,
            batch.vectors[0],
            batch.model_id,
            top_k=top_k or settings.RAG_TOP_K,
            min_score=settings.RAG_MIN_SCORE if min_score is None else min_score,
            filters=filters,
            hybrid=settings.RAG_HYBRID_SEARCH if hybrid is None else hybrid,
        )
        return RetrievalResult(deduplicate(matches), batch.input_tokens, batch.model_id)

    async def sample(
        self,
        user_id: uuid.UUID,
        document_ids: list[uuid.UUID],
        limit: int | None = None,
    ) -> list[ChunkMatch]:
        return await self.store.sample(
            user_id, document_ids, limit or settings.RAG_SUMMARY_MAX_CHUNKS
        )
