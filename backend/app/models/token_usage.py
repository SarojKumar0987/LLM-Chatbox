import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin

USAGE_REPLY = "reply"
USAGE_TITLE = "title"
USAGE_EMBEDDING = "embedding"
USAGE_QUERY_EMBEDDING = "query_embedding"


class TokenUsage(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """One LLM call's tokens and cost. At most one row per (message, usage_type), so a
    retried save can't bill a reply twice."""

    __tablename__ = "token_usage"
    __table_args__ = (
        Index("ix_token_usage_user_id_created_at", "user_id", "created_at"),
        Index("ix_token_usage_subscription_id", "subscription_id"),
        Index("ix_token_usage_created_at", "created_at"),
        Index(
            "uq_token_usage_message_id_usage_type",
            "message_id",
            "usage_type",
            unique=True,
            postgresql_where=text("message_id IS NOT NULL"),
        ),
        Index(
            "uq_token_usage_idempotency_key",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    conversation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL")
    )
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("messages.id", ondelete="SET NULL")
    )
    model_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("llm_models.id", ondelete="SET NULL")
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL")
    )
    usage_type: Mapped[str] = mapped_column(
        String(20), default=USAGE_REPLY, server_default=USAGE_REPLY
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(150))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    output_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=0, server_default="0")
