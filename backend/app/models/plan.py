from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.enums import BillingInterval, enum_column
from app.models.mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.llm_model import LLMModel
    from app.models.plan_feature import PlanFeature


class Plan(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "plans"

    code: Mapped[str] = mapped_column(String(50), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), default=0, server_default="0"
    )
    currency: Mapped[str] = mapped_column(
        String(3), default="INR", server_default="INR"
    )
    billing_interval: Mapped[BillingInterval] = mapped_column(
        enum_column(BillingInterval, length=10),
        default=BillingInterval.MONTH,
        server_default="month",
    )
    monthly_token_limit: Mapped[int | None] = mapped_column(BigInteger)
    monthly_cost_limit: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    daily_message_limit: Mapped[int | None] = mapped_column(Integer)
    daily_token_limit: Mapped[int | None] = mapped_column(BigInteger)
    razorpay_plan_id: Mapped[str | None] = mapped_column(String(100))
    stripe_price_id: Mapped[str | None] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true"
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    features: Mapped[list[PlanFeature]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", passive_deletes=True
    )
    models: Mapped[list[LLMModel]] = relationship(secondary="plan_models")
