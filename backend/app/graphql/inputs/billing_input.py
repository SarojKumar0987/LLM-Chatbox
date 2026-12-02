"""Billing inputs. Amounts are never accepted from clients: checkout takes a plan, the server
prices it. Update inputs leave omitted fields unchanged (they're UNSET, not null)."""

import uuid
from decimal import Decimal
from typing import Any

import strawberry
from pydantic import BaseModel
from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

from app.models.enums import BillingInterval, PaymentProvider
from app.schemas.billing_schema import (
    BillingProfileIn,
    CheckoutRequest,
    PlanCreate,
    PlanUpdate,
    RazorpayVerifyRequest,
    RefundCreate,
    RenewalCheckoutRequest,
)


def set_fields(data: Any) -> dict[str, Any]:
    return {k: v for k, v in vars(data).items() if v is not strawberry.UNSET}


def to_model[M: BaseModel](data: Any, model: type[M]) -> M:
    return model(**set_fields(data))


@strawberry.input(name="CreatePlanInput")
class CreatePlanInput:
    code: str
    name: str
    price: Decimal
    description: str | None = None
    currency: str = "INR"
    billing_interval: BillingInterval = BillingInterval.MONTH
    daily_message_limit: int | None = None
    daily_token_limit: int | None = None
    monthly_token_limit: int | None = None
    monthly_cost_limit: Decimal | None = strawberry.field(
        default=None, description="LLM API cost cap per billing period"
    )
    features: JSON = strawberry.field(
        default_factory=dict, description='e.g. {"rag": true, "max_file_size_mb": 20}'
    )
    model_ids: list[uuid.UUID] = strawberry.field(default_factory=list)
    provider_names: list[str] = strawberry.field(
        default_factory=list, description="Allow every model of these providers"
    )
    is_active: bool = True
    sort_order: int = 0

    def to_pydantic(self) -> PlanCreate:
        return to_model(self, PlanCreate)


@strawberry.input(name="UpdatePlanInput")
class UpdatePlanInput:
    name: str | None = strawberry.UNSET
    description: str | None = strawberry.UNSET
    price: Decimal | None = strawberry.UNSET
    currency: str | None = strawberry.UNSET
    billing_interval: BillingInterval | None = strawberry.UNSET
    daily_message_limit: int | None = strawberry.UNSET
    daily_token_limit: int | None = strawberry.UNSET
    monthly_token_limit: int | None = strawberry.UNSET
    monthly_cost_limit: Decimal | None = strawberry.UNSET
    features: JSON | None = strawberry.UNSET
    model_ids: list[uuid.UUID] | None = strawberry.UNSET
    provider_names: list[str] | None = strawberry.UNSET
    sort_order: int | None = strawberry.UNSET

    def to_pydantic(self) -> PlanUpdate:
        return to_model(self, PlanUpdate)


@sp.input(model=CheckoutRequest, all_fields=True, name="CheckoutInput")
class CheckoutInput:
    pass


@sp.input(model=RenewalCheckoutRequest, all_fields=True, name="RenewalCheckoutInput")
class RenewalCheckoutInput:
    pass


@sp.input(model=RazorpayVerifyRequest, all_fields=True, name="RazorpayVerifyInput")
class RazorpayVerifyInput:
    pass


@sp.input(model=RefundCreate, all_fields=True, name="RefundInput")
class RefundInput:
    pass


@sp.input(model=BillingProfileIn, all_fields=True, name="BillingProfileInput")
class BillingProfileInput:
    pass


__all__ = [
    "BillingProfileInput",
    "CheckoutInput",
    "CreatePlanInput",
    "PaymentProvider",
    "RazorpayVerifyInput",
    "RefundInput",
    "RenewalCheckoutInput",
    "UpdatePlanInput",
    "set_fields",
]
