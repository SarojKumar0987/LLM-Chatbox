import uuid
from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import PaymentProvider, PaymentPurpose, PaymentStatus, enum_column
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.payment_attempt import PaymentAttempt
    from app.models.refund import Refund


class Payment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("provider", "provider_payment_id"),
        Index(
            "uq_payments_subscription_id_open",
            "subscription_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'processing')"),
        ),
        Index(
            "uq_payments_user_id_idempotency_key",
            "user_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("subscriptions.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[PaymentProvider] = mapped_column(enum_column(PaymentProvider))
    purpose: Mapped[PaymentPurpose] = mapped_column(
        enum_column(PaymentPurpose), default=PaymentPurpose.NEW, server_default="new"
    )
    provider_order_id: Mapped[str | None] = mapped_column(String(100), index=True)
    provider_payment_id: Mapped[str | None] = mapped_column(String(100))
    amount: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    base_amount: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    tax_amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=0, server_default="0"
    )
    tax_rate: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), default=0, server_default="0"
    )
    amount_refunded: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=0, server_default="0"
    )
    currency: Mapped[str] = mapped_column(
        String(3), default="INR", server_default="INR"
    )
    status: Mapped[PaymentStatus] = mapped_column(
        enum_column(PaymentStatus), index=True
    )
    method: Mapped[str | None] = mapped_column(String(30))
    environment: Mapped[str] = mapped_column(
        String(10), default="test", server_default="test"
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(100))
    failure_reason: Mapped[str | None] = mapped_column(Text)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    attempts: Mapped[list[PaymentAttempt]] = relationship(
        back_populates="payment",
        order_by="PaymentAttempt.created_at",
        passive_deletes=True,
    )
    refunds: Mapped[list[Refund]] = relationship(
        back_populates="payment", order_by="Refund.created_at", passive_deletes=True
    )
