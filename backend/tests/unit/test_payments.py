import json
import logging
import time
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logger import JSONFormatter
from app.integrations.payments.base import (
    ChargeState,
    Customer,
    EventKind,
    OrderRequest,
    RecurringRequest,
    from_minor_units,
    sanitize,
    to_minor_units,
)
from app.models.enums import BillingInterval
from app.models.enums import PaymentStatus as P
from app.responses.exceptions import (
    BadGatewayException,
    BadRequestException,
    UnauthorizedException,
)
from app.services.billing_tax import compute_tax, split_refund
from app.services.payment_service import can_transition, webhook_backoff
from tests.payment_fakes import FakeRazorpay, FakeStripe

ORDER = OrderRequest(
    reference="att-1",
    amount=Decimal("499.00"),
    currency="INR",
    description="Monthly plan",
    customer=Customer(email="a@b.co", name="Asha"),
    notes={"payment_id": "p1"},
)


def test_minor_units_are_exact():
    assert to_minor_units(Decimal("499.00")) == 49900
    assert to_minor_units(Decimal(4999)) == 499900
    assert to_minor_units(Decimal("0.10")) == 10
    assert from_minor_units(49900) == Decimal("499.00")
    with pytest.raises(ValueError):
        to_minor_units(Decimal("1.005"))


@pytest.mark.parametrize(
    ("price", "base", "tax"),
    [
        ("499.00", "422.88", "76.12"),
        ("4999.00", "4236.44", "762.56"),
        ("1.00", "0.85", "0.15"),
    ],
)
def test_gst_included_in_price(price, base, tax):
    result = compute_tax(Decimal(price), Decimal(18), inclusive=True)
    assert (result.base, result.tax, result.total) == (
        Decimal(base),
        Decimal(tax),
        Decimal(price),
    )
    assert result.base + result.tax == result.total


def test_gst_added_on_top_and_zero_rate():
    added = compute_tax(Decimal("499.00"), Decimal(18), inclusive=False)
    assert (added.base, added.tax, added.total) == (
        Decimal("499.00"),
        Decimal("89.82"),
        Decimal("588.82"),
    )
    none = compute_tax(Decimal("499.00"), Decimal(0), inclusive=True)
    assert (none.tax, none.total) == (Decimal("0.00"), Decimal("499.00"))


def test_refund_tax_split_is_proportional():
    assert split_refund(Decimal("499.00"), Decimal("499.00"), Decimal("76.12")) == (
        Decimal("422.88"),
        Decimal("76.12"),
    )
    base, tax = split_refund(Decimal("100.00"), Decimal("499.00"), Decimal("76.12"))
    assert base + tax == Decimal("100.00") and tax == Decimal("15.25")


@pytest.mark.parametrize(
    ("old", "new", "ok"),
    [
        (P.PENDING, P.PROCESSING, True),
        (P.PENDING, P.SUCCESS, True),
        (P.PENDING, P.REFUNDED, False),
        (P.PROCESSING, P.SUCCESS, True),
        (P.FAILED, P.PENDING, True),
        (P.FAILED, P.SUCCESS, True),
        (P.CANCELLED, P.SUCCESS, True),
        (P.CANCELLED, P.PENDING, False),
        (P.SUCCESS, P.FAILED, False),
        (P.SUCCESS, P.PARTIALLY_REFUNDED, True),
        (P.PARTIALLY_REFUNDED, P.REFUNDED, True),
        (P.REFUNDED, P.SUCCESS, False),
    ],
)
def test_payment_transitions(old, new, ok):
    assert can_transition(old, new) is ok


def test_webhook_backoff_grows_and_caps():
    assert [webhook_backoff(n).total_seconds() / 60 for n in (1, 2, 3, 4)] == [
        1,
        2,
        4,
        8,
    ]
    assert webhook_backoff(30).total_seconds() == 6 * 3600


async def test_razorpay_order_in_paise_with_payment_methods():
    fake = FakeRazorpay()
    order = await fake.gateway().create_order(ORDER)
    created = fake.orders[order.order_id]
    assert (
        created["amount"] == 49900
        and created["currency"] == "INR"
        and created["receipt"] == "att-1"
    )
    assert order.client_data["key_id"].startswith("rzp_test_")
    assert order.client_data["method"] == {
        "upi": True,
        "card": True,
        "netbanking": True,
    }
    assert "secret" not in json.dumps(order.client_data)


