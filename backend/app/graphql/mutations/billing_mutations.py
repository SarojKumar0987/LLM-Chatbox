import uuid
from typing import Annotated

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.inputs.billing_inputs import (
    BillingProfileInput,
    CheckoutInput,
    CreatePlanInput,
    RazorpayVerifyInput,
    RefundInput,
    RenewalCheckoutInput,
    UpdatePlanInput,
)
from app.graphql.permissions import authenticated, requires
from app.graphql.types.billing_types import (
    BillingProfileType,
    CheckoutType,
    PaymentType,
    PlanChangeType,
    PlanType,
    RefundType,
    SubscriptionType,
    checkout_type,
)
from app.graphql.types.common import convert
from app.models.enums import PaymentProvider
from app.responses.exceptions import BadRequestException, ValidationException

IdempotencyKeyArg = Annotated[
    str | None,
    strawberry.argument(
        description="Any unique string; repeating it returns the original result instead of acting twice"
    ),
]


def _check_key(key: str | None) -> str | None:
    if key is not None and not 1 <= len(key) <= 100:
        raise ValidationException(
            "Invalid idempotencyKey",
            [
                {
                    "field": "idempotencyKey",
                    "message": "Must be 1-100 characters",
                    "type": "value_error",
                }
            ],
        )
    return key


@strawberry.type
class BillingMutation:
    @strawberry.mutation(extensions=[requires("plans:manage")])
    async def create_plan(self, info: GQLInfo, input: CreatePlanInput) -> PlanType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(PlanType, await services.plans.create(actor, data))

    @strawberry.mutation(
        extensions=[requires("plans:manage")],
        description="Existing subscriptions keep their purchase price; limits apply from the next request",
    )
    async def update_plan(
        self, info: GQLInfo, id: uuid.UUID, input: UpdatePlanInput
    ) -> PlanType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(PlanType, await services.plans.update(actor, id, data))

    @strawberry.mutation(extensions=[requires("plans:manage")])
    async def activate_plan(self, info: GQLInfo, id: uuid.UUID) -> PlanType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(PlanType, await services.plans.set_active(actor, id, True))

    @strawberry.mutation(
        extensions=[requires("plans:manage")],
        description="New users can't select it; current subscribers keep it until their period ends",
    )
    async def deactivate_plan(self, info: GQLInfo, id: uuid.UUID) -> PlanType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(PlanType, await services.plans.set_active(actor, id, False))

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Upgrades wait for payment; downgrades take effect at the end of the period",
    )
    async def change_plan(self, info: GQLInfo, plan_id: uuid.UUID) -> PlanChangeType:
        user = await info.context.require_user()
        services = await info.context.services()
        change = await services.subscriptions.change_plan(user, plan_id)
        return PlanChangeType(
            action=change.action,
            subscription=convert(SubscriptionType, change.subscription),
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="A pending renewal; once paid it starts when the current period ends",
    )
    async def renew_subscription(self, info: GQLInfo) -> SubscriptionType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(SubscriptionType, await services.subscriptions.renew(user))

    @strawberry.mutation(
        extensions=[authenticated()],
        description="At the end of the period by default; immediately returns you to Free now",
    )
    async def cancel_subscription(
        self, info: GQLInfo, immediately: bool = False
    ) -> SubscriptionType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            SubscriptionType,
            await services.subscriptions.cancel(user, immediately=immediately),
        )

    @strawberry.mutation(extensions=[authenticated()])
    async def cancel_pending_subscription(self, info: GQLInfo) -> SubscriptionType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            SubscriptionType, await services.subscriptions.cancel_pending(user)
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Undo a scheduled cancellation or downgrade",
    )
    async def resume_subscription(self, info: GQLInfo) -> SubscriptionType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(SubscriptionType, await services.subscriptions.resume(user))

    @strawberry.mutation(extensions=[authenticated()])
    async def set_auto_renew(self, info: GQLInfo, auto_renew: bool) -> SubscriptionType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            SubscriptionType,
            await services.subscriptions.set_auto_renew(user, auto_renew),
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Start paying for a plan. The amount (GST included) is computed by the server.",
    )
    async def checkout(
        self,
        info: GQLInfo,
        input: CheckoutInput,
        idempotency_key: IdempotencyKeyArg = None,
    ) -> CheckoutType:
        data = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        result = await services.payments.checkout(
            user,
            data.provider,
            plan_id=data.plan_id,
            auto_renew=data.auto_renew,
            idempotency_key=_check_key(idempotency_key),
        )
        return checkout_type(result)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Pay for the next period of your current plan",
    )
    async def renewal_checkout(
        self,
        info: GQLInfo,
        input: RenewalCheckoutInput,
        idempotency_key: IdempotencyKeyArg = None,
    ) -> CheckoutType:
        data = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        result = await services.payments.checkout(
            user,
            data.provider,
            plan_id=None,
            auto_renew=data.auto_renew,
            idempotency_key=_check_key(idempotency_key),
        )
        return checkout_type(result)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Razorpay Checkout's result; status and amount are fetched from Razorpay",
    )
    async def verify_razorpay_payment(
        self, info: GQLInfo, input: RazorpayVerifyInput
    ) -> PaymentType:
        data = input.to_pydantic()
        try:
            order_id = data.order_id
        except ValueError as exc:
            raise BadRequestException(str(exc)) from exc
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            PaymentType,
            await services.payments.verify_razorpay(
                user, order_id, data.razorpay_payment_id, data.razorpay_signature
            ),
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="After returning from Stripe Checkout; the session is fetched from Stripe",
    )
    async def confirm_stripe_payment(
        self, info: GQLInfo, session_id: str
    ) -> PaymentType:
        if not 1 <= len(session_id) <= 200:
            raise ValidationException("Invalid sessionId")
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            PaymentType, await services.payments.confirm_stripe(user, session_id)
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Try a failed or abandoned payment again",
    )
    async def retry_payment(
        self,
        info: GQLInfo,
        payment_id: uuid.UUID,
        provider: PaymentProvider | None = None,
        auto_renew: bool | None = None,
    ) -> CheckoutType:
        user = await info.context.require_user()
        services = await info.context.services()
        return checkout_type(
            await services.payments.retry(user, payment_id, provider, auto_renew)
        )

    @strawberry.mutation(extensions=[authenticated()])
    async def cancel_payment(self, info: GQLInfo, payment_id: uuid.UUID) -> PaymentType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(PaymentType, await services.payments.cancel(user, payment_id))

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Name, address and GSTIN for future invoices; no card or bank details are stored",
    )
    async def save_billing_profile(
        self, info: GQLInfo, input: BillingProfileInput
    ) -> BillingProfileType:
        data = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            BillingProfileType,
            await services.invoices.save_profile(user, data.model_dump()),
        )

    @strawberry.mutation(
        extensions=[requires("payments:refund")],
        description="Full refund (omit amount) or partial; access then follows the refund policy",
    )
    async def refund_payment(
        self,
        info: GQLInfo,
        payment_id: uuid.UUID,
        input: RefundInput,
        idempotency_key: IdempotencyKeyArg = None,
    ) -> RefundType:
        data = input.to_pydantic()
        admin = await info.context.require_user()
        services = await info.context.services()
        return convert(
            RefundType,
            await services.payments.create_refund(
                admin, payment_id, data.amount, data.reason, _check_key(idempotency_key)
            ),
        )
