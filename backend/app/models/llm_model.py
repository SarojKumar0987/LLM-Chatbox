import uuid
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.llm_provider import LLMProvider


class LLMModel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "llm_models"
    __table_args__ = (UniqueConstraint("provider_id", "name"),)

    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("llm_providers.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str] = mapped_column(String(100))
    context_window: Mapped[int | None] = mapped_column(Integer)
    max_output_tokens: Mapped[int | None] = mapped_column(Integer)
    input_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), default=0, server_default="0"
    )
    output_price_per_million: Mapped[Decimal] = mapped_column(
        Numeric(12, 6), default=0, server_default="0"
    )
    supports_vision: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    supports_tools: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    supports_temperature: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    default_temperature: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    is_default: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="false"
    )
    settings: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )

    provider: Mapped[LLMProvider] = relationship(back_populates="models")
