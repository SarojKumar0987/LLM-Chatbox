"""GraphQL: payments, mandates, refunds, invoices and billing profiles. Webhooks and the invoice
PDF stay plain HTTP (/api/webhooks/*, /api/invoices/{id}/pdf). Gateway SDK calls are faked."""

import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.integrations.payments.razorpay_gateway import RazorpayGateway
from app.models import (
    Invoice,
    Notification,
    Payment,
    PaymentWebhook,
    Refund,
    Subscription,
)
from app.models.enums import SubscriptionStatus
from tests.integration.conftest import auth, gql, register_and_login
from tests.integration.helpers import (
    latest_attempt,
    make_admin,
    payment_service,
    pending_payment,
    subscribe,
    user_by_email,
)

pytestmark = pytest.mark.integration
EMAIL = "user@example.com"

CHECKOUT_FIELDS = """paymentId attemptId subscriptionId provider orderId status recurring amount baseAmount
taxAmount taxRate currency clientData"""
CHECKOUT = f"""mutation($i: CheckoutInput!, $key: String) {{
  checkout(input: $i, idempotencyKey: $key) {{ {CHECKOUT_FIELDS} }} }}"""
PAYMENT_FIELDS = (
    """id status method amount amountRefunded failureReason environment purpose"""
)
PAYMENT = f"""query($id: UUID!) {{ payment(id: $id) {{ {PAYMENT_FIELDS}
  attempts {{ status providerOrderId }} refunds {{ id }} }} }}"""
VERIFY = f"""mutation($i: RazorpayVerifyInput!) {{ verifyRazorpayPayment(input: $i) {{ {PAYMENT_FIELDS} }} }}"""
INVOICES = """{ invoices { total items { id kind invoiceNumber amount taxAmount totalAmount paymentReference
  customer details originalInvoiceId } } }"""
REFUND = """mutation($id: UUID!, $i: RefundInput!, $key: String) {
  refundPayment(paymentId: $id, input: $i, idempotencyKey: $key) { id status amount } }"""
CURRENT = "{ currentSubscription { autoRenew currentPeriodStart currentPeriodEnd plan { id code } } }"


async def plan_ids(client) -> dict[str, str]:
    return {
        p["code"]: p["id"]
        for p in (await gql(client, "{ plans { id code } }")).ok()["plans"]
    }


async def checkout(
    client,
    headers,
    plan_code="monthly",
    provider="RAZORPAY",
    key=None,
    auto_renew=False,
):
    plan_id = (await plan_ids(client))[plan_code]
    return await gql(
        client,
        CHECKOUT,
        {
            "i": {"planId": plan_id, "provider": provider, "autoRenew": auto_renew},
            "key": key,
        },
        headers,
    )


async def current(client, headers) -> dict:
    return (await gql(client, CURRENT, headers=headers)).ok()["currentSubscription"]


async def current_plan(client, headers) -> str:
    return (await current(client, headers))["plan"]["code"]


async def payment(client, headers, payment_id) -> dict:
    return (await gql(client, PAYMENT, {"id": payment_id}, headers)).ok()["payment"]


async def razorpay_verify(client, ctx, headers, order_id, pay_id, signature=None):
    return await gql(
        client,
        VERIFY,
        {
            "i": {
                "razorpayOrderId": order_id,
                "razorpayPaymentId": pay_id,
                "razorpaySignature": signature
                or ctx.razorpay.checkout_signature(order_id, pay_id),
            }
        },
        headers,
    )


async def webhook(client, ctx, event, **kwargs):
    body, headers = ctx.razorpay.webhook(event, **kwargs)
    return await client.post("/api/webhooks/razorpay", content=body, headers=headers)


async def refund(client, headers, payment_id, key=None, **values):
    return await gql(
        client, REFUND, {"id": str(payment_id), "i": values, "key": key}, headers
    )


