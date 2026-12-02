"""phase 7: conversation_documents (documents attached to a conversation)

Revision ID: a7d1c0e10002
Revises: a7d1c0e10001
Create Date: 2026-12-01 09:00:01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7d1c0e10002"
down_revision: str | Sequence[str] | None = "a7d1c0e10001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conversation_documents",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_conversation_documents_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_conversation_documents_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversation_documents")),
        sa.UniqueConstraint(
            "conversation_id",
            "document_id",
            name=op.f("uq_conversation_documents_conversation_id_document_id"),
        ),
    )
    op.create_index(
        "ix_conversation_documents_conversation_id",
        "conversation_documents",
        ["conversation_id"],
    )
    op.create_index(
        "ix_conversation_documents_document_id",
        "conversation_documents",
        ["document_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_conversation_documents_document_id", table_name="conversation_documents"
    )
    op.drop_index(
        "ix_conversation_documents_conversation_id", table_name="conversation_documents"
    )
    op.drop_table("conversation_documents")
