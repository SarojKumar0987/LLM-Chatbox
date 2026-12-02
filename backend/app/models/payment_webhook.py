from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import PaymentProvider, WebhookStatus, enum_column
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin


class PaymentWebhook(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "payment_webhooks"
    __table_args__ = (UniqueConstraint("provider", "event_id"),)

    provider: Mapped[PaymentProvider] = mapped_column(enum_column(PaymentProvider))
    event_id: Mapped[str] = mapped_column(String(100))
    event_type: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[WebhookStatus] = mapped_column(
        enum_column(WebhookStatus),
        default=WebhookStatus.RECEIVED,
        server_default="received",
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