async def test_checkout_creates_pending_payment_with_server_side_amount_and_gst(
    client, ctx
):
    headers = await register_and_login(client)
    plan_id = (await plan_ids(client))["monthly"]
    tampered = await gql(
        client,
        CHECKOUT,
        {"i": {"planId": plan_id, "provider": "RAZORPAY", "amount": "1.00"}},
        headers,
    )
    assert tampered.data is None and tampered.errors
    assert not ctx.razorpay.orders

    body = (await checkout(client, headers)).ok()["checkout"]
    assert (body["amount"], body["baseAmount"], body["taxAmount"], body["taxRate"]) == (
        "499.00",
        "422.88",
        "76.12",
        "18.00",
    )
    assert (
        body["status"] == "PENDING"
        and body["currency"] == "INR"
        and body["recurring"] is False
    )
    order = ctx.razorpay.orders[body["orderId"]]
    assert order["amount"] == 49900 and order["currency"] == "INR"
    assert body["clientData"]["key_id"].startswith("rzp_test_")
    assert "secret" not in str(body["clientData"]).lower()
    detail = (await gql(client, PAYMENT, {"id": body["paymentId"]}, headers)).ok()[
        "payment"
    ]
    assert detail["environment"] == "test" and len(detail["attempts"]) == 1
    assert await current_plan(client, headers) == "free"


async def test_successful_payment_activates_and_issues_invoice(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers, plan_code="yearly")).ok()["checkout"]
    pay_id = ctx.razorpay.pay(body["orderId"], method="card")
    verified = (
        await razorpay_verify(client, ctx, headers, body["orderId"], pay_id)
    ).ok()["verifyRazorpayPayment"]
    assert verified["status"] == "SUCCESS" and verified["method"] == "card"
    assert await current_plan(client, headers) == "yearly"

    invoices = (await gql(client, INVOICES, headers=headers)).ok()["invoices"]["items"]
    assert len(invoices) == 1
    invoice = invoices[0]
    assert invoice["invoiceNumber"].startswith(f"INV-{datetime.now(UTC).year}-")
    assert (invoice["amount"], invoice["taxAmount"], invoice["totalAmount"]) == (
        "4236.44",
        "762.56",
        "4999.00",
    )
    assert (
        invoice["paymentReference"] == pay_id and invoice["customer"]["email"] == EMAIL
    )
    assert invoice["details"]["period_end"]
    one = (
        await gql(
            client,
            "query($id: UUID!) { invoice(id: $id) { id } }",
            {"id": invoice["id"]},
            headers,
        )
    ).ok()
    assert one["invoice"]["id"] == invoice["id"]
    pdf = await client.get(f"/api/invoices/{invoice['id']}/pdf", headers=auth(headers))
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert (
        pdf.content.startswith(b"%PDF") and "no-store" in pdf.headers["cache-control"]
    )

    other = await register_and_login(client, "other@example.com")
    assert (
        await client.get(f"/api/invoices/{invoice['id']}/pdf", headers=auth(other))
    ).status_code == 404
    assert (
        await gql(client, PAYMENT, {"id": body["paymentId"]}, other)
    ).code == "NOT_FOUND"
    assert (
        await gql(
            client,
            "query($id: UUID!) { invoice(id: $id) { id } }",
            {"id": invoice["id"]},
            other,
        )
    ).code == "NOT_FOUND"
    async with ctx.session_factory() as session:
        types = (await session.execute(select(Notification.type))).scalars().all()
    assert "payment_succeeded" in types


