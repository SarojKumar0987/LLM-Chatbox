import uuid

import strawberry
from strawberry.experimental import pydantic as sp

from app.schemas.chat_schema import (
    ConversationCreate,
    ConversationUpdate,
    EditMessageRequest,
    RegenerateRequest,
    SendMessageRequest,
)


@sp.input(model=ConversationCreate, all_fields=True, name="CreateConversationInput")
class CreateConversationInput:
    pass


@strawberry.input(
    description="Only the fields you send are changed; send null to clear modelId or systemPrompt"
)
class UpdateConversationInput:
    title: str | None = strawberry.UNSET
    model_id: uuid.UUID | None = strawberry.UNSET
    system_prompt: str | None = strawberry.UNSET

    def to_pydantic(self) -> ConversationUpdate:
        provided = {k: v for k, v in vars(self).items() if v is not strawberry.UNSET}
        return ConversationUpdate(**provided)


@sp.input(model=SendMessageRequest, all_fields=True, name="SendMessageInput")
class SendMessageInput:
    pass


@sp.input(model=EditMessageRequest, all_fields=True, name="EditMessageInput")
class EditMessageInput:
    pass


@sp.input(model=RegenerateRequest, all_fields=True, name="RegenerateInput")
class RegenerateInput:
    pass


@strawberry.input
class FeedbackInput:
    rating: int = strawberry.field(description="1 (good) or -1 (bad)")
    comment: str | None = None
