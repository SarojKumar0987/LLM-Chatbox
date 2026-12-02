import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, computed_field, field_validator

from app.models.enums import (
    BillingInterval,
    InvoiceKind,
    InvoiceStatus,
    PaymentAttemptStatus,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
    RefundStatus,
    SubscriptionStatus,
)
from app.schemas.response_schema import ORMModel

BOOLEAN_FEATURES = {"document_upload", "rag", "priority_support"}
INTEGER_FEATURES = {"max_documents", "max_file_size_mb"}


def _validate_features(features: dict[str, Any] | None) -> dict[str, str] | None:
    if features is None:
        return None
    out: dict[str, str] = {}
    for key, value in features.items():
        if not key or len(key) > 100:
            raise ValueError("Feature keys must be 1-100 characters")
        if key in BOOLEAN_FEATURES:
            text = str(value).lower()
            if text not in ("true", "false"):
                raise ValueError(f"Feature '{key}' must be true or false")
            out[key] = text
        elif key in INTEGER_FEATURES:
            try:
                number = int(str(value))
            except ValueError as exc:
                raise ValueError(f"Feature '{key}' must be a whole number") from exc
            if number < 0:
                raise ValueError(f"Feature '{key}' can't be negative")
            out[key] = str(number)
        else:
            out[key] = str(value)[:255]
    return out


