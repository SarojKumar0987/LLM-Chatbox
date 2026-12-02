import hashlib
import json
from datetime import UTC, datetime
from typing import Any

import razorpay
import requests
from razorpay.errors import BadRequestError as RazorpayBadRequest
from razorpay.errors import GatewayError, ServerError, SignatureVerificationError

from app.integrations.payments.base import (
    BasePaymentGateway,
    ChargeState,
    EventKind,
    GatewayCharge,
    GatewayOrder,
    GatewayRefund,
    OrderRequest,
    RecurringRequest,
    RefundState,
    WebhookEvent,
    run_blocking,
    sanitize,
    to_minor_units,
)
from app.models.enums import BillingInterval, PaymentProvider
from app.responses.exceptions import (
    BadGatewayException,
    BadRequestException,
    GatewayTimeoutException,
    UnauthorizedException,
)

_PERIODS = {BillingInterval.MONTH: "monthly", BillingInterval.YEAR: "yearly"}
_REFUND_STATES = {"processed": RefundState.PROCESSED, "failed": RefundState.FAILED}


def _note(entity: dict[str, Any], key: str) -> str | None:
    # Razorpay sends empty notes as a list, filled ones as an object.
    notes = entity.get("notes")
    return notes.get(key) if isinstance(notes, dict) else None


