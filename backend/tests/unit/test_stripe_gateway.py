"""StripeGateway branches not covered by the round-trip tests: SDK error mapping, session
states, every webhook event kind and invoice -> payment-intent lookups. Uses FakeStripe."""

from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import stripe

from app.integrations.payments.base import ChargeState, EventKind, RefundState
from app.integrations.payments.stripe_gateway import StripeGateway, _id
from app.responses.exceptions import BadGatewayException
from tests.payment_fakes import FakeStripe


def _event(gateway: StripeGateway, event_type: str, obj: dict, created=1_700_000_000):
    return gateway.event_from_payload(
        {"type": event_type, "created": created, "data": {"object": obj}}, "evt_1"
    )


def test_id_accepts_strings_dicts_and_objects():
    assert _id(None) is None
    assert _id("pi_1") == "pi_1"
    assert _id({"id": "pi_2"}) == "pi_2"
    assert _id(SimpleNamespace(id="pi_3")) == "pi_3"
    assert _id(object()) is None


def test_gateway_builds_a_real_client_when_none_is_given():
    gateway = StripeGateway("sk_test_x", "whsec", "https://ok", "https://cancel")
    assert isinstance(gateway.client, stripe.StripeClient)


async def test_invalid_request_errors_carry_the_reason():
    fake = FakeStripe()

    def reject(*args, **kwargs):
        raise stripe.InvalidRequestError("No such session", param="id")

    fake.client.v1.checkout.sessions.retrieve = reject
    with pytest.raises(BadGatewayException) as info:
        await fake.gateway().fetch_charge("cs_missing")
    assert info.value.message == "Stripe rejected the request"
    assert "No such session" in info.value.details["reason"]


async def test_other_stripe_errors_are_bad_gateway():
    fake = FakeStripe()

    def down(*args, **kwargs):
        raise stripe.APIConnectionError("network down")

    fake.client.v1.subscriptions.cancel = down
    with pytest.raises(BadGatewayException) as info:
        await fake.gateway().cancel_recurring("sub_1", at_period_end=False)
    assert info.value.message == "Could not complete the Stripe request"


async def test_fetch_charge_expired_and_paid_subscription_sessions():
    fake = FakeStripe()
    gateway = fake.gateway()
    fake.sessions["cs_expired"] = SimpleNamespace(
        payment_status="unpaid", status="expired"
    )
    expired = await gateway.fetch_charge("cs_expired")
    assert expired.state == ChargeState.FAILED
    assert expired.failure_reason == "Checkout session expired"

    fake.sessions["cs_sub"] = SimpleNamespace(
        payment_status="paid",
        status="complete",
        payment_intent=None,
        invoice=SimpleNamespace(id="in_7"),
        subscription={"id": "sub_7"},
        amount_total=99900,
        currency=None,
    )
    paid = await gateway.fetch_charge("cs_sub", recurring=True)
    assert paid.state == ChargeState.PAID
    assert (paid.provider_payment_id, paid.provider_subscription_id) == (
        "in_7",
        "sub_7",
    )
    assert paid.currency == "" and paid.method == "card"


def test_checkout_events():
    gateway = FakeStripe().gateway()
    unpaid = _event(gateway, "checkout.session.completed", {"payment_status": "unpaid"})
    assert unpaid.kind == EventKind.IGNORED
    assert unpaid.event_id == "evt_1"
    assert unpaid.occurred_at == datetime.fromtimestamp(1_700_000_000, UTC)

    async_paid = _event(
        gateway,
        "checkout.session.async_payment_succeeded",
        {
            "id": "cs_2",
            "payment_status": "paid",
            "invoice": "in_2",
            "subscription": "sub_2",
            "amount_total": 100,
        },
    )
    assert async_paid.kind == EventKind.PAYMENT_SUCCEEDED
    assert async_paid.provider_payment_id == "in_2"
    assert async_paid.provider_subscription_id == "sub_2"
    assert async_paid.currency == ""

    failed = _event(gateway, "checkout.session.async_payment_failed", {"id": "cs_3"})
    assert (failed.kind, failed.order_id, failed.failure_reason) == (
        EventKind.PAYMENT_FAILED,
        "cs_3",
        "Payment failed",
    )
    expired = _event(gateway, "checkout.session.expired", {"id": "cs_4"}, created=None)
    assert expired.failure_reason == "Checkout session expired"
    assert expired.occurred_at is None


