"""Payments: checkout, server-side verification, webhooks, reconciliation and refunds.

Rules this service enforces:
- Amounts come from the database (the subscription's frozen price) plus GST computed here;
  the client never sends an amount, and gateway-reported amounts must match exactly.
- A payment is marked successful only in _settle(), from data fetched from the gateway or a
  signature-verified webhook, never from what the client claims.
- Every change for a user runs under a lock on the user's row, and unique indexes allow one
  open payment per subscription and one payment per (user, Idempotency-Key).

Payment statuses and allowed transitions:
    pending    -> processing | success | failed | cancelled
    processing -> success | failed | cancelled
    failed     -> pending (retry) | processing | success (a late success is honoured)
    cancelled  -> success (money captured after the user gave up is honoured)
    success    -> partially_refunded | refunded
    partially_refunded -> partially_refunded | refunded
    refunded: final
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, cast

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.exceptions.errors import (
    AppException,
    BadGatewayException,
    BadRequestException,
    ConflictException,
    InvalidStatusTransitionException,
    NotFoundException,
    require,
)
from app.integrations.payments.base import (
    ChargeState,
    Customer,
    EventKind,
    GatewayCharge,
    OrderRequest,
    RecurringRequest,
    RefundState,
    WebhookEvent,
    from_minor_units,
    to_minor_units,
)
from app.integrations.payments.factory import PaymentGatewayFactory
from app.models import (
    Payment,
    PaymentAttempt,
    PaymentWebhook,
    Refund,
    Subscription,
    User,
)
from app.models.enums import (
    BillingInterval,
    PaymentAttemptStatus,
    PaymentProvider,
    PaymentPurpose,
    PaymentStatus,
    RefundStatus,
    SubscriptionStatus,
    WebhookStatus,
)
from app.repositories.payment_repository import (
    PaymentAttemptRepository,
    PaymentRepository,
    PaymentWebhookRepository,
    RefundRepository,
)
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.audit_service import AuditService
from app.services.billing_tax import compute_tax
from app.services.email_service import Email, EmailService
from app.services.invoice_service import InvoiceService
from app.services.notification_service import NotificationService
from app.services.subscription_service import SubscriptionService

logger = get_logger(__name__)

P = PaymentStatus
TRANSITIONS: dict[PaymentStatus, set[PaymentStatus]] = {
    P.PENDING: {P.PROCESSING, P.SUCCESS, P.FAILED, P.CANCELLED},
    P.PROCESSING: {P.SUCCESS, P.FAILED, P.CANCELLED},
    P.FAILED: {P.PENDING, P.PROCESSING, P.SUCCESS},
    P.CANCELLED: {P.SUCCESS},
    P.SUCCESS: {P.PARTIALLY_REFUNDED, P.REFUNDED},
    P.PARTIALLY_REFUNDED: {P.PARTIALLY_REFUNDED, P.REFUNDED},
    P.REFUNDED: set(),
}
PAID_STATUSES = (P.SUCCESS, P.PARTIALLY_REFUNDED, P.REFUNDED)
RECURRING_CYCLES = {BillingInterval.MONTH: 120, BillingInterval.YEAR: 10}


def can_transition(old: PaymentStatus, new: PaymentStatus) -> bool:
    return new in TRANSITIONS[old]


def payment_transition(payment: Payment, new: PaymentStatus) -> None:
    if not can_transition(payment.status, new):
        raise InvalidStatusTransitionException(
            f"A {payment.status.value} payment can't become {new.value}",
            {
                "payment_id": str(payment.id),
                "from": payment.status.value,
                "to": new.value,
            },
        )
    payment.status = new


def webhook_backoff(attempts: int) -> timedelta:
    return timedelta(minutes=min(2 ** max(attempts - 1, 0), 360))


class DeferEvent(Exception):
    pass


@dataclass(frozen=True)
class CheckoutResult:
    payment: Payment
    attempt: PaymentAttempt


class PaymentService:
    def __init__(
        self,
        session: AsyncSession,
        payments: PaymentRepository,
        attempts: PaymentAttemptRepository,
        refunds: RefundRepository,
        webhooks: PaymentWebhookRepository,
        subscription_repo: SubscriptionRepository,
        gateways: PaymentGatewayFactory,
        subscriptions: SubscriptionService,
        invoices: InvoiceService,
        notifications: NotificationService,
        audit: AuditService,
        email: EmailService | None = None,
    ):
        self.session = session
        self.payments = payments
        self.attempts = attempts
        self.refunds = refunds
        self.webhooks = webhooks
        self.subscription_repo = subscription_repo
        self.gateways = gateways
        self.subscriptions = subscriptions
        self.invoices = invoices
        self.notifications = notifications
        self.audit = audit
        self.email = email

    async def list_payments(self, user: User, offset: int, limit: int):
        return await self.payments.list_for_user(user.id, offset, limit)

    async def get_payment(self, user: User, payment_id: uuid.UUID) -> Payment:
        payment = await self.payments.get_detail(payment_id, user.id)
        if payment is None:
            raise NotFoundException("Payment not found")
        return payment

    async def admin_list_payments(
        self,
        status: PaymentStatus | None,
        user_id: uuid.UUID | None,
        offset: int,
        limit: int,
        provider: PaymentProvider | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ):
        if since is not None and until is not None and until <= since:
            raise BadRequestException("'until' must be after 'since'")
        return await self.payments.search(
            status=status,
            user_id=user_id,
            offset=offset,
            limit=limit,
            provider=provider,
            since=since,
            until=until,
        )

    async def admin_get_payment(self, payment_id: uuid.UUID) -> Payment:
        payment = await self.payments.get_detail(payment_id)
        if payment is None:
            raise NotFoundException("Payment not found")
        return payment

    async def checkout(
        self,
        user: User,
        provider: PaymentProvider,
        *,
        plan_id: uuid.UUID | None,
        auto_renew: bool,
        idempotency_key: str | None,
    ) -> CheckoutResult:
        """Starts paying for a plan (plan_id) or a renewal of the current plan (plan_id=None).

        A repeated Idempotency-Key returns the original checkout. Only one open payment can
        exist per pending subscription, so parallel requests get the same checkout back.
        """
        if idempotency_key:
            existing = await self.payments.get_by_idempotency_key(
                user.id, idempotency_key
            )
            if existing is not None:
                return await self._existing_checkout(existing, plan_id)

        if plan_id is not None:
            change = await self.subscriptions.change_plan(user, plan_id)
            if change.action != "pending_payment":
                raise BadRequestException(
                    "This change doesn't need a payment", {"action": change.action}
                )
            pending_id = change.subscription.id
        else:
            pending_id = (await self.subscriptions.renew(user)).id

        await self.subscription_repo.lock_user(user.id)
        pending = await self.subscription_repo.get_locked(pending_id)
        if (
            pending is None
            or pending.user_id != user.id
            or pending.status != SubscriptionStatus.PENDING
        ):
            raise ConflictException(
                "This plan change is no longer waiting for payment; start again"
            )

        open_payment = await self.payments.open_for_subscription(pending.id)
        if open_payment is not None:
            attempt = await self.attempts.latest_for_payment(open_payment.id)
            if (
                open_payment.provider == provider
                and attempt is not None
                and attempt.recurring == auto_renew
                and attempt.status == PaymentAttemptStatus.CREATED
                and not _expired(attempt)
            ):
                await self.session.commit()
                return CheckoutResult(open_payment, attempt)
            await self._cancel_payment(open_payment, "Replaced by a new checkout")
            await self.session.flush()

        tax = compute_tax(
            cast("Decimal", pending.price),
            settings.GST_RATE_PERCENT,
            inclusive=settings.PRICES_INCLUDE_TAX,
        )
        payment = Payment(
            user_id=user.id,
            subscription_id=pending.id,
            provider=provider,
            purpose=PaymentPurpose.RENEWAL
            if pending.renews_subscription_id
            else PaymentPurpose.NEW,
            amount=tax.total,
            base_amount=tax.base,
            tax_amount=tax.tax,
            tax_rate=tax.rate,
            currency=pending.currency,
            status=P.PENDING,
            environment=settings.PAYMENT_ENVIRONMENT,
            idempotency_key=idempotency_key,
        )
        try:
            await self.payments.add(payment)
        except IntegrityError as exc:
            await self.session.rollback()
            if idempotency_key:
                existing = await self.payments.get_by_idempotency_key(
                    user.id, idempotency_key
                )
                if existing is not None:
                    return await self._existing_checkout(existing, plan_id)
            raise ConflictException(
                "A payment for this plan is already in progress"
            ) from exc
        attempt = await self._new_attempt(payment, pending, user, recurring=auto_renew)
        await self.audit.log(
            user.id,
            "checkout",
            "payment",
            str(payment.id),
            None,
            {
                "amount": str(payment.amount),
                "provider": provider.value,
                "recurring": auto_renew,
            },
        )
        await self.session.commit()
        logger.info(
            "payment_created",
            extra={"payment_id": str(payment.id), "provider": provider.value},
        )
        return CheckoutResult(payment, attempt)

    async def _existing_checkout(
        self, payment: Payment, plan_id: uuid.UUID | None
    ) -> CheckoutResult:
        subscription = (
            await self.subscription_repo.get(payment.subscription_id)
            if payment.subscription_id
            else None
        )
        if (
            plan_id is not None
            and subscription is not None
            and subscription.plan_id != plan_id
        ):
            raise ConflictException(
                "This Idempotency-Key was used for a different plan"
            )
        attempt = await self.attempts.latest_for_payment(payment.id)
        if attempt is None:
            raise ConflictException(
                "This Idempotency-Key was used for a checkout that didn't complete"
            )
        return CheckoutResult(payment, attempt)

    async def _new_attempt(
        self,
        payment: Payment,
        subscription: Subscription,
        user: User,
        *,
        recurring: bool,
    ) -> PaymentAttempt:
        gateway = self.gateways.get(payment.provider)
        plan = subscription.plan
        interval = subscription.billing_interval or plan.billing_interval
        attempt_id = uuid.uuid4()
        common: dict[str, Any] = {
            "reference": str(attempt_id),
            "amount": payment.amount,
            "currency": payment.currency,
            "description": f"{plan.name} plan ({interval.value}ly)",
            "customer": Customer(email=user.email, name=user.full_name),
            "notes": {
                "payment_id": str(payment.id),
                "attempt_id": str(attempt_id),
                "user_id": str(user.id),
            },
        }
        if recurring:
            gateway_plan_id = (
                plan.razorpay_plan_id
                if payment.provider == PaymentProvider.RAZORPAY
                else None
            )
            order = await gateway.create_recurring(
                RecurringRequest(
                    **common,
                    interval=interval,
                    plan_code=plan.code,
                    gateway_plan_id=gateway_plan_id,
                    total_cycles=RECURRING_CYCLES[interval],
                )
            )
            if payment.provider == PaymentProvider.RAZORPAY and order.gateway_plan_id:
                plan.razorpay_plan_id = order.gateway_plan_id
        else:
            order = await gateway.create_order(OrderRequest(**common))
        attempt = PaymentAttempt(
            id=attempt_id,
            payment_id=payment.id,
            provider=payment.provider,
            provider_order_id=order.order_id,
            recurring=recurring,
            amount=payment.amount,
            currency=payment.currency,
            client_data=order.client_data,
            expires_at=datetime.now(UTC)
            + timedelta(minutes=settings.PAYMENT_ORDER_TTL_MINUTES),
        )
        await self.attempts.add(attempt)
        payment.provider_order_id = order.order_id
        return attempt

    async def retry(
        self,
        user: User,
        payment_id: uuid.UUID,
        provider: PaymentProvider | None,
        auto_renew: bool | None,
    ) -> CheckoutResult:
        await self.subscription_repo.lock_user(user.id)
        payment = await self.payments.get_locked(payment_id)
        if payment is None or payment.user_id != user.id:
            raise NotFoundException("Payment not found")
        if payment.status not in (P.FAILED, P.CANCELLED, P.PENDING):
            raise ConflictException(
                f"A {payment.status.value} payment can't be retried"
            )
        subscription = (
            await self.subscription_repo.get_locked(payment.subscription_id)
            if payment.subscription_id
            else None
        )
        if subscription is None or subscription.status != SubscriptionStatus.PENDING:
            raise ConflictException("This plan change expired; start a new checkout")
        previous = await self.attempts.latest_for_payment(payment.id)
        for attempt in await self.attempts.open_for_payment(payment.id):
            attempt.status = PaymentAttemptStatus.EXPIRED
        if payment.status == P.CANCELLED:
            if await self.payments.open_for_subscription(subscription.id) is not None:
                raise ConflictException(
                    "Another payment for this plan is already in progress"
                )
            payment = await self._clone_for_retry(payment)
        elif payment.status == P.FAILED:
            payment_transition(payment, P.PENDING)
        if provider is not None:
            payment.provider = provider
        payment.failure_reason = None
        recurring = (
            auto_renew
            if auto_renew is not None
            else bool(previous and previous.recurring)
        )
        attempt = await self._new_attempt(
            payment, subscription, user, recurring=recurring
        )
        await self.session.commit()
        return CheckoutResult(payment, attempt)

    async def _clone_for_retry(self, payment: Payment) -> Payment:
        clone = Payment(
            user_id=payment.user_id,
            subscription_id=payment.subscription_id,
            provider=payment.provider,
            purpose=payment.purpose,
            amount=payment.amount,
            base_amount=payment.base_amount,
            tax_amount=payment.tax_amount,
            tax_rate=payment.tax_rate,
            currency=payment.currency,
            status=P.PENDING,
            environment=payment.environment,
        )
        return await self.payments.add(clone)

    async def cancel(self, user: User, payment_id: uuid.UUID) -> Payment:
        await self.subscription_repo.lock_user(user.id)
        payment = await self.payments.get_locked(payment_id)
        if payment is None or payment.user_id != user.id:
            raise NotFoundException("Payment not found")
        await self._cancel_payment(payment, "Cancelled by the customer")
        await self.session.commit()
        return payment

    async def _cancel_payment(self, payment: Payment, reason: str) -> None:
        payment_transition(payment, P.CANCELLED)
        payment.failure_reason = reason
        for attempt in await self.attempts.open_for_payment(payment.id):
            attempt.status = PaymentAttemptStatus.EXPIRED

    async def verify_razorpay(
        self, user: User, order_id: str, provider_payment_id: str, signature: str
    ) -> Payment:
        attempt = await self._owned_attempt(user, PaymentProvider.RAZORPAY, order_id)
        gateway = self.gateways.get(PaymentProvider.RAZORPAY)
        gateway.verify_client_signature(
            order_id, provider_payment_id, signature, recurring=attempt.recurring
        )
        charge = await gateway.fetch_charge(
            order_id,
            recurring=attempt.recurring,
            provider_payment_id=provider_payment_id,
        )
        if attempt.recurring and charge.state == ChargeState.PAID:
            charge = GatewayCharge(
                **{**charge.__dict__, "provider_subscription_id": order_id}
            )
        return await self._settle(attempt.id, charge, from_client=True)

    async def confirm_stripe(self, user: User, session_id: str) -> Payment:
        attempt = await self._owned_attempt(user, PaymentProvider.STRIPE, session_id)
        charge = await self.gateways.get(PaymentProvider.STRIPE).fetch_charge(
            session_id, recurring=attempt.recurring
        )
        return await self._settle(attempt.id, charge, from_client=True)

    async def _owned_attempt(
        self, user: User, provider: PaymentProvider, order_id: str
    ) -> PaymentAttempt:
        attempt = await self.attempts.get_by_order(provider, order_id)
        payment = (
            await self.payments.get(attempt.payment_id) if attempt is not None else None
        )
        if attempt is None or payment is None or payment.user_id != user.id:
            raise NotFoundException("Payment not found")
        return attempt

    async def _settle(
        self, attempt_id: uuid.UUID, charge: GatewayCharge, *, from_client: bool = False
    ) -> Payment:
        attempt = await self.attempts.get(attempt_id)
        owner = (
            await self.payments.get(attempt.payment_id) if attempt is not None else None
        )
        if attempt is None or owner is None:
            raise NotFoundException("Payment not found")
        user_id = owner.user_id
        await self.subscription_repo.lock_user(user_id)
        payment = require(await self.payments.get_locked(attempt.payment_id))
        await self.session.refresh(attempt)
        now = datetime.now(UTC)

        if charge.state == ChargeState.PAID:
            if payment.status in PAID_STATUSES:
                if (
                    charge.provider_payment_id
                    and charge.provider_payment_id != payment.provider_payment_id
                ):
                    logger.error(
                        "duplicate_charge",
                        extra={
                            "payment_id": str(payment.id),
                            "provider_payment_id": charge.provider_payment_id,
                        },
                    )
                return payment
            if not _amount_matches(attempt, charge):
                await self._reject_mismatch(payment, attempt, charge)
                if from_client:
                    raise BadRequestException("The paid amount doesn't match the order")
                return payment
            attempt.status = PaymentAttemptStatus.SUCCEEDED
            attempt.provider_payment_id = charge.provider_payment_id
            payment_transition(payment, P.SUCCESS)
            payment.provider_payment_id = charge.provider_payment_id
            payment.provider_order_id = attempt.provider_order_id
            payment.method = charge.method
            payment.paid_at = now
            payment.failure_reason = None
            await self._after_success(
                payment,
                now,
                recurring_id=charge.provider_subscription_id
                if attempt.recurring
                else None,
            )
        elif charge.state == ChargeState.FAILED:
            if (
                payment.status in PAID_STATUSES
                or attempt.status == PaymentAttemptStatus.SUCCEEDED
            ):
                return payment
            attempt.status = PaymentAttemptStatus.FAILED
            attempt.failure_reason = charge.failure_reason
            if payment.status in (P.PENDING, P.PROCESSING):
                payment_transition(payment, P.FAILED)
                payment.failure_reason = charge.failure_reason
                await self.notifications.notify_once(
                    f"payment:{payment.id}:failed:{attempt.id}",
                    user_id,
                    "payment_failed",
                    "Payment failed",
                    f"{charge.failure_reason or 'Your payment did not go through'}. "
                    "You're still on your current plan; you can retry the payment.",
                    {"payment_id": str(payment.id)},
                )
            await self.session.commit()
        else:
            if from_client and payment.status == P.PENDING:
                payment_transition(payment, P.PROCESSING)
            await self.session.commit()
        return payment

    async def _after_success(
        self, payment: Payment, now: datetime, *, recurring_id: str | None
    ) -> None:
        user = require(await self.session.get(User, payment.user_id))
        subscription = await self.subscriptions.activate_for_payment(
            require(payment.subscription_id),
            payment.user_id,
            now,
            provider=payment.provider,
            provider_subscription_id=recurring_id,
        )
        payment.subscription_id = subscription.id
        invoice = await self.invoices.issue_for_payment(payment, subscription, user)
        await self.notifications.notify_once(
            f"payment:{payment.id}:success",
            payment.user_id,
            "payment_succeeded",
            f"Payment received: {subscription.plan.name}",
            f"Thanks! {payment.currency} {payment.amount} received. Your plan is active until "
            f"{subscription.current_period_end:%d %b %Y}. Invoice {invoice.invoice_number}.",
            {
                "payment_id": str(payment.id),
                "invoice_id": str(invoice.id),
                "subscription_id": str(subscription.id),
            },
        )
        await self.session.commit()
        logger.info(
            "payment_succeeded",
            extra={"payment_id": str(payment.id), "invoice": invoice.invoice_number},
        )
        try:
            await self.invoices.store_pdf(invoice)
            await self.session.commit()
        except Exception:
            logger.exception(
                "invoice_pdf_failed", extra={"invoice_id": str(invoice.id)}
            )
        self._send_email(
            user.email,
            f"Payment received - invoice {invoice.invoice_number}",
            f"We received {payment.currency} {payment.amount} for the {subscription.plan.name} plan.\n"
            f"Invoice: {invoice.invoice_number}\nPayment reference: {payment.provider_payment_id}\n"
            f"Your plan is active until {subscription.current_period_end:%d %b %Y}.",
            idempotency_key=f"payment-receipt:{payment.id}",
        )

    async def _reject_mismatch(
        self, payment: Payment, attempt: PaymentAttempt, charge: GatewayCharge
    ) -> None:
        logger.error(
            "payment_amount_mismatch",
            extra={
                "payment_id": str(payment.id),
                "expected": str(attempt.amount),
                "expected_currency": attempt.currency,
                "reported_minor": charge.amount_minor,
                "reported_currency": charge.currency,
            },
        )
        attempt.status = PaymentAttemptStatus.FAILED
        attempt.failure_reason = "amount_mismatch"
        if payment.status in (P.PENDING, P.PROCESSING):
            payment_transition(payment, P.FAILED)
        payment.failure_reason = (
            "The paid amount didn't match the order; contact support for a refund"
        )
        await self.audit.log(
            None,
            "amount_mismatch",
            "payment",
            str(payment.id),
            {"amount": str(attempt.amount)},
            {"reported_minor": charge.amount_minor, "currency": charge.currency},
        )
        await self.session.commit()

    def _send_email(
        self, to: str, subject: str, text: str, idempotency_key: str | None = None
    ) -> None:
        if self.email is None:
            return
        self.email.send_later(Email(to=to, subject=subject, text=text), idempotency_key)

    async def handle_webhook(
        self, provider: PaymentProvider, body: bytes, headers: dict[str, str]
    ) -> str:
        """Verifies (raw body), stores once, then processes. Processing failures are retried by
        retry_webhooks(), so the gateway gets 200 once the event is safely stored."""
        gateway = self.gateways.get(provider)
        event = gateway.parse_webhook(body, headers)

        record = await self.webhooks.get_by_event(provider, event.event_id)
        if record is not None and record.status == WebhookStatus.PROCESSED:
            return "duplicate"
        if record is None:
            try:
                record = await self.webhooks.add(
                    PaymentWebhook(
                        provider=provider,
                        event_id=event.event_id,
                        event_type=event.event_type,
                        payload=event.payload,
                        next_retry_at=datetime.now(UTC) + timedelta(minutes=1),
                    )
                )
                await self.session.commit()
            except IntegrityError:
                await self.session.rollback()
                return "duplicate"
        return await self._process_webhook(record.id, provider, event)

    async def retry_webhooks(
        self, now: datetime | None = None, limit: int = 100
    ) -> dict[str, int]:
        now = now or datetime.now(UTC)
        counts: dict[str, int] = {}
        for webhook_id in await self.webhooks.due_for_retry(
            now, settings.WEBHOOK_MAX_ATTEMPTS, limit
        ):
            record = await self.webhooks.get(webhook_id)
            if record is None:
                continue
            event = self.gateways.get(record.provider).event_from_payload(
                record.payload, record.event_id
            )
            result = await self._process_webhook(webhook_id, record.provider, event)
            counts[result] = counts.get(result, 0) + 1
        return counts

    async def _process_webhook(
        self, webhook_id: uuid.UUID, provider: PaymentProvider, event: WebhookEvent
    ) -> str:
        record = await self.webhooks.get_locked(webhook_id)
        if record is None:
            return "in_progress"
        if record.status == WebhookStatus.PROCESSED:
            await self.session.commit()
            return "duplicate"
        attempts = record.attempts + 1
        record.attempts = attempts
        await self.session.commit()
        try:
            result = await self._apply_event(provider, event)
        except Exception as exc:
            await self.session.rollback()
            level = logger.info if isinstance(exc, DeferEvent) else logger.exception
            level(
                "webhook_processing_failed",
                extra={
                    "event_id": event.event_id,
                    "event_type": event.event_type,
                    "attempt": attempts,
                    "error": str(exc)[:300],
                },
            )
            record = await self.webhooks.get_locked(webhook_id)
            if record is not None:
                record.status = WebhookStatus.FAILED
                record.error_message = str(exc)[:2000]
                record.next_retry_at = datetime.now(UTC) + webhook_backoff(attempts)
                await self.session.commit()
            return "deferred" if isinstance(exc, DeferEvent) else "failed"
        record = await self.webhooks.get_locked(webhook_id)
        if record is not None:
            record.status = WebhookStatus.PROCESSED
            record.processed_at = datetime.now(UTC)
            record.error_message = None
            record.next_retry_at = None
            await self.session.commit()
        return result

    async def _apply_event(self, provider: PaymentProvider, event: WebhookEvent) -> str:
        if event.kind in (EventKind.PAYMENT_SUCCEEDED, EventKind.PAYMENT_FAILED):
            attempt = (
                await self.attempts.get_by_order(provider, event.order_id)
                if event.order_id
                else None
            )
            if attempt is None:
                logger.info(
                    "webhook_unknown_order", extra={"event_type": event.event_type}
                )
                return "ignored"
            await self._settle(attempt.id, _charge_from(event, attempt))
            return event.kind.value
        if event.kind == EventKind.RECURRING_CHARGED:
            return await self._recurring_charged(provider, event)
        if event.kind == EventKind.RECURRING_FAILED:
            return await self._recurring_failed(event)
        if event.kind == EventKind.RECURRING_CANCELLED:
            await self.subscriptions.mandate_stopped(
                event.provider_subscription_id or "",
                "Your automatic renewal was cancelled",
            )
            await self.session.commit()
            return event.kind.value
        if event.kind in (EventKind.REFUND_PROCESSED, EventKind.REFUND_FAILED):
            return await self._refund_event(provider, event)
        return "ignored"

    async def _recurring_charged(
        self, provider: PaymentProvider, event: WebhookEvent
    ) -> str:
        sub_id = event.provider_subscription_id
        if not sub_id or not event.provider_payment_id:
            return "ignored"
        if (
            await self.payments.get_by_provider_payment(
                provider, event.provider_payment_id
            )
            is not None
        ):
            return "duplicate"
        first = await self.attempts.get_by_order(provider, sub_id)
        # Not yet succeeded covers an attempt reconcile expired while the first
        # charge's webhook was late: the user was charged, so settle it.
        if first is not None and first.status != PaymentAttemptStatus.SUCCEEDED:
            await self._settle(first.id, _charge_from(event, first))
            return "first_charge"

        user_id = await self.subscription_repo.owner_of_mandate(sub_id)
        if user_id is None:
            raise DeferEvent(f"No subscription for mandate {sub_id} yet")
        await self.subscription_repo.lock_user(user_id)
        try:
            pending = await self.subscriptions.pending_renewal_for_mandate(
                user_id, sub_id
            )
        except NotFoundException:
            logger.error(
                "mandate_charge_unmatched", extra={"provider_subscription_id": sub_id}
            )
            await self.session.rollback()
            return "unmatched"
        amount = from_minor_units(event.amount_minor or 0)
        tax = compute_tax(amount, settings.GST_RATE_PERCENT, inclusive=True)
        payment = await self.payments.add(
            Payment(
                user_id=user_id,
                subscription_id=pending.id,
                provider=provider,
                purpose=PaymentPurpose.RECURRING,
                amount=amount,
                base_amount=tax.base,
                tax_amount=tax.tax,
                tax_rate=tax.rate,
                currency=(event.currency or pending.currency or "INR").upper(),
                status=P.PENDING,
                environment=settings.PAYMENT_ENVIRONMENT,
            )
        )
        attempt = await self.attempts.add(
            PaymentAttempt(
                payment_id=payment.id,
                provider=provider,
                provider_order_id=event.provider_payment_id,
                recurring=True,
                amount=amount,
                currency=payment.currency,
            )
        )
        expected = compute_tax(
            cast("Decimal", pending.price),
            settings.GST_RATE_PERCENT,
            inclusive=settings.PRICES_INCLUDE_TAX,
        )
        if expected.total != amount:
            logger.warning(
                "mandate_amount_differs",
                extra={"expected": str(expected.total), "charged": str(amount)},
            )
        attempt.status = PaymentAttemptStatus.SUCCEEDED
        attempt.provider_payment_id = event.provider_payment_id
        payment_transition(payment, P.SUCCESS)
        payment.provider_payment_id = event.provider_payment_id
        payment.provider_order_id = event.provider_payment_id
        payment.method = event.method
        payment.paid_at = datetime.now(UTC)
        await self._after_success(payment, datetime.now(UTC), recurring_id=sub_id)
        return "renewed"

    async def _recurring_failed(self, event: WebhookEvent) -> str:
        sub_id = event.provider_subscription_id or ""
        user_id = await self.subscription_repo.owner_of_mandate(sub_id)
        if user_id is None:
            return "ignored"
        await self.notifications.notify_once(
            f"mandate:{sub_id}:failed:{event.event_id}",
            user_id,
            "renewal_payment_failed",
            "Automatic renewal payment failed",
            "We couldn't charge your saved payment method. Renew manually to keep your plan after it ends.",
            {"provider_subscription_id": sub_id},
        )
        if event.event_type.endswith("halted"):
            await self.subscriptions.mandate_stopped(
                sub_id, "The gateway stopped retrying your renewal payment"
            )
        await self.session.commit()
        return event.kind.value

    async def create_refund(
        self,
        admin: User,
        payment_id: uuid.UUID,
        amount: Decimal | None,
        reason: str | None,
        idempotency_key: str | None,
    ) -> Refund:
        """Admin refund, full (amount omitted) or partial. Repeating the Idempotency-Key returns the
        same refund; the amount is checked against what's left, counting refunds in progress."""
        if idempotency_key:
            existing = await self.refunds.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                if existing.payment_id != payment_id:
                    raise ConflictException(
                        "This Idempotency-Key was used for another payment"
                    )
                return existing
        probe = await self.payments.get(payment_id)
        if probe is None:
            raise NotFoundException("Payment not found")
        await self.subscription_repo.lock_user(probe.user_id)
        if idempotency_key:
            existing = await self.refunds.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                if existing.payment_id != payment_id:
                    raise ConflictException(
                        "This Idempotency-Key was used for another payment"
                    )
                return existing
        payment = require(await self.payments.get_locked(payment_id))
        if payment.status not in (P.SUCCESS, P.PARTIALLY_REFUNDED):
            raise ConflictException(
                f"A {payment.status.value} payment can't be refunded"
            )
        if not payment.provider_payment_id:
            raise ConflictException("This payment has no gateway payment id to refund")
        refundable = (
            payment.amount
            - payment.amount_refunded
            - await self.refunds.pending_total(payment.id)
        )
        amount = refundable if amount is None else amount
        if amount <= 0 or amount > refundable:
            raise BadRequestException(
                "Refund amount must be more than 0 and at most the refundable amount",
                {"refundable": str(refundable)},
            )
        to_minor_units(amount)
        refund = await self.refunds.add(
            Refund(
                payment_id=payment.id,
                user_id=payment.user_id,
                initiated_by_id=admin.id,
                provider=payment.provider,
                amount=amount,
                currency=payment.currency,
                reason=reason,
                status=RefundStatus.PENDING,
                idempotency_key=idempotency_key or f"refund-{uuid.uuid4()}",
            )
        )
        await self.audit.log(
            admin.id,
            "refund_requested",
            "payment",
            str(payment.id),
            None,
            {"refund_id": str(refund.id), "amount": str(amount), "reason": reason},
        )
        await self.session.commit()

        try:
            result = await self.gateways.get(payment.provider).refund(
                payment.provider_payment_id,
                to_minor_units(amount),
                str(refund.id),
                {"refund_id": str(refund.id), "payment_id": str(payment.id)},
            )
        except BadGatewayException as exc:
            refund = await self._locked_refund(refund.id)
            refund.status = RefundStatus.FAILED
            refund.failure_reason = exc.message
            await self.audit.log(
                admin.id,
                "refund_failed",
                "payment",
                str(payment.id),
                None,
                {"refund_id": str(refund.id), "error": exc.message},
            )
            await self.session.commit()
            raise
        await self.subscription_repo.lock_user(payment.user_id)
        refund = await self._locked_refund(refund.id)
        refund.provider_refund_id = result.refund_id
        if result.state == RefundState.PROCESSED:
            await self._refund_processed(refund)
        elif result.state == RefundState.FAILED:
            refund.status = RefundStatus.FAILED
            refund.failure_reason = "The gateway rejected the refund"
        await self.session.commit()
        return refund

    async def _locked_refund(self, refund_id: uuid.UUID) -> Refund:
        refund = require(await self.refunds.get(refund_id))
        await self.session.refresh(refund, with_for_update=True)
        return refund

    async def _refund_processed(self, refund: Refund) -> None:
        if refund.status == RefundStatus.PROCESSED:
            return
        now = datetime.now(UTC)
        payment = require(await self.payments.get_locked(refund.payment_id))
        refund.status = RefundStatus.PROCESSED
        refund.processed_at = now
        payment.amount_refunded = payment.amount_refunded + refund.amount
        full = payment.amount_refunded >= payment.amount
        payment_transition(payment, P.REFUNDED if full else P.PARTIALLY_REFUNDED)
        user = require(await self.session.get(User, payment.user_id))
        credit_note = await self.invoices.issue_credit_note(refund, payment, user)
        refund.credit_note_id = credit_note.id
        revoke = (
            settings.REFUND_FULL_REVOKES_ACCESS
            if full
            else settings.REFUND_PARTIAL_REVOKES_ACCESS
        )
        revoked = False
        if revoke and payment.subscription_id:
            revoked = await self.subscriptions.revoke_for_refund(
                payment.subscription_id, payment.user_id, now
            )
        await self.notifications.notify_once(
            f"refund:{refund.id}:processed",
            payment.user_id,
            "refund_processed",
            "Refund processed",
            f"{refund.currency} {refund.amount} was refunded to your original payment method. "
            f"Credit note {credit_note.invoice_number}."
            + (" You're now on the free plan." if revoked else ""),
            {
                "refund_id": str(refund.id),
                "payment_id": str(payment.id),
                "credit_note_id": str(credit_note.id),
            },
        )
        await self.audit.log(
            refund.initiated_by_id,
            "refund_processed",
            "payment",
            str(payment.id),
            None,
            {
                "refund_id": str(refund.id),
                "amount": str(refund.amount),
                "access_revoked": revoked,
            },
        )

    async def _refund_event(
        self, provider: PaymentProvider, event: WebhookEvent
    ) -> str:
        refund = await self.refunds.get_by_provider_id(
            provider, event.provider_refund_id or ""
        )
        if refund is None:
            refund = await self._own_refund(provider, event)
        if refund is None:
            payment = (
                await self.payments.get_by_provider_payment(
                    provider, event.provider_payment_id
                )
                if event.provider_payment_id
                else None
            )
            if payment is None:
                raise DeferEvent("Refund for a payment we haven't recorded yet")
            if event.kind == EventKind.REFUND_FAILED:
                return "ignored"
            await self.subscription_repo.lock_user(payment.user_id)
            refund = await self.refunds.add(
                Refund(
                    payment_id=payment.id,
                    user_id=payment.user_id,
                    provider=provider,
                    provider_refund_id=event.provider_refund_id,
                    amount=from_minor_units(event.amount_minor or 0),
                    currency=(event.currency or payment.currency).upper(),
                    reason="Refunded in the gateway dashboard",
                    status=RefundStatus.PENDING,
                    idempotency_key=f"external-{provider.value}-{event.provider_refund_id}",
                )
            )
        else:
            payment_owner = (await self.payments.get(refund.payment_id)).user_id  # type: ignore[union-attr]
            await self.subscription_repo.lock_user(payment_owner)
            await self.session.refresh(refund, with_for_update=True)
            if refund.provider_refund_id is None:
                refund.provider_refund_id = event.provider_refund_id
        if event.kind == EventKind.REFUND_PROCESSED:
            await self._refund_processed(refund)
        elif refund.status == RefundStatus.PENDING:
            refund.status = RefundStatus.FAILED
            refund.failure_reason = "The gateway reported the refund failed"
        await self.session.commit()
        return event.kind.value

    async def _own_refund(
        self, provider: PaymentProvider, event: WebhookEvent
    ) -> Refund | None:
        """A refund we started whose gateway id isn't stored yet (the webhook beat
        create_refund back from the gateway): matched by the id we sent in its notes."""
        try:
            refund_id = uuid.UUID(event.refund_reference or "")
        except ValueError:
            return None
        refund = await self.refunds.get(refund_id)
        if refund is None or refund.provider != provider:
            return None
        return refund

    async def list_refunds(self, payment_id: uuid.UUID | None, offset: int, limit: int):
        return await self.refunds.search(
            payment_id=payment_id, offset=offset, limit=limit
        )

    async def reconcile(
        self, now: datetime | None = None, limit: int = 100
    ) -> dict[str, int]:
        """Settles payments still open after PAYMENT_RECONCILE_AFTER_MINUTES by asking the gateway
        (covers lost webhooks and closed browser tabs); expires attempts nobody paid."""
        now = now or datetime.now(UTC)
        cutoff = now - timedelta(minutes=settings.PAYMENT_RECONCILE_AFTER_MINUTES)
        counts = {"paid": 0, "failed": 0, "expired": 0, "pending": 0, "errors": 0}
        open_ids = [p.id for p in await self.payments.open_older_than(cutoff, limit)]
        await self.session.commit()
        for payment_id in open_ids:
            attempt = await self.attempts.latest_for_payment(payment_id)
            if attempt is None:
                continue
            try:
                charge = await self.gateways.get(attempt.provider).fetch_charge(
                    attempt.provider_order_id,
                    recurring=attempt.recurring,
                    provider_payment_id=attempt.provider_payment_id,
                )
            except AppException:
                counts["errors"] += 1
                logger.warning(
                    "reconcile_fetch_failed", extra={"payment_id": str(payment_id)}
                )
                continue
            if charge.state == ChargeState.PENDING:
                if attempt.expires_at is not None and attempt.expires_at < now:
                    await self._expire(payment_id)
                    counts["expired"] += 1
                else:
                    counts["pending"] += 1
                continue
            if (
                attempt.recurring
                and charge.state == ChargeState.PAID
                and not charge.provider_subscription_id
            ):
                charge = GatewayCharge(
                    **{
                        **charge.__dict__,
                        "provider_subscription_id": attempt.provider_order_id,
                    }
                )
            await self._settle(attempt.id, charge)
            counts["paid" if charge.state == ChargeState.PAID else "failed"] += 1
        return counts

    async def _expire(self, payment_id: uuid.UUID) -> None:
        payment = await self.payments.get(payment_id)
        if payment is None:
            return
        await self.subscription_repo.lock_user(payment.user_id)
        payment = await self.payments.get_locked(payment_id)
        if payment is not None and payment.status in (P.PENDING, P.PROCESSING):
            await self._cancel_payment(payment, "Payment was not completed in time")
        await self.session.commit()


def _expired(attempt: PaymentAttempt) -> bool:
    return attempt.expires_at is not None and attempt.expires_at < datetime.now(UTC)


def _amount_matches(attempt: PaymentAttempt, charge: GatewayCharge) -> bool:
    if charge.amount_minor is None or not charge.currency:
        return False
    return (
        charge.amount_minor == to_minor_units(attempt.amount)
        and charge.currency.upper() == attempt.currency.upper()
    )


def _charge_from(event: WebhookEvent, attempt: PaymentAttempt) -> GatewayCharge:
    if event.kind == EventKind.PAYMENT_FAILED:
        return GatewayCharge(
            ChargeState.FAILED,
            provider_payment_id=event.provider_payment_id,
            failure_reason=event.failure_reason,
        )
    return GatewayCharge(
        ChargeState.PAID,
        provider_payment_id=event.provider_payment_id,
        amount_minor=event.amount_minor,
        currency=event.currency,
        method=event.method,
        provider_subscription_id=(
            event.provider_subscription_id or attempt.provider_order_id
        )
        if attempt.recurring
        else None,
    )
