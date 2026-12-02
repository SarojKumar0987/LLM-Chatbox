"""The vector store: pgvector in the app's PostgreSQL, through the chunk repository.

Searches are always scoped to one user's live, ready documents embedded with the current
model (see DocumentChunkRepository), optionally to chosen documents and metadata.
Hybrid search merges vector and keyword (full-text) results with reciprocal rank fusion.
"""

import uuid
from dataclasses import replace

from app.core.config import settings
from app.repositories.document_chunk_repository import (
    ChunkMatch,
    DocumentChunkRepository,
    SearchFilters,
)

RRF_K = 60


def fuse(vector: list[ChunkMatch], keyword: list[ChunkMatch]) -> list[ChunkMatch]:
    scores: dict[uuid.UUID, float] = {}
    by_id: dict[uuid.UUID, ChunkMatch] = {}
    for ranked in (vector, keyword):
        for position, match in enumerate(ranked):
            scores[match.chunk_id] = scores.get(match.chunk_id, 0.0) + 1 / (
                RRF_K + position + 1
            )
            known = by_id.get(match.chunk_id)
            by_id[match.chunk_id] = (
                replace(known, keyword_rank=max(known.keyword_rank, match.keyword_rank))
                if known
                else match
            )
    return [by_id[i] for i in sorted(scores, key=lambda i: scores[i], reverse=True)]


class VectorStore:
    def __init__(self, chunks: DocumentChunkRepository):
        self.chunks = chunks

    async def search(
        self,
        user_id: uuid.UUID,
        query: str,
        embedding: list[float],
        model: str,
        *,
        top_k: int,
        min_score: float,
        filters: SearchFilters,
        hybrid: bool,
    ) -> list[ChunkMatch]:
        candidates = max(top_k, settings.RAG_CANDIDATES)
        vector = await self.chunks.vector_search(
            user_id, embedding, model, candidates, filters, settings.RAG_HNSW_EF_SEARCH
        )
        if hybrid:
            keyword = await self.chunks.keyword_search(
                user_id, query, embedding, model, candidates, filters
            )
            ranked = fuse(vector, keyword)
        else:
            ranked = vector
        kept = [m for m in ranked if m.score >= min_score or m.keyword_rank > 0]
        return kept[:top_k]

    async def sample(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID], limit: int
    ) -> list[ChunkMatch]:
        if not document_ids:
            return []
        per_document = max(limit // len(document_ids), 1)
        return await self.chunks.spread_for_documents(
            user_id, document_ids, per_document
        )
