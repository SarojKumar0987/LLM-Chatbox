"""Administration inputs. Update inputs leave omitted fields unchanged (UNSET); each
input converts to its Pydantic schema, which validates it (failures: VALIDATION_ERROR)."""

import uuid
from datetime import datetime
from decimal import Decimal

import strawberry
from strawberry.scalars import JSON

from app.graphql.inputs.billing_inputs import to_model
from app.models.enums import (
    InvoiceKind,
    InvoiceStatus,
    PaymentProvider,
    SubscriptionStatus,
)
from app.schemas.admin_schema import (
    BulkAudience,
    LLMModelCreate,
    LLMModelUpdate,
    LLMProviderCreate,
    LLMProviderUpdate,
    NotificationSend,
)


@strawberry.input(name="CreateLLMProviderInput")
class CreateLLMProviderInput:
    name: str = strawberry.field(description="e.g. anthropic, openai, gemini")
    display_name: str
    is_active: bool = True

    def to_pydantic(self) -> LLMProviderCreate:
        return to_model(self, LLMProviderCreate)


@strawberry.input(name="UpdateLLMProviderInput")
class UpdateLLMProviderInput:
    display_name: str | None = strawberry.UNSET
    is_active: bool | None = strawberry.UNSET

    def to_pydantic(self) -> LLMProviderUpdate:
        return to_model(self, LLMProviderUpdate)


@strawberry.input(name="CreateLLMModelInput")
class CreateLLMModelInput:
    provider_id: uuid.UUID
    name: str = strawberry.field(description="The provider's model id")
    display_name: str
    context_window: int | None = None
    max_output_tokens: int | None = None
    input_price_per_million: Decimal = Decimal(0)
    output_price_per_million: Decimal = Decimal(0)
    supports_vision: bool = False
    supports_tools: bool = False
    supports_temperature: bool = True
    default_temperature: Decimal | None = None
    settings: JSON | None = strawberry.field(
        default=None,
        description='Request options, e.g. {"effort": "low"}; never credentials',
    )
    is_active: bool = True

    def to_pydantic(self) -> LLMModelCreate:
        return to_model(self, LLMModelCreate)


@strawberry.input(name="UpdateLLMModelInput")
class UpdateLLMModelInput:
    display_name: str | None = strawberry.UNSET
    context_window: int | None = strawberry.UNSET
    max_output_tokens: int | None = strawberry.UNSET
    input_price_per_million: Decimal | None = strawberry.UNSET
    output_price_per_million: Decimal | None = strawberry.UNSET
    supports_vision: bool | None = strawberry.UNSET
    supports_tools: bool | None = strawberry.UNSET
    supports_temperature: bool | None = strawberry.UNSET
    default_temperature: Decimal | None = strawberry.UNSET
    settings: JSON | None = strawberry.UNSET
    is_active: bool | None = strawberry.UNSET

    def to_pydantic(self) -> LLMModelUpdate:
        return to_model(self, LLMModelUpdate)


@strawberry.input(name="SendNotificationInput")
class SendNotificationInput:
    title: str
    body: str | None = None
    type: str = "announcement"
    data: JSON | None = None

    def to_pydantic(self) -> NotificationSend:
        return to_model(self, NotificationSend)


@strawberry.input(
    name="NotificationAudienceInput",
    description="Empty filters mean every active user",
)
class NotificationAudienceInput:
    role: str | None = None
    plan_code: str | None = strawberry.field(
        default=None, description="Users currently on this plan"
    )
    verified_only: bool = False
    user_ids: list[uuid.UUID] | None = strawberry.field(
        default=None, description="At most 1000"
    )

    def to_pydantic(self) -> BulkAudience:
        return to_model(self, BulkAudience)


@strawberry.input(name="AdminNotificationFilter")
class AdminNotificationFilter:
    user_id: uuid.UUID | None = None
    type: str | None = None
    unread_only: bool = False
    search: str | None = strawberry.field(
        default=None, description="Matches title or body"
    )
    since: datetime | None = None
    until: datetime | None = None


@strawberry.input(name="AdminSubscriptionFilter")
class AdminSubscriptionFilter:
    user_id: uuid.UUID | None = None
    plan_code: str | None = None
    status: SubscriptionStatus | None = None
    provider: PaymentProvider | None = None
    paid_only: bool = False


@strawberry.input(name="AdminInvoiceFilter")
class AdminInvoiceFilter:
    user_id: uuid.UUID | None = None
    kind: InvoiceKind | None = None
    status: InvoiceStatus | None = None
    invoice_number: str | None = None
    since: datetime | None = None
    until: datetime | None = None


@strawberry.input(name="AuditLogFilter")
class AuditLogFilter:
    user_id: uuid.UUID | None = strawberry.field(default=None, description="The actor")
    action: str | None = None
    entity_type: str | None = None
    entity_id: str | None = None
    request_id: str | None = None
    search: str | None = strawberry.field(
        default=None, description="Matches action, entity type or entity id"
    )
    since: datetime | None = None
    until: datetime | None = None


@strawberry.input(name="ApiLogFilter")
class ApiLogFilter:
    user_id: uuid.UUID | None = None
    method: str | None = None
    path: str | None = strawberry.field(default=None, description="Contains")
    status_code: int | None = None
    errors_only: bool = strawberry.field(
        default=False, description="Status 400 or above"
    )
    request_id: str | None = None
    since: datetime | None = None
    until: datetime | None = None