class RazorpayGateway(BasePaymentGateway):
    """Razorpay via the official SDK: Orders for one-time payments (UPI, cards, net banking),
    Subscriptions for mandates (UPI Autopay, card and e-mandates)."""

    provider = PaymentProvider.RAZORPAY
    supports_client_signature = True

    def __init__(
        self,
        key_id: str,
        key_secret: str,
        webhook_secret: str,
        *,
        timeout: float = 20.0,
        methods: list[str] | None = None,
        client: Any = None,
    ):
        self.key_id = key_id
        self.webhook_secret = webhook_secret
        self.timeout = timeout
        self.methods = methods or ["upi", "card", "netbanking"]
        self.client = client or razorpay.Client(auth=(key_id, key_secret))

    async def _call(self, fn, *args: Any) -> dict[str, Any]:
        try:
            return await run_blocking(fn, *args, timeout=self.timeout)
        except RazorpayBadRequest as exc:
            raise BadGatewayException(
                "Razorpay rejected the request", {"reason": str(exc)[:200]}
            ) from exc
        except requests.Timeout as exc:
            raise GatewayTimeoutException("Razorpay timed out") from exc
        except (ServerError, GatewayError, requests.RequestException) as exc:
            raise BadGatewayException("Could not reach Razorpay") from exc

    def _checkout_options(self, request: OrderRequest) -> dict[str, Any]:
        return {
            "key_id": self.key_id,
            "amount": to_minor_units(request.amount),
            "currency": request.currency,
            "description": request.description,
            "prefill": {
                k: v
                for k, v in {
                    "email": request.customer.email,
                    "name": request.customer.name,
                    "contact": request.customer.phone,
                }.items()
                if v
            },
            "method": {m: True for m in self.methods},
            "notes": request.notes,
        }

    async def create_order(self, request: OrderRequest) -> GatewayOrder:
        order = await self._call(
            self.client.order.create,
            {
                "amount": to_minor_units(request.amount),
                "currency": request.currency,
                "receipt": request.reference[:40],
                "notes": request.notes,
            },
        )
        return GatewayOrder(
            order["id"],
            {
                **self._checkout_options(request),
                "order_id": order["id"],
                "recurring": False,
            },
        )

    async def create_recurring(self, request: RecurringRequest) -> GatewayOrder:
        plan_id = request.gateway_plan_id
        if plan_id is None:
            plan = await self._call(
                self.client.plan.create,
                {
                    "period": _PERIODS[request.interval],
                    "interval": 1,
                    "item": {
                        "name": request.description[:100],
                        "amount": to_minor_units(request.amount),
                        "currency": request.currency,
                    },
                    "notes": {"plan_code": request.plan_code},
                },
            )
            plan_id = plan["id"]
        subscription = await self._call(
            self.client.subscription.create,
            {
                "plan_id": plan_id,
                "total_count": request.total_cycles,
                "customer_notify": 1,
                "notes": request.notes,
            },
        )
        return GatewayOrder(
            subscription["id"],
            {
                **self._checkout_options(request),
                "subscription_id": subscription["id"],
                "recurring": True,
            },
            gateway_plan_id=plan_id,
        )

    async def fetch_charge(
        self,
        order_id: str,
        *,
        recurring: bool = False,
        provider_payment_id: str | None = None,
    ) -> GatewayCharge:
        if provider_payment_id:
            payments = [
                await self._call(self.client.payment.fetch, provider_payment_id)
            ]
        elif recurring:
            return GatewayCharge(ChargeState.PENDING)
        else:
            payments = (await self._call(self.client.order.payments, order_id)).get(
                "items", []
            )
        for status in ("captured", "authorized"):
            match = next((p for p in payments if p.get("status") == status), None)
            if match:
                return GatewayCharge(
                    ChargeState.PAID if status == "captured" else ChargeState.PENDING,
                    provider_payment_id=match["id"],
                    amount_minor=match.get("amount"),
                    currency=match.get("currency"),
                    method=match.get("method"),
                    provider_subscription_id=order_id if recurring else None,
                )
        failed = next((p for p in payments if p.get("status") == "failed"), None)
        if failed:
            return GatewayCharge(
                ChargeState.FAILED,
                provider_payment_id=failed["id"],
                failure_reason=failed.get("error_description") or "Payment failed",
            )
        return GatewayCharge(ChargeState.PENDING)

    def verify_client_signature(
        self,
        order_id: str,
        provider_payment_id: str,
        signature: str,
        *,
        recurring: bool = False,
    ) -> None:
        try:
            if recurring:
                self.client.utility.verify_subscription_payment_signature(
                    {
                        "razorpay_subscription_id": order_id,
                        "razorpay_payment_id": provider_payment_id,
                        "razorpay_signature": signature,
                    }
                )
            else:
                self.client.utility.verify_payment_signature(
                    {
                        "razorpay_order_id": order_id,
                        "razorpay_payment_id": provider_payment_id,
                        "razorpay_signature": signature,
                    }
                )
        except SignatureVerificationError as exc:
            raise BadRequestException("Invalid Razorpay payment signature") from exc

    def parse_webhook(self, body: bytes, headers: dict[str, str]) -> WebhookEvent:
        signature = headers.get("x-razorpay-signature", "")
        if not self.webhook_secret or not signature:
            raise UnauthorizedException("Invalid Razorpay webhook signature")
        try:
            self.client.utility.verify_webhook_signature(
                body.decode("utf-8"), signature, self.webhook_secret
            )
        except (SignatureVerificationError, UnicodeDecodeError) as exc:
            raise UnauthorizedException("Invalid Razorpay webhook signature") from exc

        payload = json.loads(body)
        event_id = (
            headers.get("x-razorpay-event-id") or hashlib.sha256(body).hexdigest()
        )
        return self.event_from_payload(sanitize(payload), event_id)

    def event_from_payload(
        self, payload: dict[str, Any], event_id: str
    ) -> WebhookEvent:
        event_type = payload.get("event", "")
        inner = payload.get("payload", {})
        payment = inner.get("payment", {}).get("entity", {})
        refund = inner.get("refund", {}).get("entity", {})
        subscription = inner.get("subscription", {}).get("entity", {})
        created = payload.get("created_at")
        common: dict[str, Any] = {
            "event_id": event_id,
            "event_type": event_type,
            "occurred_at": datetime.fromtimestamp(created, UTC)
            if isinstance(created, int)
            else None,
            "payload": payload,
        }

        if event_type in ("payment.captured", "order.paid"):
            return WebhookEvent(
                kind=EventKind.PAYMENT_SUCCEEDED,
                order_id=payment.get("order_id"),
                provider_payment_id=payment.get("id"),
                amount_minor=payment.get("amount"),
                currency=payment.get("currency"),
                method=payment.get("method"),
                **common,
            )
        if event_type == "payment.failed":
            return WebhookEvent(
                kind=EventKind.PAYMENT_FAILED,
                order_id=payment.get("order_id"),
                provider_payment_id=payment.get("id"),
                failure_reason=payment.get("error_description") or "Payment failed",
                **common,
            )
        if event_type in ("refund.processed", "refund.failed"):
            return WebhookEvent(
                kind=EventKind.REFUND_PROCESSED
                if event_type == "refund.processed"
                else EventKind.REFUND_FAILED,
                provider_refund_id=refund.get("id"),
                refund_reference=_note(refund, "refund_id"),
                provider_payment_id=refund.get("payment_id"),
                amount_minor=refund.get("amount"),
                currency=refund.get("currency"),
                **common,
            )
        if event_type == "subscription.charged":
            return WebhookEvent(
                kind=EventKind.RECURRING_CHARGED,
                provider_subscription_id=subscription.get("id"),
                order_id=subscription.get("id"),
                provider_payment_id=payment.get("id"),
                amount_minor=payment.get("amount"),
                currency=payment.get("currency"),
                method=payment.get("method"),
                **common,
            )
        if event_type in ("subscription.pending", "subscription.halted"):
            return WebhookEvent(
                kind=EventKind.RECURRING_FAILED,
                provider_subscription_id=subscription.get("id"),
                failure_reason=f"Renewal payment {event_type.split('.')[1]}",
                **common,
            )
        if event_type in ("subscription.cancelled", "subscription.completed"):
            return WebhookEvent(
                kind=EventKind.RECURRING_CANCELLED,
                provider_subscription_id=subscription.get("id"),
                **common,
            )
        return WebhookEvent(kind=EventKind.IGNORED, **common)

    async def refund(
        self,
        provider_payment_id: str,
        amount_minor: int,
        reference: str,
        notes: dict[str, str],
    ) -> GatewayRefund:
        result = await self._call(
            self.client.payment.refund,
            provider_payment_id,
            {
                "amount": amount_minor,
                "speed": "normal",
                "receipt": reference[:40],
                "notes": notes,
            },
        )
        return GatewayRefund(
            result["id"],
            _REFUND_STATES.get(result.get("status", ""), RefundState.PENDING),
            result.get("amount", amount_minor),
        )

    async def cancel_recurring(
        self, provider_subscription_id: str, *, at_period_end: bool = True
    ) -> None:
        await self._call(
            self.client.subscription.cancel,
            provider_subscription_id,
            {"cancel_at_cycle_end": 1 if at_period_end else 0},
        )
