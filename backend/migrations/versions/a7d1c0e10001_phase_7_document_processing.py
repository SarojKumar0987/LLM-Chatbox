"""phase 7: document processing, integrity and chunk search metadata

- documents: sha256 (unique per user among live documents), storage backend, processing
  stage/progress/run/attempts/error code, page count, metadata, embedding model/dimensions
  /tokens, processed_at, deleted_at (soft delete before secure purge).
- document_chunks: page range, content hash (embedding de-duplication), embedding model,
  and a generated full-text vector (GIN) for hybrid keyword + vector search.

Existing rows are backfilled: stages follow their status, and existing chunks/documents
are recorded as embedded with the currently configured EMBEDDING_MODEL. No data is deleted.

Revision ID: a7d1c0e10001
Revises: 12dc92d6f517
Create Date: 2026-12-01 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "a7d1c0e10001"
down_revision: str | Sequence[str] | None = "12dc92d6f517"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    from app.core.config import settings

    add = op.add_column
    add("documents", sa.Column("sha256", sa.String(length=64), nullable=True))
    add(
        "documents",
        sa.Column(
            "storage_backend",
            sa.String(length=10),
            server_default="local",
            nullable=False,
        ),
    )
    add(
        "documents",
        sa.Column(
            "stage", sa.String(length=20), server_default="queued", nullable=False
        ),
    )
    add(
        "documents",
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
    )
    add(
        "documents",
        sa.Column("processing_run", sa.Integer(), server_default="0", nullable=False),
    )
    add(
        "documents",
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
    )
    add("documents", sa.Column("error_code", sa.String(length=50), nullable=True))
    add("documents", sa.Column("page_count", sa.Integer(), nullable=True))
    add(
        "documents",
        sa.Column("metadata", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    add("documents", sa.Column("embedding_model", sa.String(length=100), nullable=True))
    add("documents", sa.Column("embedding_dimensions", sa.Integer(), nullable=True))
    add(
        "documents",
        sa.Column(
            "embedding_tokens", sa.BigInteger(), server_default="0", nullable=False
        ),
    )
    add(
        "documents",
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
    )
    add("documents", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(
        "ix_documents_status_updated_at", "documents", ["status", "updated_at"]
    )
    op.create_index(
        "uq_documents_user_id_sha256",
        "documents",
        ["user_id", "sha256"],
        unique=True,
        postgresql_where=sa.text("sha256 IS NOT NULL AND deleted_at IS NULL"),
    )

    add("document_chunks", sa.Column("page_start", sa.Integer(), nullable=True))
    add("document_chunks", sa.Column("page_end", sa.Integer(), nullable=True))
    add(
        "document_chunks",
        sa.Column("content_hash", sa.String(length=64), nullable=True),
    )
    add(
        "document_chunks",
        sa.Column("embedding_model", sa.String(length=100), nullable=True),
    )
    add(
        "document_chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple', content)", persisted=True),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_document_chunks_content_hash", "document_chunks", ["content_hash"]
    )
    op.create_index(
        "ix_document_chunks_search_vector",
        "document_chunks",
        ["search_vector"],
        postgresql_using="gin",
    )

    # Backfill existing rows.
    op.execute(
        """
        UPDATE documents SET
            stage = CASE status
                WHEN 'ready' THEN 'done'
                WHEN 'failed' THEN 'failed'
                WHEN 'processing' THEN 'extracting'
                ELSE 'queued' END,
            progress = CASE WHEN status = 'ready' THEN 100 ELSE 0 END,
            processed_at = CASE WHEN status = 'ready' THEN updated_at END
        """
    )
    model = sa.bindparam("model", settings.EMBEDDING_MODEL)
    dims = sa.bindparam("dims", settings.EMBEDDING_DIMENSIONS)
    op.get_bind().execute(
        sa.text(
            "UPDATE document_chunks SET embedding_model = :model "
            "WHERE embedding IS NOT NULL"
        ).bindparams(model)
    )
    op.get_bind().execute(
        sa.text(
            "UPDATE documents SET embedding_model = :model, embedding_dimensions = :dims "
            "WHERE status = 'ready'"
        ).bindparams(model, dims)
    )


def downgrade() -> None:
    op.drop_index("ix_document_chunks_search_vector", table_name="document_chunks")
    op.drop_index("ix_document_chunks_content_hash", table_name="document_chunks")
    for column in (
        "search_vector",
        "embedding_model",
        "content_hash",
        "page_end",
        "page_start",
    ):
        op.drop_column("document_chunks", column)
    op.drop_index(
        "uq_documents_user_id_sha256",
        table_name="documents",
        postgresql_where=sa.text("sha256 IS NOT NULL AND deleted_at IS NULL"),
    )
    op.drop_index("ix_documents_status_updated_at", table_name="documents")
    for column in (
        "deleted_at",
        "processed_at",
        "embedding_tokens",
        "embedding_dimensions",
        "embedding_model",
        "metadata",
        "page_count",
        "error_code",
        "attempts",
        "processing_run",
        "progress",
        "stage",
        "storage_backend",
        "sha256",
    ):
        op.drop_column("documents", column)