async def test_razorpay_recurring_creates_plan_once_then_reuses_it():
    fake = FakeRazorpay()
    request = RecurringRequest(
        **ORDER.__dict__,
        interval=BillingInterval.YEAR,
        plan_code="yearly",
        total_cycles=10,
    )
    first = await fake.gateway().create_recurring(request)
    assert (
        first.gateway_plan_id in fake.plans
        and fake.plans[first.gateway_plan_id]["period"] == "yearly"
    )
    again = await fake.gateway().create_recurring(
        RecurringRequest(
            **{**request.__dict__, "gateway_plan_id": first.gateway_plan_id}
        )
    )
    assert (
        len(fake.plans) == 1
        and again.client_data["subscription_id"] in fake.subscriptions
    )


async def test_razorpay_fetch_charge_states():
    fake = FakeRazorpay()
    gateway = fake.gateway()
    order = await gateway.create_order(ORDER)
    assert (await gateway.fetch_charge(order.order_id)).state == ChargeState.PENDING
    fake.pay(order.order_id, status="failed")
    assert (await gateway.fetch_charge(order.order_id)).state == ChargeState.FAILED
    pid = fake.pay(order.order_id)
    charge = await gateway.fetch_charge(order.order_id)
    assert (
        charge.state,
        charge.provider_payment_id,
        charge.amount_minor,
        charge.method,
    ) == (ChargeState.PAID, pid, 49900, "upi")


async def test_razorpay_sdk_errors_become_external_service_errors():
    fake = FakeRazorpay()
    fake.fail_refunds = True
    with pytest.raises(BadGatewayException):
        await fake.gateway().refund("pay_x", 100, "r1", {})


def test_razorpay_checkout_signature():
    fake = FakeRazorpay()
    gateway = fake.gateway()
    gateway.verify_client_signature(
        "order_1", "pay_1", fake.checkout_signature("order_1", "pay_1")
    )
    with pytest.raises(BadRequestException):
        gateway.verify_client_signature("order_1", "pay_1", "0" * 64)
    with pytest.raises(BadRequestException):
        gateway.verify_client_signature(
            "order_2", "pay_1", fake.checkout_signature("order_1", "pay_1")
        )


def test_razorpay_webhooks_are_verified_and_parsed():
    fake = FakeRazorpay()
    gateway = fake.gateway()
    body, headers = fake.webhook(
        "payment.captured",
        payment={
            "id": "pay_1",
            "order_id": "order_1",
            "amount": 49900,
            "currency": "INR",
            "method": "card",
            "card": {"last4": "1111"},
        },
        event_id="evt_a",
    )
    event = gateway.parse_webhook(body, headers)
    assert (event.kind, event.order_id, event.amount_minor, event.event_id) == (
        EventKind.PAYMENT_SUCCEEDED,
        "order_1",
        49900,
        "evt_a",
    )
    assert event.payload["payload"]["payment"]["entity"]["card"] == "[redacted]"
    with pytest.raises(UnauthorizedException):
        gateway.parse_webhook(body + b" ", headers)
    _, wrong = fake.webhook("payment.captured", payment={}, secret="other")
    with pytest.raises(UnauthorizedException):
        gateway.parse_webhook(body, wrong)


@pytest.mark.parametrize(
    ("name", "kind"),
    [
        ("payment.failed", EventKind.PAYMENT_FAILED),
        ("refund.processed", EventKind.REFUND_PROCESSED),
        ("subscription.charged", EventKind.RECURRING_CHARGED),
        ("subscription.halted", EventKind.RECURRING_FAILED),
        ("subscription.cancelled", EventKind.RECURRING_CANCELLED),
        ("order.notification", EventKind.IGNORED),
    ],
)
def test_razorpay_event_kinds(name, kind):
    fake = FakeRazorpay()
    body, headers = fake.webhook(
        name,
        payment={"id": "pay_1"},
        refund={"id": "rfnd_1"},
        subscription={"id": "sub_1"},
    )
    assert fake.gateway().parse_webhook(body, headers).kind == kind


async def test_stripe_checkout_session_with_idempotency_key():
    fake = FakeStripe()
    gateway = fake.gateway()
    order = await gateway.create_order(ORDER)
    params = fake.created[0]
    assert (
        params["mode"] == "payment"
        and params["line_items"][0]["price_data"]["unit_amount"] == 49900
    )
    assert params["line_items"][0]["price_data"]["currency"] == "inr"
    assert order.client_data["checkout_url"].startswith("https://")
    assert (await gateway.create_order(ORDER)).order_id == order.order_id


async def test_stripe_recurring_uses_subscription_mode():
    fake = FakeStripe()
    await fake.gateway().create_recurring(
        RecurringRequest(**ORDER.__dict__, interval=BillingInterval.MONTH)
    )
    assert fake.created[0]["mode"] == "subscription"
    assert fake.created[0]["line_items"][0]["price_data"]["recurring"] == {
        "interval": "month"
    }


