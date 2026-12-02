import uuid
from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Computed,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, DOUBLE_PRECISION, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.models.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.document import Document

EMBEDDING_DIMENSIONS = 1536

if settings.PGVECTOR_ENABLED:
    EMBEDDING_TYPE: Any = Vector(EMBEDDING_DIMENSIONS)
    _VECTOR_INDEXES: tuple[Index, ...] = (
        Index(
            "ix_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )
else:
    EMBEDDING_TYPE = ARRAY(DOUBLE_PRECISION)
    _VECTOR_INDEXES = ()


class DocumentChunk(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """A piece of a document's text with its embedding and a full-text vector (GIN index)
    for hybrid search. Pages are 1-based; None when the format has none.

    With PGVECTOR_ENABLED the embedding is a pgvector column with a cosine HNSW index;
    without it, a plain double precision[] compared by the array_cosine_distance() SQL
    function (exact search, no index)."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "chunk_index"),
        *_VECTOR_INDEXES,
        Index(
            "ix_document_chunks_search_vector",
            "search_vector",
            postgresql_using="gin",
        ),
        Index("ix_document_chunks_content_hash", "content_hash"),
    )

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list[float] | None] = mapped_column(EMBEDDING_TYPE)
    chunk_metadata: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)
    page_start: Mapped[int | None] = mapped_column(Integer)
    page_end: Mapped[int | None] = mapped_column(Integer)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    embedding_model: Mapped[str | None] = mapped_column(String(100))
    search_vector: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed("to_tsvector('simple', content)", persisted=True),
        nullable=True,
    )

    document: Mapped[Document] = relationship(back_populates="chunks")
