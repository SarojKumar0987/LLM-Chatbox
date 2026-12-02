import uuid
from typing import TYPE_CHECKING, Annotated

import strawberry
from strawberry.experimental import pydantic as sp

from app.graphql.context import GQLInfo
from app.graphql.types.message_source_type import SourceRef, SourceType  # noqa: F401
from app.schemas.chat_schema import ConversationOut, LLMModelOut, MessageOut


@sp.type(model=LLMModelOut, all_fields=True, name="LLMModel")
class LLMModelType:
    pass


@sp.type(model=MessageOut, all_fields=True, name="Message")
class MessageType:
    pass


@strawberry.type(name="ModelSummary")
class ModelSummaryType:
    id: uuid.UUID
    provider: str
    name: str
    display_name: str


@sp.type(model=ConversationOut, all_fields=True, name="Conversation")
class ConversationType:
    if TYPE_CHECKING:
        model_id: uuid.UUID | None

    @strawberry.field(description="The conversation's default model, if one is set")
    async def model(self, info: GQLInfo) -> ModelSummaryType | None:
        if self.model_id is None:
            return None
        model = await info.context.loaders.llm_model.load(self.model_id)
        if model is None:
            return None
        return ModelSummaryType(
            id=model.id,
            provider=model.provider.name,
            name=model.name,
            display_name=model.display_name,
        )


@strawberry.type
class ContextInfo:
    dropped_messages: int


@strawberry.type
class MessageStartEvent:
    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    model: str
    context: ContextInfo


@strawberry.type
class SourcesEvent:
    sources: list[SourceRef]


@strawberry.type
class DeltaEvent:
    text: str


@strawberry.type
class TokenUsage:
    input_tokens: int
    output_tokens: int


@strawberry.type
class DoneEvent:
    assistant_message_id: uuid.UUID
    status: str
    finish_reason: str | None
    usage: TokenUsage | None
    duration_ms: int


@strawberry.type
class ErrorEvent:
    code: str
    message: str
    assistant_message_id: uuid.UUID


@strawberry.type
class TitleEvent:
    conversation_id: uuid.UUID
    title: str


ChatEvent = Annotated[
    MessageStartEvent | SourcesEvent | DeltaEvent | DoneEvent | ErrorEvent | TitleEvent,
    strawberry.union("ChatEvent"),
]