async def test_invalid_signature_and_unpaid_order_do_not_activate(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    bad = await razorpay_verify(
        client, ctx, headers, body["orderId"], "pay_fake", signature="0" * 64
    )
    assert bad.code == "BAD_REQUEST"
    unpaid = await razorpay_verify(client, ctx, headers, body["orderId"], "pay_missing")
    assert unpaid.code == "BAD_GATEWAY"
    missing_order = await gql(
        client,
        VERIFY,
        {"i": {"razorpayPaymentId": "pay_x", "razorpaySignature": "s"}},
        headers,
    )
    assert missing_order.code == "BAD_REQUEST"
    assert await current_plan(client, headers) == "free"


async def test_amount_manipulation_is_rejected(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    pay_id = ctx.razorpay.pay(body["orderId"], amount=100)
    assert (
        await razorpay_verify(client, ctx, headers, body["orderId"], pay_id)
    ).code == "BAD_REQUEST"
    detail = await payment(client, headers, body["paymentId"])
    assert detail["status"] == "FAILED" and "didn't match" in detail["failureReason"]
    assert await current_plan(client, headers) == "free"

    wrong_currency = (await checkout(client, headers, plan_code="yearly")).ok()[
        "checkout"
    ]
    pay_usd = ctx.razorpay.pay(wrong_currency["orderId"], currency="USD")
    assert (
        await razorpay_verify(client, ctx, headers, wrong_currency["orderId"], pay_usd)
    ).code == "BAD_REQUEST"


async def test_failed_payment_keeps_free_plan_and_can_be_retried(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    failed_id = ctx.razorpay.pay(body["orderId"], status="failed")
    response = await webhook(
        client, ctx, "payment.failed", payment=ctx.razorpay.payments[failed_id]
    )
    assert response.json()["message"] == "payment_failed"
    detail = await payment(client, headers, body["paymentId"])
    assert (
        detail["status"] == "FAILED"
        and detail["failureReason"] == "Payment declined by bank"
    )
    assert await current_plan(client, headers) == "free"

    retry = (
        await gql(
            client,
            f"mutation($id: UUID!) {{ retryPayment(paymentId: $id) {{ {CHECKOUT_FIELDS} }} }}",
            {"id": body["paymentId"]},
            headers,
        )
    ).ok()["retryPayment"]
    new_order = retry["orderId"]
    assert new_order != body["orderId"] and retry["status"] == "PENDING"
    pay_id = ctx.razorpay.pay(new_order)
    verified = (await razorpay_verify(client, ctx, headers, new_order, pay_id)).ok()[
        "verifyRazorpayPayment"
    ]
    assert verified["status"] == "SUCCESS"
    assert await current_plan(client, headers) == "monthly"
    detail = await payment(client, headers, body["paymentId"])
    assert [a["status"] for a in detail["attempts"]] == ["FAILED", "SUCCEEDED"]


async def test_pending_payment_can_be_cancelled(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    cancelled = (
        await gql(
            client,
            "mutation($id: UUID!) { cancelPayment(paymentId: $id) { status } }",
            {"id": body["paymentId"]},
            headers,
        )
    ).ok()["cancelPayment"]
    assert cancelled["status"] == "CANCELLED"
    listed = (
        await gql(client, "{ payments { total items { id status } } }", headers=headers)
    ).ok()["payments"]
    assert listed["total"] == 1 and listed["items"][0]["status"] == "CANCELLED"


async def test_duplicate_and_out_of_order_webhooks(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    pay_id = ctx.razorpay.pay(body["orderId"])
    payment_entity = ctx.razorpay.payments[pay_id]

    captured_body, captured_headers = ctx.razorpay.webhook(
        "payment.captured", payment=payment_entity, event_id="evt_1"
    )
    assert (
        await client.post(
            "/api/webhooks/razorpay", content=captured_body, headers=captured_headers
        )
    ).json()["message"] == "payment_succeeded"
    assert (
        await client.post(
            "/api/webhooks/razorpay", content=captured_body, headers=captured_headers
        )
    ).json()["message"] == "duplicate"
    late = await webhook(
        client, ctx, "payment.failed", payment={**payment_entity, "status": "failed"}
    )
    assert late.status_code == 200
    assert (await payment(client, headers, body["paymentId"]))["status"] == "SUCCESS"
    async with ctx.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Invoice)) == 1
        assert (
            await session.scalar(select(func.count()).select_from(PaymentWebhook)) == 2
        )


async def test_refund_webhook_before_its_payment_is_retried_later(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers)).ok()["checkout"]
    pay_id = ctx.razorpay.pay(body["orderId"])
    early = await webhook(
        client,
        ctx,
        "refund.processed",
        refund={
            "id": "rfnd_ext",
            "payment_id": pay_id,
            "amount": 10000,
            "currency": "INR",
        },
    )
    assert early.json()["message"] == "deferred"
    (await razorpay_verify(client, ctx, headers, body["orderId"], pay_id)).ok()

    async with ctx.session_factory() as session:
        counts = await payment_service(session, ctx).retry_webhooks(
            datetime.now(UTC) + timedelta(hours=1)
        )
    assert counts == {"refund_processed": 1}
    detail = await payment(client, headers, body["paymentId"])
    assert (
        detail["status"] == "PARTIALLY_REFUNDED"
        and detail["amountRefunded"] == "100.00"
    )
    assert await current_plan(client, headers) == "monthly"


async def test_bad_webhook_signatures_are_rejected(client, ctx):
    body, headers = ctx.razorpay.webhook("payment.captured", payment={}, secret="wrong")
    rejected = await client.post(
        "/api/webhooks/razorpay", content=body, headers=headers
    )
    assert (
        rejected.status_code == 401
        and rejected.json()["error"]["code"] == "UNAUTHENTICATED"
    )
    stripe_body, stripe_headers = ctx.stripe.webhook(
        "checkout.session.completed", {"id": "cs_x"}, secret="wrong"
    )
    assert (
        await client.post(
            "/api/webhooks/stripe", content=stripe_body, headers=stripe_headers
        )
    ).status_code == 401
    unsigned = await client.post("/api/webhooks/razorpay", content=body)
    assert unsigned.status_code in (400, 401)
    async with ctx.session_factory() as session:
        assert (
            await session.scalar(select(func.count()).select_from(PaymentWebhook)) == 0
        )


async def test_idempotency_key_returns_the_same_checkout(client, ctx):
    headers = await register_and_login(client)
    first = (await checkout(client, headers, key="buy-1")).ok()["checkout"]
    again = (await checkout(client, headers, key="buy-1")).ok()["checkout"]
    assert (
        again["paymentId"] == first["paymentId"]
        and again["orderId"] == first["orderId"]
    )
    assert len(ctx.razorpay.orders) == 1
    assert (
        await checkout(client, headers, plan_code="yearly", key="buy-1")
    ).code == "CONFLICT"
    assert (await checkout(client, headers, key="x" * 101)).code == "VALIDATION_ERROR"


async def test_concurrent_checkouts_create_one_payment(client, ctx):
    headers = await register_and_login(client)
    results = await asyncio.gather(*(checkout(client, headers) for _ in range(5)))
    assert len({r.ok()["checkout"]["paymentId"] for r in results}) == 1
    async with ctx.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Payment)) == 1
    assert len(ctx.razorpay.orders) == 1


