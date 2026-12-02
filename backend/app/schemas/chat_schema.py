import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import MessageRole, MessageStatus
from app.schemas.response_schema import ORMModel


class LLMModelOut(BaseModel):
    id: uuid.UUID
    provider: str
    name: str
    display_name: str
    context_window: int | None
    max_output_tokens: int | None
    supports_vision: bool
    supports_tools: bool
    supports_temperature: bool
    default_temperature: Decimal | None
    is_default: bool
    input_price_per_million: Decimal
    output_price_per_million: Decimal
    available: bool


class ConversationCreate(BaseModel):
    title: str | None = Field(None, max_length=255)
    model_id: uuid.UUID | None = None
    system_prompt: str | None = Field(None, max_length=10_000)


class ConversationUpdate(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=255)
    model_id: uuid.UUID | None = None
    system_prompt: str | None = Field(None, max_length=10_000)


class ConversationOut(ORMModel):
    id: uuid.UUID
    title: str | None
    model_id: uuid.UUID | None
    system_prompt: str | None
    is_archived: bool
    is_pinned: bool
    pinned_at: datetime | None
    active_message_id: uuid.UUID | None
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ActiveMessageUpdate(BaseModel):
    message_id: uuid.UUID


class SourceOut(ORMModel):
    chunk_id: uuid.UUID | None
    score: float | None
    rank: int
    document_id: uuid.UUID | None = None
    file_name: str | None = None
    page_start: int | None = None
    page_end: int | None = None
    snippet: str | None = None


class MessageOut(ORMModel):
    id: uuid.UUID
    parent_id: uuid.UUID | None
    role: MessageRole
    status: MessageStatus
    content: str
    model_id: uuid.UUID | None
    input_tokens: int | None
    output_tokens: int | None
    finish_reason: str | None
    error_message: str | None
    duration_ms: int | None
    created_at: datetime
    sources: list[SourceOut] = Field(default_factory=list)
    sibling_ids: list[uuid.UUID] = Field(default_factory=list)


class GenerationOptions(BaseModel):
    model_id: uuid.UUID | None = None
    temperature: float | None = Field(None, ge=0, le=2)
    use_documents: bool | None = None
    document_ids: list[uuid.UUID] | None = Field(None, max_length=20)
    document_mode: str = Field("qa", pattern="^(qa|summarize)$")
    client_request_id: str | None = Field(None, min_length=1, max_length=100)


class SendMessageRequest(GenerationOptions):
    content: str = Field(min_length=1, max_length=32_000)
    parent_message_id: uuid.UUID | None = None


class EditMessageRequest(GenerationOptions):
    content: str = Field(min_length=1, max_length=32_000)


class RegenerateRequest(GenerationOptions):
    pass


class FeedbackRequest(BaseModel):
    rating: Literal[1, -1]
    comment: str | None = Field(None, max_length=2000)


class NotificationOut(ORMModel):
    id: uuid.UUID
    type: str
    title: str
    body: str | None
    data: dict | None
    read_at: datetime | None
    created_at: datetime
