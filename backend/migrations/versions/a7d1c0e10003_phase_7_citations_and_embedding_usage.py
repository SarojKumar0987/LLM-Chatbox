"""phase 7: citation snapshots, embedding usage tracking, document plan features

- message_sources: document_id, file_name, page range and snippet, so citations survive
  document deletion. Existing sources are backfilled from their chunks.
- token_usage: document_id and an idempotency key (unique) for embedding records.
- usage_reservations.kind: "chat" (existing rows) or "embedding".
- plan_features: max_storage_mb and monthly_embedding_tokens for the paid plans
  (monthly, yearly) where missing. Existing values are never changed.

Revision ID: a7d1c0e10003
Revises: a7d1c0e10002
Create Date: 2026-12-01 09:00:02
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7d1c0e10003"
down_revision: str | Sequence[str] | None = "a7d1c0e10002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAID_PLAN_FEATURES = {
    "monthly": {"max_storage_mb": "1024", "monthly_embedding_tokens": "2000000"},
    "yearly": {"max_storage_mb": "5120", "monthly_embedding_tokens": "10000000"},
}


def upgrade() -> None:
    op.add_column("message_sources", sa.Column("document_id", sa.Uuid(), nullable=True))
    op.add_column(
        "message_sources", sa.Column("file_name", sa.String(length=255), nullable=True)
    )
    op.add_column(
        "message_sources", sa.Column("page_start", sa.Integer(), nullable=True)
    )
    op.add_column("message_sources", sa.Column("page_end", sa.Integer(), nullable=True))
    op.add_column("message_sources", sa.Column("snippet", sa.Text(), nullable=True))
    op.create_index(
        "ix_message_sources_document_id", "message_sources", ["document_id"]
    )
    op.create_foreign_key(
        op.f("fk_message_sources_document_id_documents"),
        "message_sources",
        "documents",
        ["document_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.execute(
        """
        UPDATE message_sources ms SET
            document_id = d.id,
            file_name = d.file_name,
            snippet = left(c.content, 300)
        FROM document_chunks c JOIN documents d ON d.id = c.document_id
        WHERE ms.chunk_id = c.id
        """
    )

    op.add_column("token_usage", sa.Column("document_id", sa.Uuid(), nullable=True))
    op.add_column(
        "token_usage",
        sa.Column("idempotency_key", sa.String(length=150), nullable=True),
    )
    op.create_index("ix_token_usage_document_id", "token_usage", ["document_id"])
    op.create_index(
        "uq_token_usage_idempotency_key",
        "token_usage",
        ["idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.create_foreign_key(
        op.f("fk_token_usage_document_id_documents"),
        "token_usage",
        "documents",
        ["document_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column(
        "usage_reservations",
        sa.Column("kind", sa.String(length=20), server_default="chat", nullable=False),
    )

    bind = op.get_bind()
    for code, features in PAID_PLAN_FEATURES.items():
        for key, value in features.items():
            bind.execute(
                sa.text(
                    """
                    INSERT INTO plan_features (id, plan_id, key, value, created_at, updated_at)
                    SELECT gen_random_uuid(), p.id, CAST(:key AS varchar), CAST(:value AS varchar),
                           now(), now()
                    FROM plans p
                    WHERE p.code = CAST(:code AS varchar)
                      AND NOT EXISTS (
                        SELECT 1 FROM plan_features f
                        WHERE f.plan_id = p.id AND f.key = CAST(:key AS varchar)
                      )
                    """
                ),
                {"code": code, "key": key, "value": value},
            )


def downgrade() -> None:
    # The plan features added above are kept (they're data an admin may have edited).
    op.drop_column("usage_reservations", "kind")
    op.drop_constraint(
        op.f("fk_token_usage_document_id_documents"), "token_usage", type_="foreignkey"
    )
    op.drop_index(
        "uq_token_usage_idempotency_key",
        table_name="token_usage",
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )
    op.drop_index("ix_token_usage_document_id", table_name="token_usage")
    op.drop_column("token_usage", "idempotency_key")
    op.drop_column("token_usage", "document_id")
    op.drop_constraint(
        op.f("fk_message_sources_document_id_documents"),
        "message_sources",
        type_="foreignkey",
    )
    op.drop_index("ix_message_sources_document_id", table_name="message_sources")
    for column in ("snippet", "page_end", "page_start", "file_name", "document_id"):
        op.drop_column("message_sources", column)