class PlanOut(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str | None
    price: Decimal
    currency: str
    billing_interval: BillingInterval
    validity: str
    daily_message_limit: int | None
    daily_token_limit: int | None
    monthly_token_limit: int | None
    monthly_cost_limit: Decimal | None = None
    features: dict[str, str]
    model_ids: list[uuid.UUID]
    providers: list[str]
    is_active: bool
    sort_order: int


class _PlanFields(BaseModel):
    @field_validator("features", mode="before", check_fields=False)
    @classmethod
    def _features(cls, value: Any) -> Any:
        return _validate_features(value)


class PlanCreate(_PlanFields):
    code: str = Field(pattern=r"^[a-z0-9_]{2,50}$")
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    price: Decimal = Field(ge=0, max_digits=10, decimal_places=2)
    currency: str = Field("INR", pattern=r"^[A-Z]{3}$")
    billing_interval: BillingInterval = BillingInterval.MONTH
    daily_message_limit: int | None = Field(None, ge=0)
    daily_token_limit: int | None = Field(None, ge=0)
    monthly_token_limit: int | None = Field(None, ge=0)
    monthly_cost_limit: Decimal | None = Field(
        None,
        ge=0,
        max_digits=12,
        decimal_places=2,
        description="LLM API cost cap per billing period",
    )
    features: dict[str, Any] = {}
    model_ids: list[uuid.UUID] = []
    provider_names: list[str] = Field(
        default_factory=list, description="Allow every model of these providers"
    )
    is_active: bool = True
    sort_order: int = 0


class PlanUpdate(_PlanFields):
    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = None
    price: Decimal | None = Field(None, ge=0, max_digits=10, decimal_places=2)
    currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    billing_interval: BillingInterval | None = None
    daily_message_limit: int | None = Field(None, ge=0)
    daily_token_limit: int | None = Field(None, ge=0)
    monthly_token_limit: int | None = Field(None, ge=0)
    monthly_cost_limit: Decimal | None = Field(
        None, ge=0, max_digits=12, decimal_places=2
    )
    features: dict[str, Any] | None = None
    model_ids: list[uuid.UUID] | None = None
    provider_names: list[str] | None = None
    sort_order: int | None = None


class PlanSummary(ORMModel):
    id: uuid.UUID
    code: str
    name: str
    billing_interval: BillingInterval


class SubscriptionOut(ORMModel):
    id: uuid.UUID
    plan: PlanSummary
    status: SubscriptionStatus
    provider: PaymentProvider | None
    price: Decimal | None
    currency: str | None
    billing_interval: BillingInterval | None
    current_period_start: datetime | None
    current_period_end: datetime | None
    auto_renew: bool
    cancel_at_period_end: bool
    canceled_at: datetime | None
    ended_at: datetime | None
    end_reason: str | None
    scheduled_plan_id: uuid.UUID | None
    renews_subscription_id: uuid.UUID | None
    created_at: datetime

    @computed_field  # type: ignore[prop-decorator]
    @property
    def is_unlimited(self) -> bool:
        return (
            self.status == SubscriptionStatus.ACTIVE and self.current_period_end is None
        )

    @computed_field  # type: ignore[prop-decorator]
    @property
    def remaining_days(self) -> int | None:
        if self.current_period_end is None or self.status not in (
            SubscriptionStatus.ACTIVE,
            SubscriptionStatus.PAST_DUE,
        ):
            return None
        seconds = (self.current_period_end - datetime.now(UTC)).total_seconds()
        return max(int(seconds // 86400), 0)


class SubscriptionDetail(SubscriptionOut):
    plan_snapshot: dict[str, Any] | None


class PlanChangeRequest(BaseModel):
    plan_id: uuid.UUID


class PlanChangeOut(BaseModel):
    action: Literal["pending_payment", "scheduled", "unchanged"]
    subscription: SubscriptionOut


class CancelRequest(BaseModel):
    immediately: bool = False


class AutoRenewUpdate(BaseModel):
    auto_renew: bool


class CheckoutRequest(BaseModel):
    plan_id: uuid.UUID
    provider: PaymentProvider
    auto_renew: bool = Field(
        False,
        description="Set up a mandate (UPI Autopay / card / e-mandate) for automatic renewal",
    )


class RenewalCheckoutRequest(BaseModel):
    provider: PaymentProvider
    auto_renew: bool = False


class RetryPaymentRequest(BaseModel):
    provider: PaymentProvider | None = None
    auto_renew: bool | None = None


class CheckoutResponse(BaseModel):
    payment_id: uuid.UUID
    attempt_id: uuid.UUID
    subscription_id: uuid.UUID
    provider: PaymentProvider
    order_id: str
    status: PaymentStatus
    recurring: bool
    amount: Decimal
    base_amount: Decimal
    tax_amount: Decimal
    tax_rate: Decimal
    currency: str
    client_data: dict[
        str, Any
    ]  # what the frontend needs to open checkout; contains no secrets


class RazorpayVerifyRequest(BaseModel):
    """The values Razorpay Checkout's handler returns. Only used to look up and verify the
    payment server-side; the payment's status and amount are fetched from Razorpay."""

    razorpay_payment_id: str = Field(max_length=100)
    razorpay_signature: str = Field(max_length=200)
    razorpay_order_id: str | None = Field(None, max_length=100)
    razorpay_subscription_id: str | None = Field(None, max_length=100)

    @property
    def order_id(self) -> str:
        if not (self.razorpay_order_id or self.razorpay_subscription_id):
            raise ValueError(
                "razorpay_order_id or razorpay_subscription_id is required"
            )
        return self.razorpay_order_id or self.razorpay_subscription_id or ""


class StripeConfirmRequest(BaseModel):
    session_id: str = Field(max_length=200)


class PaymentAttemptOut(ORMModel):
    id: uuid.UUID
    provider: PaymentProvider
    provider_order_id: str
    provider_payment_id: str | None
    recurring: bool
    amount: Decimal
    currency: str
    status: PaymentAttemptStatus
    failure_reason: str | None
    expires_at: datetime | None
    created_at: datetime


class RefundOut(ORMModel):
    id: uuid.UUID
    payment_id: uuid.UUID
    provider: PaymentProvider
    provider_refund_id: str | None
    amount: Decimal
    currency: str
    reason: str | None
    status: RefundStatus
    failure_reason: str | None
    credit_note_id: uuid.UUID | None
    initiated_by_id: uuid.UUID | None
    processed_at: datetime | None
    created_at: datetime


class PaymentOut(ORMModel):
    id: uuid.UUID
    subscription_id: uuid.UUID | None
    provider: PaymentProvider
    purpose: PaymentPurpose
    provider_order_id: str | None
    provider_payment_id: str | None
    amount: Decimal
    base_amount: Decimal | None
    tax_amount: Decimal
    tax_rate: Decimal
    amount_refunded: Decimal
    currency: str
    status: PaymentStatus
    method: str | None
    environment: str
    failure_reason: str | None
    paid_at: datetime | None
    created_at: datetime


class PaymentDetail(PaymentOut):
    attempts: list[PaymentAttemptOut]
    refunds: list[RefundOut]


class AdminPaymentOut(PaymentOut):
    user_id: uuid.UUID


class RefundCreate(BaseModel):
    amount: Decimal | None = Field(
        None,
        gt=0,
        max_digits=10,
        decimal_places=2,
        description="Omit for a full refund of what's left",
    )
    reason: str | None = Field(None, max_length=500)


class InvoiceOut(ORMModel):
    id: uuid.UUID
    kind: InvoiceKind
    invoice_number: str
    payment_id: uuid.UUID | None
    subscription_id: uuid.UUID | None
    original_invoice_id: uuid.UUID | None
    amount: Decimal
    tax_amount: Decimal
    tax_rate: Decimal
    total_amount: Decimal
    currency: str
    status: InvoiceStatus
    payment_reference: str | None
    customer: dict[str, Any] | None
    seller: dict[str, Any] | None
    details: dict[str, Any] | None
    issued_at: datetime | None
    created_at: datetime


class BillingProfileIn(BaseModel):
    legal_name: str | None = Field(None, max_length=255)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=20, pattern=r"^\+?[0-9 ()-]{6,20}$")
    address_line1: str | None = Field(None, max_length=255)
    address_line2: str | None = Field(None, max_length=255)
    city: str | None = Field(None, max_length=100)
    state: str | None = Field(None, max_length=100)
    postal_code: str | None = Field(None, max_length=20)
    country: str = Field("IN", pattern=r"^[A-Z]{2}$")
    gstin: str | None = Field(
        None, pattern=r"^[0-9]{2}[A-Z0-9]{13}$", description="15-character GSTIN"
    )


class BillingProfileOut(BillingProfileIn, ORMModel):
    updated_at: datetime | None = None
