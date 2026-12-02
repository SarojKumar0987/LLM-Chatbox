import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.core.logger import is_sensitive_key
from app.schemas.billing_schema import SubscriptionDetail
from app.schemas.response_schema import ORMModel

PROVIDER_NAME = r"^[a-z][a-z0-9_-]{1,49}$"
MODEL_NAME = r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}$"
PRICE: dict[str, Any] = {"ge": 0, "max_digits": 12, "decimal_places": 6}


def _check_settings(value: dict[str, Any] | None) -> dict[str, Any] | None:
    """Model settings are request options (effort, fallbacks...), never credentials:
    provider keys live only in the server environment."""
    if value is None:
        return None

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, child in node.items():
                if is_sensitive_key(str(key)) or "key" in str(key).lower():
                    raise ValueError(
                        f"'{key}' looks like a credential; API keys belong in the "
                        "server environment, not in model settings"
                    )
                walk(child)
        elif isinstance(node, list):
            for child in node:
                walk(child)

    walk(value)
    return value


class LLMProviderCreate(BaseModel):
    name: str = Field(..., pattern=PROVIDER_NAME, description="e.g. anthropic, openai")
    display_name: str = Field(..., min_length=1, max_length=100)
    is_active: bool = True


class LLMProviderUpdate(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=100)
    is_active: bool | None = None


class LLMProviderOut(ORMModel):
    id: uuid.UUID
    name: str
    display_name: str
    is_active: bool
    configured: bool = Field(
        description="Whether the server has an API key for it (the key is never shown)"
    )
    model_count: int
    created_at: datetime
    updated_at: datetime


class LLMModelCreate(BaseModel):
    provider_id: uuid.UUID
    name: str = Field(..., pattern=MODEL_NAME, description="The provider's model id")
    display_name: str = Field(..., min_length=1, max_length=100)
    context_window: int | None = Field(None, gt=0, le=100_000_000)
    max_output_tokens: int | None = Field(None, gt=0, le=10_000_000)
    input_price_per_million: Decimal = Field(Decimal(0), **PRICE)
    output_price_per_million: Decimal = Field(Decimal(0), **PRICE)
    supports_vision: bool = False
    supports_tools: bool = False
    supports_temperature: bool = True
    default_temperature: Decimal | None = Field(None, ge=0, le=2, decimal_places=2)
    settings: dict[str, Any] | None = None
    is_active: bool = True

    _settings = field_validator("settings")(_check_settings)


class LLMModelUpdate(BaseModel):
    display_name: str | None = Field(None, min_length=1, max_length=100)
    context_window: int | None = Field(None, gt=0, le=100_000_000)
    max_output_tokens: int | None = Field(None, gt=0, le=10_000_000)
    input_price_per_million: Decimal | None = Field(None, **PRICE)
    output_price_per_million: Decimal | None = Field(None, **PRICE)
    supports_vision: bool | None = None
    supports_tools: bool | None = None
    supports_temperature: bool | None = None
    default_temperature: Decimal | None = Field(None, ge=0, le=2, decimal_places=2)
    settings: dict[str, Any] | None = None
    is_active: bool | None = None

    _settings = field_validator("settings")(_check_settings)


class AdminLLMModelOut(ORMModel):
    id: uuid.UUID
    provider_id: uuid.UUID
    provider: str
    name: str
    display_name: str
    context_window: int | None
    max_output_tokens: int | None
    input_price_per_million: Decimal
    output_price_per_million: Decimal
    supports_vision: bool
    supports_tools: bool
    supports_temperature: bool
    default_temperature: Decimal | None
    is_default: bool
    settings: dict[str, Any] | None
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserCounts(BaseModel):
    total: int
    active: int
    verified: int
    new: int = Field(description="Registered in the period")
    active_in_period: int = Field(description="Signed in during the period")


class PlanCount(BaseModel):
    plan_code: str
    count: int


class SubscriptionCounts(BaseModel):
    active_paid: int
    active_free: int
    pending: int
    new_paid: int = Field(description="Paid subscriptions started in the period")
    by_plan: list[PlanCount]


class Revenue(BaseModel):
    currency: str
    gross: Decimal = Field(description="Successful payments in the period")
    refunded: Decimal = Field(description="Refunds processed in the period")
    net: Decimal
    payments: int


class ChatCounts(BaseModel):
    conversations: int
    new_conversations: int
    messages: int = Field(description="Messages in the period")
    failed_messages: int


class TokenTotals(BaseModel):
    input_tokens: int
    output_tokens: int
    total_tokens: int
    cost: Decimal
    llm_calls: int


class ProviderUsage(BaseModel):
    provider: str
    llm_calls: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


class ApiStats(BaseModel):
    requests: int
    client_errors: int
    server_errors: int
    average_duration_ms: float | None
    graphql_requests: int


class DashboardStats(BaseModel):
    since: datetime
    until: datetime
    users: UserCounts
    subscriptions: SubscriptionCounts
    revenue: list[Revenue]
    chat: ChatCounts
    usage: TokenTotals
    providers: list[ProviderUsage]
    api: ApiStats
    generated_at: datetime


class AdminSubscriptionOut(SubscriptionDetail):
    user_id: uuid.UUID


class NotificationSend(BaseModel):
    type: str = Field("announcement", pattern=r"^[a-z][a-z0-9_.-]{0,49}$")
    title: str = Field(..., min_length=1, max_length=255)
    body: str | None = Field(None, max_length=5000)
    data: dict[str, Any] | None = None

    @field_validator("data")
    @classmethod
    def _limit_size(cls, value: dict[str, Any] | None) -> dict[str, Any] | None:
        if value is not None and len(str(value)) > 5000:
            raise ValueError("data is too large (5000 characters at most)")
        return value


class BulkAudience(BaseModel):
    role: str | None = Field(None, max_length=50)
    plan_code: str | None = Field(None, max_length=50)
    verified_only: bool = False
    user_ids: list[uuid.UUID] | None = Field(None, max_length=1000)


class AdminNotificationOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID
    type: str
    title: str
    body: str | None
    data: dict[str, Any] | None
    read_at: datetime | None
    created_at: datetime


class AuditLogOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    old_values: dict[str, Any] | None
    new_values: dict[str, Any] | None
    ip_address: str | None
    request_id: str | None
    created_at: datetime


class ApiLogOut(ORMModel):
    id: uuid.UUID
    user_id: uuid.UUID | None
    request_id: str | None
    method: str
    path: str
    status_code: int
    duration_ms: int
    ip_address: str | None
    user_agent: str | None
    created_at: datetime
