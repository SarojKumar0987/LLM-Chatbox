import json
from datetime import UTC, datetime
from typing import Any

import stripe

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
from app.responses.exceptions import BadGatewayException, UnauthorizedException

SIGNATURE_TOLERANCE_SECONDS = 300  # rejects replayed webhook deliveries older than this
_INTERVALS = {BillingInterval.MONTH: "month", BillingInterval.YEAR: "year"}
_REFUND_STATES = {
    "succeeded": RefundState.PROCESSED,
    "failed": RefundState.FAILED,
    "canceled": RefundState.FAILED,
}


def _id(value: Any) -> str | None:
    if value is None or isinstance(value, str):
        return value
    return value.get("id") if isinstance(value, dict) else getattr(value, "id", None)


def _invoice_subscription(invoice: dict[str, Any]) -> str | None:
    details = (invoice.get("parent") or {}).get("subscription_details") or {}
    return _id(details.get("subscription"))


class StripeGateway(BasePaymentGateway):
    """Stripe via the official SDK: Checkout Sessions in payment mode for one-time payments,
    subscription mode for mandates (cards; INR e-mandates are handled by Stripe)."""

    provider = PaymentProvider.STRIPE

    def __init__(
        self,
        secret_key: str,
        webhook_secret: str,
        success_url: str,
        cancel_url: str,
        *,
        timeout: float = 20.0,
        client: Any = None,
    ):
        self.webhook_secret = webhook_secret
        self.success_url = success_url
        self.cancel_url = cancel_url
        self.client = client or stripe.StripeClient(
            secret_key,
            http_client=stripe.RequestsClient(timeout=timeout),
            max_network_retries=2,
        )

    async def _call(self, fn, *args: Any, **kwargs: Any) -> Any:
        try:
            return await run_blocking(fn, *args, **kwargs)
        except stripe.InvalidRequestError as exc:
            raise BadGatewayException(
                "Stripe rejected the request",
                {"reason": exc.user_message or str(exc)[:200]},
            ) from exc
        except stripe.StripeError as exc:
            raise BadGatewayException("Could not complete the Stripe request") from exc

    def _session_params(
        self, request: OrderRequest, mode: str, price_data: dict[str, Any]
    ) -> dict[str, Any]:
        return {
            "mode": mode,
            "success_url": self.success_url,
            "cancel_url": self.cancel_url,
            "customer_email": request.customer.email,
            "client_reference_id": request.reference,
            "metadata": request.notes,
            "payment_method_types": ["card"],
            "line_items": [{"quantity": 1, "price_data": price_data}],
        }

    async def create_order(self, request: OrderRequest) -> GatewayOrder:
        params = self._session_params(
            request,
            "payment",
            {
                "currency": request.currency.lower(),
                "unit_amount": to_minor_units(request.amount),
                "product_data": {"name": request.description},
            },
        )
        params["payment_intent_data"] = {"metadata": request.notes}
        session = await self._call(
            self.client.v1.checkout.sessions.create,
            params,
            {"idempotency_key": f"checkout-{request.reference}"},
        )
        return GatewayOrder(
            session.id,
            {"checkout_url": session.url, "session_id": session.id, "recurring": False},
        )

    async def create_recurring(self, request: RecurringRequest) -> GatewayOrder:
        params = self._session_params(
            request,
            "subscription",
            {
                "currency": request.currency.lower(),
                "unit_amount": to_minor_units(request.amount),
                "recurring": {"interval": _INTERVALS[request.interval]},
                "product_data": {"name": request.description},
            },
        )
        params["subscription_data"] = {"metadata": request.notes}
        session = await self._call(
            self.client.v1.checkout.sessions.create,
            params,
            {"idempotency_key": f"checkout-{request.reference}"},
        )
        return GatewayOrder(
            session.id,
            {"checkout_url": session.url, "session_id": session.id, "recurring": True},
        )

    async def fetch_charge(
        self,
        order_id: str,
        *,
        recurring: bool = False,
        provider_payment_id: str | None = None,
    ) -> GatewayCharge:
        session = await self._call(self.client.v1.checkout.sessions.retrieve, order_id)
        if session.payment_status == "paid":
            payment_ref = _id(session.payment_intent) or _id(
                getattr(session, "invoice", None)
            )
            return GatewayCharge(
                ChargeState.PAID,
                provider_payment_id=payment_ref,
                amount_minor=session.amount_total,
                currency=(session.currency or "").upper(),
                method="card",
                provider_subscription_id=_id(getattr(session, "subscription", None)),
            )
        if session.status == "expired":
            return GatewayCharge(
                ChargeState.FAILED, failure_reason="Checkout session expired"
            )
        return GatewayCharge(ChargeState.PENDING)

    def parse_webhook(self, body: bytes, headers: dict[str, str]) -> WebhookEvent:
        try:
            # Verifies the signature over the raw body and rejects stale timestamps (replays).
            stripe.Webhook.construct_event(
                body,
                headers.get("stripe-signature"),
                self.webhook_secret,
                tolerance=SIGNATURE_TOLERANCE_SECONDS,
            )
        except (stripe.SignatureVerificationError, ValueError) as exc:
            raise UnauthorizedException("Invalid Stripe webhook signature") from exc

        payload = json.loads(body)
        return self.event_from_payload(sanitize(payload), payload["id"])

    def event_from_payload(
        self, payload: dict[str, Any], event_id: str
    ) -> WebhookEvent:
        event_type = payload.get("type", "")
        obj = payload.get("data", {}).get("object", {})
        created = payload.get("created")
        common: dict[str, Any] = {
            "event_id": event_id,
            "event_type": event_type,
            "occurred_at": datetime.fromtimestamp(created, UTC)
            if isinstance(created, int)
            else None,
            "payload": payload,
        }

        if event_type in (
            "checkout.session.completed",
            "checkout.session.async_payment_succeeded",
        ):
            if obj.get("payment_status") != "paid":
                return WebhookEvent(kind=EventKind.IGNORED, **common)
            return WebhookEvent(
                kind=EventKind.PAYMENT_SUCCEEDED,
                order_id=obj.get("id"),
                provider_payment_id=_id(obj.get("payment_intent"))
                or _id(obj.get("invoice")),
                provider_subscription_id=_id(obj.get("subscription")),
                amount_minor=obj.get("amount_total"),
                currency=(obj.get("currency") or "").upper(),
                method="card",
                **common,
            )
        if event_type in (
            "checkout.session.async_payment_failed",
            "checkout.session.expired",
        ):
            reason = (
                "Checkout session expired"
                if event_type.endswith("expired")
                else "Payment failed"
            )
            return WebhookEvent(
                kind=EventKind.PAYMENT_FAILED,
                order_id=obj.get("id"),
                failure_reason=reason,
                **common,
            )
        if (
            event_type == "invoice.paid"
            and obj.get("billing_reason") == "subscription_cycle"
        ):
            return WebhookEvent(
                kind=EventKind.RECURRING_CHARGED,
                provider_subscription_id=_invoice_subscription(obj),
                provider_payment_id=obj.get("id"),
                amount_minor=obj.get("amount_paid"),
                currency=(obj.get("currency") or "").upper(),
                method="card",
                **common,
            )
        if event_type == "invoice.payment_failed":
            return WebhookEvent(
                kind=EventKind.RECURRING_FAILED,
                provider_subscription_id=_invoice_subscription(obj),
                failure_reason="Renewal payment failed",
                **common,
            )
        if event_type == "customer.subscription.deleted":
            return WebhookEvent(
                kind=EventKind.RECURRING_CANCELLED,
                provider_subscription_id=obj.get("id"),
                **common,
            )
        if event_type in ("refund.created", "refund.updated", "charge.refund.updated"):
            state = _REFUND_STATES.get(obj.get("status", ""))
            if state is None:
                return WebhookEvent(kind=EventKind.IGNORED, **common)
            return WebhookEvent(
                kind=EventKind.REFUND_PROCESSED
                if state == RefundState.PROCESSED
                else EventKind.REFUND_FAILED,
                provider_refund_id=obj.get("id"),
                refund_reference=(obj.get("metadata") or {}).get("refund_id"),
                provider_payment_id=_id(obj.get("payment_intent")),
                amount_minor=obj.get("amount"),
                currency=(obj.get("currency") or "").upper(),
                **common,
            )
        return WebhookEvent(kind=EventKind.IGNORED, **common)

    async def _payment_intent_for(self, provider_payment_id: str) -> str:
        if not provider_payment_id.startswith("in_"):
            return provider_payment_id
        payments = await self._call(
            self.client.v1.invoice_payments.list, {"invoice": provider_payment_id}
        )
        for item in payments.data:
            intent = _id(
                (item.payment or {}).get("payment_intent")
                if isinstance(item.payment, dict)
                else getattr(item.payment, "payment_intent", None)
            )
            if intent:
                return intent
        raise BadGatewayException("No payment found for this Stripe invoice")

    async def refund(
        self,
        provider_payment_id: str,
        amount_minor: int,
        reference: str,
        notes: dict[str, str],
    ) -> GatewayRefund:
        intent = await self._payment_intent_for(provider_payment_id)
        result = await self._call(
            self.client.v1.refunds.create,
            {"payment_intent": intent, "amount": amount_minor, "metadata": notes},
            {"idempotency_key": f"refund-{reference}"},
        )
        return GatewayRefund(
            result.id,
            _REFUND_STATES.get(result.status, RefundState.PENDING),
            result.amount,
        )

    async def cancel_recurring(
        self, provider_subscription_id: str, *, at_period_end: bool = True
    ) -> None:
        if at_period_end:
            await self._call(
                self.client.v1.subscriptions.update,
                provider_subscription_id,
                {"cancel_at_period_end": True},
            )
        else:
            await self._call(
                self.client.v1.subscriptions.cancel, provider_subscription_id
            )
