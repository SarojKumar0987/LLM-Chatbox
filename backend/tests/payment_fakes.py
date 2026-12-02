"""In-memory stand-ins for the Razorpay and Stripe SDK clients.

Only the network calls are faked. Signature checks use the real SDK code: the Razorpay
fake is a real razorpay.Client with its resource methods replaced, and Stripe webhooks are
verified by the real stripe.Webhook.
"""

import hashlib
import hmac
import itertools
import json
import time
from types import SimpleNamespace
from typing import Any

import razorpay
from razorpay.errors import BadRequestError

from app.integrations.payments.razorpay_gateway import RazorpayGateway
from app.integrations.payments.stripe_gateway import StripeGateway

RZP_KEY_ID = "rzp_test_fakekey"
RZP_SECRET = "rzp_test_secret"
RZP_WEBHOOK_SECRET = "rzp_webhook_secret"
STRIPE_WEBHOOK_SECRET = "whsec_test_secret"
_ids = itertools.count(1)


def _next(prefix: str) -> str:
    return f"{prefix}_{next(_ids):08d}"


class FakeRazorpay:
    def __init__(self):
        self.client = razorpay.Client(auth=(RZP_KEY_ID, RZP_SECRET))
        self.orders: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.subscriptions: dict[str, dict] = {}
        self.plans: dict[str, dict] = {}
        self.refunds: list[dict] = []
        self.cancelled: list[tuple[str, dict]] = []
        self.refund_status = "processed"
        self.fail_refunds = False
        c = self.client
        c.order.create = self._order_create
        c.order.payments = self._order_payments
        c.payment.fetch = self._payment_fetch
        c.payment.refund = self._refund
        c.plan.create = self._plan_create
        c.subscription.create = self._subscription_create
        c.subscription.cancel = self._subscription_cancel

    def gateway(self) -> RazorpayGateway:
        return RazorpayGateway(
            RZP_KEY_ID, RZP_SECRET, RZP_WEBHOOK_SECRET, client=self.client
        )

    def _order_create(self, data: dict, **kwargs: Any) -> dict:
        order = {
            "id": _next("order"),
            "amount": data["amount"],
            "currency": data["currency"],
            "receipt": data.get("receipt"),
            "notes": data.get("notes"),
            "status": "created",
        }
        self.orders[order["id"]] = order
        return order

    def _order_payments(
        self, order_id: str, data: dict | None = None, **kwargs: Any
    ) -> dict:
        return {
            "items": [
                p for p in self.payments.values() if p.get("order_id") == order_id
            ]
        }

    def _payment_fetch(
        self, payment_id: str, data: dict | None = None, **kwargs: Any
    ) -> dict:
        if payment_id not in self.payments:
            raise BadRequestError("The id provided does not exist")
        return self.payments[payment_id]

    def _refund(self, payment_id: str, data: dict | None = None, **kwargs: Any) -> dict:
        if self.fail_refunds:
            raise BadRequestError(
                "The refund amount provided is greater than amount captured"
            )
        refund = {
            "id": _next("rfnd"),
            "payment_id": payment_id,
            "amount": data["amount"],
            "status": self.refund_status,
            "currency": "INR",
        }
        self.refunds.append(refund)
        return refund

    def _plan_create(self, data: dict, **kwargs: Any) -> dict:
        plan = {"id": _next("plan"), **data}
        self.plans[plan["id"]] = plan
        return plan

    def _subscription_create(self, data: dict, **kwargs: Any) -> dict:
        sub = {
            "id": _next("sub"),
            "plan_id": data["plan_id"],
            "status": "created",
            "notes": data.get("notes"),
        }
        self.subscriptions[sub["id"]] = sub
        return sub

    def _subscription_cancel(
        self, subscription_id: str, data: dict | None = None, **kwargs: Any
    ) -> dict:
        self.cancelled.append((subscription_id, data or {}))
        return {"id": subscription_id, "status": "cancelled"}

    def pay(
        self,
        order_id: str,
        *,
        amount: int | None = None,
        status: str = "captured",
        method: str = "upi",
        currency: str = "INR",
    ) -> str:
        expected = (self.orders.get(order_id) or {}).get("amount")
        if order_id in self.subscriptions:
            expected = self.plans[self.subscriptions[order_id]["plan_id"]]["item"][
                "amount"
            ]
        payment_id = _next("pay")
        self.payments[payment_id] = {
            "id": payment_id,
            "order_id": order_id,
            "status": status,
            "method": method,
            "amount": amount if amount is not None else expected,
            "currency": currency,
            "error_description": "Payment declined by bank"
            if status == "failed"
            else None,
            "card": {"last4": "1111", "network": "Visa"} if method == "card" else None,
        }
        return payment_id

    def checkout_signature(self, order_id: str, payment_id: str) -> str:
        return hmac.new(
            RZP_SECRET.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256
        ).hexdigest()

    def webhook(
        self,
        event: str,
        *,
        payment: dict | None = None,
        refund: dict | None = None,
        subscription: dict | None = None,
        event_id: str | None = None,
        secret: str = RZP_WEBHOOK_SECRET,
    ) -> tuple[bytes, dict[str, str]]:
        payload: dict[str, Any] = {}
        if payment is not None:
            payload["payment"] = {"entity": payment}
        if refund is not None:
            payload["refund"] = {"entity": refund}
        if subscription is not None:
            payload["subscription"] = {"entity": subscription}
        body = json.dumps(
            {
                "entity": "event",
                "event": event,
                "payload": payload,
                "created_at": int(time.time()),
            }
        ).encode()
        signature = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
        return body, {
            "x-razorpay-signature": signature,
            "x-razorpay-event-id": event_id or _next("evt"),
            "content-type": "application/json",
        }


