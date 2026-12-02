import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from app.models.enums import SubscriptionStatus
from app.schemas.response_schema import ORMModel


class UsageSummary(BaseModel):
    plan_code: str
    plan_name: str
    subscription_ends_at: datetime | None
    daily_message_limit: int | None
    messages_today: int
    daily_token_limit: int | None
    tokens_today: int
    monthly_token_limit: int | None
    tokens_this_period: int
    cost_today: Decimal = Decimal(0)
    monthly_cost_limit: Decimal | None = None
    cost_this_period: Decimal = Decimal(0)
    period_start: date
    timezone: str
    resets_at: datetime


class DailyUsageOut(ORMModel):
    usage_date: date
    message_count: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


class RemainingLimits(BaseModel):
    messages_left_today: int | None
    tokens_left_today: int | None
    tokens_left_this_period: int | None
    cost_left_this_period: Decimal | None
    requests_per_minute: int
    resets_at: datetime
    period_resets_at: datetime


class Entitlements(BaseModel):
    plan_code: str
    plan_name: str
    subscription_id: uuid.UUID | None
    subscription_status: SubscriptionStatus | None
    access_ends_at: datetime | None
    allowed_model_ids: list[uuid.UUID]
    rag_enabled: bool
    document_upload_enabled: bool
    max_documents: int
    max_file_size_mb: int
    features: dict[str, str]
    daily_message_limit: int | None
    daily_token_limit: int | None
    monthly_token_limit: int | None
    monthly_cost_limit: Decimal | None
    remaining: RemainingLimits