async def test_stripe_checkout_and_confirmation(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers, provider="STRIPE")).ok()["checkout"]
    assert body["clientData"]["checkout_url"].startswith("https://")
    confirm = "mutation($s: String!) { confirmStripePayment(sessionId: $s) { status } }"
    pending = (await gql(client, confirm, {"s": body["orderId"]}, headers)).ok()[
        "confirmStripePayment"
    ]
    assert pending["status"] == "PROCESSING"
    assert await current_plan(client, headers) == "free"
    ctx.stripe.complete(body["orderId"])
    done = (await gql(client, confirm, {"s": body["orderId"]}, headers)).ok()[
        "confirmStripePayment"
    ]
    assert done["status"] == "SUCCESS"
    assert await current_plan(client, headers) == "monthly"
    assert (await gql(client, confirm, {"s": ""}, headers)).code == "VALIDATION_ERROR"


async def test_mandate_renewals_extend_validity_and_cancellation_stops_them(
    client, ctx
):
    headers = await register_and_login(client)
    body = (await checkout(client, headers, auto_renew=True)).ok()["checkout"]
    sub_id = body["orderId"]
    assert body["recurring"] is True and sub_id in ctx.razorpay.subscriptions
    async with ctx.session_factory() as session:
        monthly = (
            (
                await session.execute(
                    select(Subscription).where(
                        Subscription.status == SubscriptionStatus.PENDING
                    )
                )
            )
            .scalar_one()
            .plan_id
        )

    first = ctx.razorpay.pay(sub_id)
    charged = await webhook(
        client,
        ctx,
        "subscription.charged",
        subscription={"id": sub_id},
        payment=ctx.razorpay.payments[first],
    )
    assert charged.json()["message"] == "first_charge"
    sub = await current(client, headers)
    assert sub["plan"]["code"] == "monthly" and sub["autoRenew"] is True
    first_end = sub["currentPeriodEnd"]

    renewal = ctx.razorpay.pay(sub_id)
    renewed = await webhook(
        client,
        ctx,
        "subscription.charged",
        subscription={"id": sub_id},
        payment=ctx.razorpay.payments[renewal],
    )
    assert renewed.json()["message"] == "renewed"
    sub = await current(client, headers)
    assert sub["currentPeriodStart"] == first_end and sub["plan"]["id"] == str(monthly)
    payments = (
        await gql(client, "{ payments { items { purpose } } }", headers=headers)
    ).ok()["payments"]["items"]
    assert [p["purpose"] for p in payments] == ["RECURRING", "NEW"]

    off = (
        await gql(
            client,
            "mutation { setAutoRenew(autoRenew: false) { autoRenew } }",
            headers=headers,
        )
    ).ok()
    assert off["setAutoRenew"]["autoRenew"] is False
    assert ctx.razorpay.cancelled == [(sub_id, {"cancel_at_cycle_end": 1})]
    assert await current_plan(client, headers) == "monthly"


