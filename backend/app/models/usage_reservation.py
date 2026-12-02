import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.mixins import CreatedAtMixin, UUIDPrimaryKeyMixin


class UsageReservation(UUIDPrimaryKeyMixin, CreatedAtMixin, Base):
    """Usage held for a generation in progress.

    Limit checks count these on top of daily_usage, so parallel requests can't
    overshoot a limit. Each one expires, so a crashed worker can't lock a user out.
    """

    __tablename__ = "usage_reservations"
    __table_args__ = (
        Index("ix_usage_reservations_user_id_expires_at", "user_id", "expires_at"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    usage_date: Mapped[date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20), default="chat", server_default="chat")
    message_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    tokens: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    cost: Mapped[Decimal] = mapped_column(Numeric(12, 6), default=0, server_default="0")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