class _Sessions:
    def __init__(self, fake: FakeStripe):
        self.fake = fake

    def create(self, params: dict, options: dict | None = None):
        key = (options or {}).get("idempotency_key")
        if key and key in self.fake.by_key:
            return self.fake.by_key[key]
        sid = _next("cs_test")
        item = params["line_items"][0]["price_data"]
        session = SimpleNamespace(
            id=sid,
            url=f"https://checkout.stripe.test/{sid}",
            mode=params["mode"],
            payment_status="unpaid",
            status="open",
            amount_total=item["unit_amount"],
            currency=item["currency"],
            payment_intent=None,
            subscription=None,
            invoice=None,
            metadata=params.get("metadata"),
        )
        self.fake.sessions[sid] = session
        self.fake.created.append(params)
        if key:
            self.fake.by_key[key] = session
        return session

    def retrieve(
        self, session_id: str, params: dict | None = None, options: dict | None = None
    ):
        return self.fake.sessions[session_id]


class FakeStripe:
    def __init__(self):
        self.sessions: dict[str, SimpleNamespace] = {}
        self.by_key: dict[str, SimpleNamespace] = {}
        self.created: list[dict] = []
        self.refunds: list[dict] = []
        self.subscription_updates: list[tuple[str, dict]] = []
        refunds = SimpleNamespace(create=self._refund)
        subscriptions = SimpleNamespace(
            update=self._sub_update, cancel=self._sub_cancel
        )
        invoice_payments = SimpleNamespace(
            list=lambda params, options=None: SimpleNamespace(
                data=[
                    SimpleNamespace(
                        payment={"payment_intent": f"pi_for_{params['invoice']}"}
                    )
                ]
            )
        )
        self.client = SimpleNamespace(
            v1=SimpleNamespace(
                checkout=SimpleNamespace(sessions=_Sessions(self)),
                refunds=refunds,
                subscriptions=subscriptions,
                invoice_payments=invoice_payments,
            )
        )

    def gateway(self) -> StripeGateway:
        return StripeGateway(
            "sk_test_fake",
            STRIPE_WEBHOOK_SECRET,
            "https://app.test/ok",
            "https://app.test/cancel",
            client=self.client,
        )

    def _refund(self, params: dict, options: dict | None = None):
        refund = SimpleNamespace(
            id=_next("re"),
            status="succeeded",
            amount=params["amount"],
            payment_intent=params["payment_intent"],
        )
        self.refunds.append(params)
        return refund

    def _sub_update(
        self, sub_id: str, params: dict | None = None, options: dict | None = None
    ):
        self.subscription_updates.append((sub_id, params or {}))

    def _sub_cancel(
        self, sub_id: str, params: dict | None = None, options: dict | None = None
    ):
        self.subscription_updates.append((sub_id, {"cancelled": True}))

    def complete(
        self, session_id: str, *, amount: int | None = None
    ) -> SimpleNamespace:
        session = self.sessions[session_id]
        session.payment_status, session.status = "paid", "complete"
        if amount is not None:
            session.amount_total = amount
        if session.mode == "subscription":
            session.subscription, session.invoice = _next("sub_test"), _next("in_test")
        else:
            session.payment_intent = _next("pi_test")
        return session

    def webhook(
        self,
        event_type: str,
        obj: dict,
        *,
        event_id: str | None = None,
        timestamp: int | None = None,
        secret: str = STRIPE_WEBHOOK_SECRET,
    ) -> tuple[bytes, dict[str, str]]:
        body = json.dumps(
            {
                "id": event_id or _next("evt"),
                "object": "event",
                "type": event_type,
                "created": int(time.time()),
                "data": {"object": obj},
            }
        ).encode()
        ts = timestamp or int(time.time())
        sig = hmac.new(
            secret.encode(), f"{ts}.".encode() + body, hashlib.sha256
        ).hexdigest()
        return body, {
            "stripe-signature": f"t={ts},v1={sig}",
            "content-type": "application/json",
        }
