"""document_chunks: storage of chunks and the vector / keyword searches.

Tenant isolation: every search joins documents and requires documents.user_id = the
caller, a live (not deleted) READY document, and chunks embedded with the current
embedding model, so a vector can only ever match the caller's own compatible chunks.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, cast

from sqlalchemy import CursorResult, and_, delete, func, select, text, update
from sqlalchemy import cast as sql_cast
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION, distinct_on

from app.core.config import settings
from app.models import Document, DocumentChunk
from app.models.enums import DocumentStatus
from app.repositories.base_repository import BaseRepository


@dataclass
class ChunkMatch:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    file_name: str
    content: str
    score: float
    chunk_index: int = 0
    page_start: int | None = None
    page_end: int | None = None
    keyword_rank: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


def cosine_distance(embedding: list[float]) -> Any:
    if settings.PGVECTOR_ENABLED:
        return DocumentChunk.embedding.cosine_distance(embedding)
    return func.array_cosine_distance(
        DocumentChunk.embedding, sql_cast(embedding, ARRAY(DOUBLE_PRECISION))
    )


@dataclass(frozen=True)
class SearchFilters:
    document_ids: list[uuid.UUID] | None = None
    content_types: list[str] | None = None
    page_from: int | None = None
    page_to: int | None = None
    metadata: dict[str, Any] | None = None


class DocumentChunkRepository(BaseRepository[DocumentChunk]):
    model = DocumentChunk

    async def delete_for_document(self, document_id: uuid.UUID) -> int:
        result = await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
        )
        return cast("CursorResult[Any]", result).rowcount or 0

    async def embeddings_by_hash(
        self, document_id: uuid.UUID, model: str
    ) -> dict[str, list[float]]:
        stmt = select(DocumentChunk.content_hash, DocumentChunk.embedding).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.embedding_model == model,
            DocumentChunk.embedding.is_not(None),
            DocumentChunk.content_hash.is_not(None),
        )
        rows = cast(
            "Sequence[tuple[str, list[float]]]",
            (await self.session.execute(stmt)).all(),
        )
        return {h: list(v) for h, v in rows}

    async def reusable_embeddings(
        self, user_id: uuid.UUID, hashes: list[str], model: str
    ) -> dict[str, list[float]]:
        if not hashes:
            return {}
        stmt = (
            select(DocumentChunk.content_hash, DocumentChunk.embedding)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.user_id == user_id,
                Document.deleted_at.is_(None),
                DocumentChunk.content_hash.in_(hashes),
                DocumentChunk.embedding_model == model,
                DocumentChunk.embedding.is_not(None),
            )
            .ext(distinct_on(DocumentChunk.content_hash))
        )
        rows = cast(
            "Sequence[tuple[str, list[float]]]",
            (await self.session.execute(stmt)).all(),
        )
        return {h: list(v) for h, v in rows}

    async def without_embedding(
        self, document_id: uuid.UUID, limit: int
    ) -> list[DocumentChunk]:
        stmt = (
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == document_id,
                DocumentChunk.embedding.is_(None),
            )
            .order_by(DocumentChunk.chunk_index)
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def count_without_embedding(self, document_id: uuid.UUID) -> tuple[int, int]:
        stmt = select(
            func.count(), func.coalesce(func.sum(DocumentChunk.token_count), 0)
        ).where(
            DocumentChunk.document_id == document_id,
            DocumentChunk.embedding.is_(None),
        )
        count, tokens = (await self.session.execute(stmt)).one()
        return int(count), int(cast(int, tokens))

    async def set_embedding(
        self, chunk_id: uuid.UUID, vector: list[float], model: str
    ) -> None:
        await self.session.execute(
            update(DocumentChunk)
            .where(DocumentChunk.id == chunk_id)
            .values(embedding=vector, embedding_model=model)
        )

    async def count_for_document(self, document_id: uuid.UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(DocumentChunk)
                .where(DocumentChunk.document_id == document_id)
            )
            or 0
        )

    @staticmethod
    def _scope(user_id: uuid.UUID, model: str, filters: SearchFilters) -> list[Any]:
        conditions: list[Any] = [
            Document.user_id == user_id,
            Document.deleted_at.is_(None),
            Document.status == DocumentStatus.READY,
            DocumentChunk.embedding.is_not(None),
            DocumentChunk.embedding_model == model,
        ]
        if filters.document_ids is not None:
            conditions.append(Document.id.in_(filters.document_ids))
        if filters.content_types:
            conditions.append(Document.content_type.in_(filters.content_types))
        if filters.page_from is not None:
            conditions.append(DocumentChunk.page_end >= filters.page_from)
        if filters.page_to is not None:
            conditions.append(DocumentChunk.page_start <= filters.page_to)
        if filters.metadata:
            conditions.append(DocumentChunk.chunk_metadata.contains(filters.metadata))
        return conditions

    def _match(self, row: Any, score: float, keyword_rank: float = 0.0) -> ChunkMatch:
        chunk, file_name = row[0], row[1]
        return ChunkMatch(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            file_name=file_name,
            content=chunk.content,
            score=score,
            chunk_index=chunk.chunk_index,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            keyword_rank=keyword_rank,
            metadata=dict(chunk.chunk_metadata or {}),
        )

    async def vector_search(
        self,
        user_id: uuid.UUID,
        embedding: list[float],
        model: str,
        limit: int,
        filters: SearchFilters,
        ef_search: int = 100,
    ) -> list[ChunkMatch]:
        """Nearest chunks by cosine distance (HNSW index; iterative scans keep recall up
        when the user/document filters remove most neighbours)."""
        if settings.PGVECTOR_ENABLED:
            await self.session.execute(
                text(f"SET LOCAL hnsw.ef_search = {int(ef_search)}")
            )
            await self.session.execute(
                text("SET LOCAL hnsw.iterative_scan = relaxed_order")
            )
        distance = cosine_distance(embedding)
        stmt = (
            select(DocumentChunk, Document.file_name, distance)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(*self._scope(user_id, model, filters))
            .order_by(distance)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [self._match(r, 1 - float(r[2])) for r in rows]

    async def keyword_search(
        self,
        user_id: uuid.UUID,
        query: str,
        embedding: list[float],
        model: str,
        limit: int,
        filters: SearchFilters,
    ) -> list[ChunkMatch]:
        words = [
            w for w in "".join(c if c.isalnum() else " " for c in query).split() if w
        ]
        if not words:
            return []
        tsquery = func.to_tsquery("simple", " | ".join(w.lower() for w in words[:32]))
        rank = func.ts_rank_cd(DocumentChunk.search_vector, tsquery)
        distance = cosine_distance(embedding)
        stmt = (
            select(DocumentChunk, Document.file_name, distance, rank)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                and_(
                    *self._scope(user_id, model, filters),
                    DocumentChunk.search_vector.op("@@")(tsquery),
                )
            )
            .order_by(rank.desc())
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [self._match(r, 1 - float(r[2]), float(r[3])) for r in rows]

    async def spread_for_documents(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID], per_document: int
    ) -> list[ChunkMatch]:
        numbered = (
            select(
                DocumentChunk.id.label("id"),
                func.row_number()
                .over(
                    partition_by=DocumentChunk.document_id,
                    order_by=DocumentChunk.chunk_index,
                )
                .label("n"),
                func.count()
                .over(partition_by=DocumentChunk.document_id)
                .label("total"),
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                Document.user_id == user_id,
                Document.id.in_(document_ids),
                Document.deleted_at.is_(None),
                Document.status == DocumentStatus.READY,
            )
            .subquery()
        )
        step = func.greatest(numbered.c.total / per_document, 1)
        picked = select(numbered.c.id).where(
            (numbered.c.n - 1) % step == 0, numbered.c.n <= numbered.c.total
        )
        stmt = (
            select(DocumentChunk, Document.file_name)
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(DocumentChunk.id.in_(picked))
            .order_by(Document.created_at, DocumentChunk.chunk_index)
        )
        rows = (await self.session.execute(stmt)).all()
        return [self._match(r, 1.0) for r in rows]