async def test_failed_mandate_charge_notifies_and_halt_stops_auto_renew(client, ctx):
    headers = await register_and_login(client)
    sub_id = (await checkout(client, headers, auto_renew=True)).ok()["checkout"][
        "orderId"
    ]
    first = ctx.razorpay.pay(sub_id)
    await webhook(
        client,
        ctx,
        "subscription.charged",
        subscription={"id": sub_id},
        payment=ctx.razorpay.payments[first],
    )
    await webhook(client, ctx, "subscription.pending", subscription={"id": sub_id})
    await webhook(client, ctx, "subscription.halted", subscription={"id": sub_id})
    sub = await current(client, headers)
    assert sub["plan"]["code"] == "monthly" and sub["autoRenew"] is False
    async with ctx.session_factory() as session:
        types = (await session.execute(select(Notification.type))).scalars().all()
    assert types.count("renewal_payment_failed") == 2 and "auto_renew_stopped" in types


async def _paid_payment_id(ctx, sub):
    async with ctx.session_factory() as session:
        return (
            await session.execute(
                select(Payment.id).where(Payment.subscription_id == sub.id)
            )
        ).scalar_one()


async def test_full_refund_issues_credit_note_and_revokes_access(client, ctx):
    headers = await register_and_login(client)
    payment_id = await _paid_payment_id(ctx, await subscribe(ctx, EMAIL, "monthly"))
    admin = await make_admin(client, ctx)

    assert (await refund(client, headers, payment_id)).code == "FORBIDDEN"
    first = (
        await refund(client, admin, payment_id, key="rf-1", reason="Duplicate purchase")
    ).ok()["refundPayment"]
    assert (first["status"], first["amount"]) == ("PROCESSED", "499.00")
    again = (
        await refund(client, admin, payment_id, key="rf-1", reason="Duplicate purchase")
    ).ok()["refundPayment"]
    assert again["id"] == first["id"] and len(ctx.razorpay.refunds) == 1
    assert (await refund(client, admin, payment_id)).code == "CONFLICT"

    assert await current_plan(client, headers) == "free"
    invoices = (await gql(client, INVOICES, headers=headers)).ok()["invoices"]["items"]
    note = next(i for i in invoices if i["kind"] == "CREDIT_NOTE")
    assert note["invoiceNumber"].startswith("CN-") and note["totalAmount"] == "499.00"
    assert note["taxAmount"] == "76.12" and note["originalInvoiceId"]
    async with ctx.session_factory() as session:
        assert await session.scalar(select(func.count()).select_from(Refund)) == 1


