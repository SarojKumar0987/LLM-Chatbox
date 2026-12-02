"""Run gateway adapter round trips offline or against opted-in provider sandboxes.

The default replaces SDK resource calls and runs the actual gateway adapters.
RUN_SANDBOX_TESTS=1 uses the provider APIs with test credentials.

    $env:RUN_SANDBOX_TESTS="1"; pytest -m sandbox
"""

import os
from decimal import Decimal

import pytest

from app.core.config import settings
from app.integrations.payments.base import (
    ChargeState,
    Customer,
    OrderRequest,
    to_minor_units,
)
from app.integrations.payments.factory import PaymentGatewayFactory
from app.models.enums import PaymentProvider
from tests.payment_fakes import FakeRazorpay, FakeStripe

pytestmark = pytest.mark.sandbox

ORDER = OrderRequest(
    reference="sandbox-test-order",
    amount=Decimal("1.00"),
    currency="INR",
    description="Sandbox test",
    customer=Customer(email="sandbox@example.com"),
    notes={"purpose": "automated sandbox test"},
)


def _require(provider: str, configured: bool, test_key: bool) -> None:
    if not configured:
        pytest.fail(f"{provider} test keys are not configured")
    if not test_key or settings.PAYMENT_ENVIRONMENT != "test":
        pytest.fail(f"refusing to run sandbox tests with live {provider} keys")


async def test_razorpay_sandbox_order_round_trip():
    if os.environ.get("RUN_SANDBOX_TESTS") == "1":
        _require(
            "Razorpay",
            bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET),
            settings.RAZORPAY_KEY_ID.startswith("rzp_test_"),
        )
        gateway = PaymentGatewayFactory().get(PaymentProvider.RAZORPAY)
    else:
        gateway = FakeRazorpay().gateway()
    order = await gateway.create_order(ORDER)
    assert order.order_id.startswith("order_")
    assert order.client_data["amount"] == to_minor_units(ORDER.amount)
    charge = await gateway.fetch_charge(order.order_id)
    assert charge.state == ChargeState.PENDING


async def test_stripe_sandbox_checkout_session_round_trip():
    if os.environ.get("RUN_SANDBOX_TESTS") == "1":
        _require(
            "Stripe",
            bool(settings.STRIPE_SECRET_KEY),
            settings.STRIPE_SECRET_KEY.startswith(("sk_test_", "rk_test_")),
        )
        gateway = PaymentGatewayFactory().get(PaymentProvider.STRIPE)
    else:
        gateway = FakeStripe().gateway()
    order = await gateway.create_order(
        OrderRequest(**{**ORDER.__dict__, "amount": Decimal("50.00")})
    )
    assert order.order_id.startswith("cs_test_")
    assert (await gateway.fetch_charge(order.order_id)).state == ChargeState.PENDING
