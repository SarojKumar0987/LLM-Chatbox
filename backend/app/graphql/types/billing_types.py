import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import strawberry
from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

from app.graphql.context import GQLInfo
from app.graphql.types.common import convert
from app.graphql.types.user_types import UserType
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
from app.schemas.billing_schema import (
    AdminPaymentOut,
    BillingProfileOut,
    CheckoutResponse,
    InvoiceOut,
    PaymentAttemptOut,
    PaymentDetail,
    PaymentOut,
    PlanOut,
    PlanSummary,
    RefundOut,
    SubscriptionDetail,
    SubscriptionOut,
)
from app.services.payment_service import CheckoutResult

for _enum in (
    BillingInterval,
    InvoiceKind,
    InvoiceStatus,
    PaymentAttemptStatus,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
    RefundStatus,
    SubscriptionStatus,
):
    strawberry.enum(_enum)


@sp.type(model=PlanOut, all_fields=True, name="Plan")
class PlanType:
    features: JSON


@sp.type(model=PlanSummary, all_fields=True, name="PlanSummary")
class PlanSummaryType:
    pass


def _remaining_days(
    status: SubscriptionStatus, period_end: datetime | None
) -> int | None:
    if period_end is None or status not in (
        SubscriptionStatus.ACTIVE,
        SubscriptionStatus.PAST_DUE,
    ):
        return None
    return max(int((period_end - datetime.now(UTC)).total_seconds() // 86400), 0)


@sp.type(model=SubscriptionOut, all_fields=True, name="PlanSubscription")
class SubscriptionType:
    if TYPE_CHECKING:
        status: SubscriptionStatus
        current_period_end: datetime | None

    @strawberry.field(description="True for the free plan (no end date)")
    def is_unlimited(self) -> bool:
        return (
            self.status == SubscriptionStatus.ACTIVE and self.current_period_end is None
        )

    @strawberry.field(
        description="Whole days of validity left; null when unlimited or ended"
    )
    def remaining_days(self) -> int | None:
        return _remaining_days(self.status, self.current_period_end)


@sp.type(model=SubscriptionDetail, all_fields=True, name="PlanSubscriptionDetail")
class SubscriptionDetailType:
    plan_snapshot: JSON | None
    if TYPE_CHECKING:
        status: SubscriptionStatus
        current_period_end: datetime | None

    @strawberry.field(description="True for the free plan (no end date)")
    def is_unlimited(self) -> bool:
        return (
            self.status == SubscriptionStatus.ACTIVE and self.current_period_end is None
        )

    @strawberry.field(
        description="Whole days of validity left; null when unlimited or ended"
    )
    def remaining_days(self) -> int | None:
        return _remaining_days(self.status, self.current_period_end)


@strawberry.type(name="PlanChange")
class PlanChangeType:
    action: str = strawberry.field(
        description="pending_payment | scheduled | unchanged"
    )
    subscription: SubscriptionType


@sp.type(model=CheckoutResponse, all_fields=True, name="Checkout")
class CheckoutType:
    client_data: JSON = strawberry.field(
        description="What the frontend needs to open checkout; no secrets"
    )


def checkout_type(result: CheckoutResult) -> CheckoutType:
    payment, attempt = result.payment, result.attempt
    return convert(
        CheckoutType,
        CheckoutResponse(
            payment_id=payment.id,
            attempt_id=attempt.id,
            subscription_id=payment.subscription_id,
            provider=payment.provider,
            order_id=attempt.provider_order_id,
            status=payment.status,
            recurring=attempt.recurring,
            amount=payment.amount,
            base_amount=payment.base_amount
            if payment.base_amount is not None
            else payment.amount,
            tax_amount=payment.tax_amount,
            tax_rate=payment.tax_rate,
            currency=payment.currency,
            client_data=attempt.client_data or {},
        ),
    )


@sp.type(model=PaymentAttemptOut, all_fields=True, name="PaymentAttempt")
class PaymentAttemptType:
    pass


@sp.type(model=RefundOut, all_fields=True, name="Refund")
class RefundType:
    pass


@sp.type(model=PaymentOut, all_fields=True, name="Payment")
class PaymentType:
    pass


@sp.type(model=PaymentDetail, all_fields=True, name="PaymentDetail")
class PaymentDetailType:
    pass


@sp.type(model=AdminPaymentOut, all_fields=True, name="AdminPayment")
class AdminPaymentType:
    if TYPE_CHECKING:
        user_id: uuid.UUID

    @strawberry.field
    async def user(self, info: GQLInfo) -> UserType | None:
        user = await info.context.loaders.user.load(self.user_id)
        return convert(UserType, user) if user else None


@sp.type(model=InvoiceOut, all_fields=True, name="Invoice")
class InvoiceType:
    customer: JSON | None
    seller: JSON | None
    details: JSON | None


@sp.type(model=BillingProfileOut, all_fields=True, name="BillingProfile")
class BillingProfileType:
    pass