async def test_stripe_fetch_charge_and_refund_of_subscription_invoice():
    fake = FakeStripe()
    gateway = fake.gateway()
    order = await gateway.create_order(ORDER)
    assert (await gateway.fetch_charge(order.order_id)).state == ChargeState.PENDING
    fake.complete(order.order_id)
    charge = await gateway.fetch_charge(order.order_id)
    assert (
        charge.state == ChargeState.PAID
        and charge.amount_minor == 49900
        and charge.currency == "INR"
    )
    refund = await gateway.refund("in_test_1", 1000, "r1", {})
    assert (
        fake.refunds[0]["payment_intent"] == "pi_for_in_test_1"
        and refund.amount_minor == 1000
    )


def test_stripe_webhooks_signatures_and_replays():
    fake = FakeStripe()
    gateway = fake.gateway()
    body, headers = fake.webhook(
        "checkout.session.completed",
        {
            "id": "cs_1",
            "payment_status": "paid",
            "amount_total": 49900,
            "currency": "inr",
            "payment_intent": "pi_1",
        },
    )
    event = gateway.parse_webhook(body, headers)
    assert (event.kind, event.order_id, event.currency) == (
        EventKind.PAYMENT_SUCCEEDED,
        "cs_1",
        "INR",
    )
    with pytest.raises(UnauthorizedException):
        gateway.parse_webhook(body, {"stripe-signature": "t=1,v1=bad"})
    old_body, old_headers = fake.webhook(
        "checkout.session.completed", {"id": "cs_1"}, timestamp=int(time.time()) - 3600
    )
    with pytest.raises(UnauthorizedException):
        gateway.parse_webhook(old_body, old_headers)


def test_stripe_renewal_invoice_maps_to_recurring_charge():
    fake = FakeStripe()
    body, headers = fake.webhook(
        "invoice.paid",
        {
            "id": "in_9",
            "billing_reason": "subscription_cycle",
            "amount_paid": 49900,
            "currency": "inr",
            "parent": {"subscription_details": {"subscription": "sub_9"}},
        },
    )
    event = fake.gateway().parse_webhook(body, headers)
    assert (event.kind, event.provider_subscription_id, event.provider_payment_id) == (
        EventKind.RECURRING_CHARGED,
        "sub_9",
        "in_9",
    )
    first_body, first_headers = fake.webhook(
        "invoice.paid", {"id": "in_1", "billing_reason": "subscription_create"}
    )
    assert (
        fake.gateway().parse_webhook(first_body, first_headers).kind
        == EventKind.IGNORED
    )


def test_sanitize_and_log_redaction():
    assert sanitize({"a": {"card": {"number": "4111"}, "id": "x"}, "vpa": "a@upi"}) == {
        "a": {"card": "[redacted]", "id": "x"},
        "vpa": "[redacted]",
    }
    record = logging.makeLogRecord(
        {
            "msg": "m",
            "razorpay_signature": "abc",
            "payload": {"key_secret": "s", "amount": 1},
        }
    )
    line = json.loads(JSONFormatter().format(record))
    assert line["razorpay_signature"] == "[redacted]"
    assert line["payload"] == {"key_secret": "[redacted]", "amount": 1}


def test_payment_environment_must_match_keys():
    base = {"_env_file": None, "DATABASE_URL": "x"}
    assert Settings(**base, RAZORPAY_KEY_ID="rzp_test_1").PAYMENT_ENVIRONMENT == "test"
    with pytest.raises(ValidationError, match="RAZORPAY_KEY_ID"):
        Settings(**base, RAZORPAY_KEY_ID="rzp_live_1")
    with pytest.raises(ValidationError, match="STRIPE_SECRET_KEY"):
        Settings(**base, PAYMENT_ENVIRONMENT="live", STRIPE_SECRET_KEY="sk_test_1")


def test_invoice_pdf_renders():
    from datetime import UTC, datetime

    from app.models import Invoice
    from app.models.enums import InvoiceKind
    from app.services.invoice_service import render_pdf

    invoice = Invoice(
        invoice_number="INV-2026-000001",
        kind=InvoiceKind.INVOICE,
        amount=Decimal("422.88"),
        tax_amount=Decimal("76.12"),
        tax_rate=Decimal(18),
        total_amount=Decimal("499.00"),
        currency="INR",
        payment_reference="pay_1",
        issued_at=datetime.now(UTC),
        seller={"name": "LLM Chatbox", "gstin": "29ABCDE1234F1Z5"},
        customer={"name": "Asha", "email": "a@b.co"},
        details={"description": "Monthly plan (monthly)"},
    )
    pdf = render_pdf(invoice)
    assert pdf.startswith(b"%PDF") and len(pdf) > 1000