async def test_partial_refunds_are_bounded_and_keep_access(client, ctx):
    await register_and_login(client)
    payment_id = await _paid_payment_id(ctx, await subscribe(ctx, EMAIL, "monthly"))
    admin = await make_admin(client, ctx)
    (
        await refund(client, admin, payment_id, amount="199.00", reason="Service issue")
    ).ok()
    assert ctx.razorpay.refunds[0]["amount"] == 19900
    too_much = await refund(client, admin, payment_id, amount="300.01")
    assert (
        too_much.code == "BAD_REQUEST"
        and too_much.errors[0]["extensions"]["details"]["refundable"] == "300.00"
    )
    assert (
        await refund(client, admin, payment_id, amount="0.001")
    ).code == "VALIDATION_ERROR"
    (await refund(client, admin, payment_id, amount="300.00")).ok()

    detail = (
        await gql(
            client,
            "query($id: UUID!) { adminPayment(id: $id) { status amountRefunded refunds { id } } }",
            {"id": str(payment_id)},
            admin,
        )
    ).ok()["adminPayment"]
    assert (
        detail["status"] == "REFUNDED"
        and detail["amountRefunded"] == "499.00"
        and len(detail["refunds"]) == 2
    )
    refunds = (
        await gql(
            client,
            "query($p: UUID) { refunds(paymentId: $p) { total } }",
            {"p": str(payment_id)},
            admin,
        )
    ).ok()["refunds"]
    assert refunds["total"] == 2
    listed = (
        await gql(
            client,
            "{ adminPayments { total items { id user { email } } } }",
            headers=admin,
        )
    ).ok()
    assert listed["adminPayments"]["items"][0]["user"]["email"] == EMAIL


async def test_failed_gateway_refund_is_recorded(client, ctx):
    await register_and_login(client)
    payment_id = await _paid_payment_id(ctx, await subscribe(ctx, EMAIL, "monthly"))
    admin = await make_admin(client, ctx)
    ctx.razorpay.fail_refunds = True
    assert (await refund(client, admin, payment_id)).code == "BAD_GATEWAY"
    async with ctx.session_factory() as session:
        failed = (await session.execute(select(Refund))).scalar_one()
        paid = await session.get(Payment, payment_id)
    assert failed.status.value == "failed" and paid.status.value == "success"


async def test_refund_webhook_racing_the_admin_refund_is_matched_not_duplicated(
    client, ctx, monkeypatch
):
    await register_and_login(client)
    payment_id = await _paid_payment_id(ctx, await subscribe(ctx, EMAIL, "monthly"))
    admin = await make_admin(client, ctx)
    original = RazorpayGateway.refund
    delivered: list[int] = []

    async def refund_then_webhook(self, provider_payment_id, amount, reference, notes):
        result = await original(self, provider_payment_id, amount, reference, notes)
        response = await webhook(
            client,
            ctx,
            "refund.processed",
            refund={
                "id": result.refund_id,
                "payment_id": provider_payment_id,
                "amount": amount,
                "currency": "INR",
                "notes": notes,
            },
        )
        delivered.append(response.status_code)
        return result

    monkeypatch.setattr(RazorpayGateway, "refund", refund_then_webhook)
    created = (
        await refund(client, admin, payment_id, amount="100.00", reason="Race")
    ).ok()["refundPayment"]

    assert delivered == [200]
    assert (created["status"], created["amount"]) == ("PROCESSED", "100.00")
    async with ctx.session_factory() as session:
        refunds = (await session.execute(select(Refund))).scalars().all()
        paid = await session.get(Payment, payment_id)
    assert len(refunds) == 1 and refunds[0].provider_refund_id
    assert refunds[0].reason == "Race"
    assert paid.amount_refunded == Decimal("100.00")