def test_subscription_and_invoice_events():
    gateway = FakeStripe().gateway()
    failed = _event(
        gateway,
        "invoice.payment_failed",
        {"parent": {"subscription_details": {"subscription": {"id": "sub_5"}}}},
    )
    assert (failed.kind, failed.provider_subscription_id) == (
        EventKind.RECURRING_FAILED,
        "sub_5",
    )
    assert failed.failure_reason == "Renewal payment failed"
    no_parent = _event(gateway, "invoice.payment_failed", {"parent": None})
    assert no_parent.provider_subscription_id is None

    cancelled = _event(gateway, "customer.subscription.deleted", {"id": "sub_6"})
    assert (cancelled.kind, cancelled.provider_subscription_id) == (
        EventKind.RECURRING_CANCELLED,
        "sub_6",
    )
    assert _event(gateway, "customer.created", {}).kind == EventKind.IGNORED
    assert gateway.event_from_payload({}, "evt_2").kind == EventKind.IGNORED


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        ("succeeded", EventKind.REFUND_PROCESSED),
        ("failed", EventKind.REFUND_FAILED),
        ("canceled", EventKind.REFUND_FAILED),
        ("pending", EventKind.IGNORED),
        (None, EventKind.IGNORED),
    ],
)
@pytest.mark.parametrize(
    "event_type", ["refund.created", "refund.updated", "charge.refund.updated"]
)
def test_refund_events(event_type, status, kind):
    obj = {"id": "re_1", "payment_intent": {"id": "pi_1"}, "amount": 500}
    if status is not None:
        obj["status"] = status
    obj["currency"] = "inr"
    event = _event(FakeStripe().gateway(), event_type, obj)
    assert event.kind == kind
    if kind != EventKind.IGNORED:
        assert (event.provider_refund_id, event.provider_payment_id) == ("re_1", "pi_1")
        assert (event.amount_minor, event.currency) == (500, "INR")


async def test_refund_of_a_payment_intent_skips_the_invoice_lookup():
    fake = FakeStripe()

    def list_payments(*args, **kwargs):
        raise AssertionError("no invoice lookup for a payment intent")

    fake.client.v1.invoice_payments.list = list_payments
    refund = await fake.gateway().refund("pi_9", 700, "r9", {"refund_id": "x"})
    assert fake.refunds == [
        {"payment_intent": "pi_9", "amount": 700, "metadata": {"refund_id": "x"}}
    ]
    assert refund.state == RefundState.PROCESSED and refund.amount_minor == 700


async def test_refund_status_pending_when_stripe_has_not_settled_it():
    fake = FakeStripe()
    fake.client.v1.refunds.create = lambda params, options=None: SimpleNamespace(
        id="re_p", status="pending", amount=params["amount"]
    )
    refund = await fake.gateway().refund("pi_1", 100, "r1", {})
    assert refund.state == RefundState.PENDING


async def test_invoice_payment_lookup_with_object_payments_and_no_match():
    fake = FakeStripe()
    gateway = fake.gateway()
    fake.client.v1.invoice_payments.list = lambda params, options=None: SimpleNamespace(
        data=[
            SimpleNamespace(payment={"payment_intent": None}),
            SimpleNamespace(payment=SimpleNamespace(payment_intent="pi_obj")),
        ]
    )
    await gateway.refund("in_1", 100, "r1", {})
    assert fake.refunds[-1]["payment_intent"] == "pi_obj"

    fake.client.v1.invoice_payments.list = lambda params, options=None: SimpleNamespace(
        data=[SimpleNamespace(payment=None)]
    )
    with pytest.raises(BadGatewayException):
        await gateway.refund("in_2", 100, "r2", {})


async def test_cancel_recurring_at_period_end_or_now():
    fake = FakeStripe()
    gateway = fake.gateway()
    await gateway.cancel_recurring("sub_1")
    await gateway.cancel_recurring("sub_2", at_period_end=False)
    assert fake.subscription_updates == [
        ("sub_1", {"cancel_at_period_end": True}),
        ("sub_2", {"cancelled": True}),
    ]
