"""Gateway-neutral payment types and the BasePaymentGateway strategy interface.

Amounts cross the gateway boundary as integer minor units (paise / cents), converted
with Decimal arithmetic only. Gateway SDKs are synchronous, so implementations run
their calls in a worker thread (run_blocking) to keep the event loop free.
"""

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from functools import partial
from typing import Any

import anyio

from app.models.enums import BillingInterval, PaymentProvider

CENT = Decimal("0.01")

SENSITIVE_KEYS = {
    "card",
    "bank_account",
    "vpa",
    "upi",
    "token",
    "acquirer_data",
    "payment_method_details",
    "billing_details",
    "card_id",
    "bank",
}


def to_minor_units(amount: Decimal) -> int:
    if amount != amount.quantize(CENT):
        raise ValueError(f"{amount} has more than 2 decimal places")
    return int(amount.quantize(CENT) * 100)


def from_minor_units(minor: int) -> Decimal:
    return (Decimal(minor) / 100).quantize(CENT)


def sanitize(payload: Any) -> Any:
    if isinstance(payload, dict):
        return {
            k: ("[redacted]" if k in SENSITIVE_KEYS else sanitize(v))
            for k, v in payload.items()
        }
    if isinstance(payload, list):
        return [sanitize(v) for v in payload]
    return payload


async def run_blocking[T](fn: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    return await anyio.to_thread.run_sync(partial(fn, *args, **kwargs))


@dataclass(frozen=True)
class Customer:
    email: str
    name: str | None = None
    phone: str | None = None


@dataclass(frozen=True)
class OrderRequest:
    reference: str
    amount: Decimal
    currency: str
    description: str
    customer: Customer
    notes: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class RecurringRequest(OrderRequest):
    interval: BillingInterval = BillingInterval.MONTH
    plan_code: str = ""
    gateway_plan_id: str | None = None
    total_cycles: int = 12


@dataclass(frozen=True)
class GatewayOrder:
    order_id: str
    client_data: dict[str, Any]
    gateway_plan_id: str | None = None


class ChargeState(StrEnum):
    PAID = "paid"
    FAILED = "failed"
    PENDING = "pending"


@dataclass(frozen=True)
class GatewayCharge:
    state: ChargeState
    provider_payment_id: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    method: str | None = None
    failure_reason: str | None = None
    provider_subscription_id: str | None = None


class RefundState(StrEnum):
    PENDING = "pending"
    PROCESSED = "processed"
    FAILED = "failed"


@dataclass(frozen=True)
class GatewayRefund:
    refund_id: str
    state: RefundState
    amount_minor: int


class EventKind(StrEnum):
    PAYMENT_SUCCEEDED = "payment_succeeded"
    PAYMENT_FAILED = "payment_failed"
    REFUND_PROCESSED = "refund_processed"
    REFUND_FAILED = "refund_failed"
    RECURRING_CHARGED = "recurring_charged"
    RECURRING_FAILED = "recurring_failed"
    RECURRING_CANCELLED = "recurring_cancelled"
    IGNORED = "ignored"


@dataclass(frozen=True)
class WebhookEvent:
    event_id: str
    event_type: str
    kind: EventKind
    occurred_at: datetime | None = None
    order_id: str | None = None
    provider_payment_id: str | None = None
    provider_subscription_id: str | None = None
    provider_refund_id: str | None = None
    # Our Refund id, echoed back from the refund's metadata/notes
    refund_reference: str | None = None
    amount_minor: int | None = None
    currency: str | None = None
    method: str | None = None
    failure_reason: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)


class BasePaymentGateway(ABC):
    provider: PaymentProvider
    supports_client_signature = False

    @abstractmethod
    async def create_order(self, request: OrderRequest) -> GatewayOrder:
        pass

    @abstractmethod
    async def create_recurring(self, request: RecurringRequest) -> GatewayOrder:
        pass

    @abstractmethod
    async def fetch_charge(
        self,
        order_id: str,
        *,
        recurring: bool = False,
        provider_payment_id: str | None = None,
    ) -> GatewayCharge:
        pass

    def verify_client_signature(
        self,
        order_id: str,
        provider_payment_id: str,
        signature: str,
        *,
        recurring: bool = False,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def parse_webhook(self, body: bytes, headers: dict[str, str]) -> WebhookEvent:
        pass

    @abstractmethod
    def event_from_payload(
        self, payload: dict[str, Any], event_id: str
    ) -> WebhookEvent:
        pass

    @abstractmethod
    async def refund(
        self,
        provider_payment_id: str,
        amount_minor: int,
        reference: str,
        notes: dict[str, str],
    ) -> GatewayRefund: ...

    @abstractmethod
    async def cancel_recurring(
        self, provider_subscription_id: str, *, at_period_end: bool = True
    ) -> None: ...