async def test_reconciliation_settles_lost_payments_and_expires_unpaid_ones(
    client, ctx
):
    headers = await register_and_login(client)
    await register_and_login(client, "second@example.com")
    paid_id = await pending_payment(ctx, EMAIL, "monthly")
    unpaid_id = await pending_payment(ctx, "second@example.com", "monthly")
    ctx.razorpay.pay((await latest_attempt(ctx, paid_id)).provider_order_id)

    async with ctx.session_factory() as session:
        counts = await payment_service(session, ctx).reconcile(
            datetime.now(UTC) + timedelta(hours=1)
        )
    assert counts["paid"] == 1 and counts["expired"] == 1
    assert await current_plan(client, headers) == "monthly"
    async with ctx.session_factory() as session:
        unpaid = await session.get(Payment, unpaid_id)
        second = await user_by_email(session, "second@example.com")
    assert unpaid.status.value == "cancelled" and second is not None


async def test_first_mandate_charge_arriving_after_expiry_still_activates(client, ctx):
    headers = await register_and_login(client)
    body = (await checkout(client, headers, auto_renew=True)).ok()["checkout"]
    sub_id = body["orderId"]
    async with ctx.session_factory() as session:
        counts = await payment_service(session, ctx).reconcile(
            datetime.now(UTC) + timedelta(hours=1)
        )
    assert counts["expired"] == 1
    assert await current_plan(client, headers) == "free"

    first = ctx.razorpay.pay(sub_id)
    charged = await webhook(
        client,
        ctx,
        "subscription.charged",
        subscription={"id": sub_id},
        payment=ctx.razorpay.payments[first],
    )
    assert charged.json()["message"] == "first_charge"
    assert (await payment(client, headers, body["paymentId"]))["status"] == "SUCCESS"
    assert await current_plan(client, headers) == "monthly"


async def test_billing_profile_is_used_on_invoices(client, ctx):
    headers = await register_and_login(client)
    save = "mutation($i: BillingProfileInput!) { saveBillingProfile(input: $i) { legalName country gstin } }"
    saved = (
        await gql(
            client,
            save,
            {
                "i": {
                    "legalName": "Asha Traders",
                    "addressLine1": "12 MG Road",
                    "city": "Bengaluru",
                    "state": "Karnataka",
                    "postalCode": "560001",
                    "gstin": "29ABCDE1234F1Z5",
                }
            },
            headers,
        )
    ).ok()["saveBillingProfile"]
    assert saved["country"] == "IN"
    assert (
        await gql(client, save, {"i": {"gstin": "not-a-gstin"}}, headers)
    ).code == "VALIDATION_ERROR"
    profile = (
        await gql(client, "{ billingProfile { legalName } }", headers=headers)
    ).ok()["billingProfile"]
    assert profile["legalName"] == "Asha Traders"
    await subscribe(ctx, EMAIL, "monthly")
    invoice = (await gql(client, INVOICES, headers=headers)).ok()["invoices"]["items"][
        0
    ]
    assert (
        invoice["customer"]["name"] == "Asha Traders"
        and invoice["customer"]["gstin"] == "29ABCDE1234F1Z5"
    )
    assert Decimal(invoice["amount"]) + Decimal(invoice["taxAmount"]) == Decimal(
        invoice["totalAmount"]
    )
