import uuid

import strawberry
from pydantic import ValidationError

from app.graphql.context import GQLInfo
from app.graphql.inputs.chat_inputs import (
    CreateConversationInput,
    FeedbackInput,
    UpdateConversationInput,
)
from app.graphql.permissions import authenticated
from app.graphql.types.chat_types import ConversationType
from app.graphql.types.common import OperationResult, convert
from app.models.enums import MessageStatus
from app.responses import messages as msg
from app.responses.exceptions import ValidationException
from app.responses.handlers import validation_details
from app.schemas.chat_schema import ConversationCreate, FeedbackRequest


@strawberry.type
class ChatMutation:
    @strawberry.mutation(extensions=[authenticated()])
    async def create_conversation(
        self, info: GQLInfo, input: CreateConversationInput | None = None
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        data = input.to_pydantic() if input is not None else ConversationCreate()
        return convert(
            ConversationType, await services.chat.create_conversation(user, data)
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Rename, or change the model or system prompt",
    )
    async def update_conversation(
        self, info: GQLInfo, id: uuid.UUID, input: UpdateConversationInput
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            ConversationType,
            await services.chat.update_conversation(user, id, input.to_pydantic()),
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Soft delete: hidden everywhere, history is kept",
    )
    async def delete_conversation(
        self, info: GQLInfo, id: uuid.UUID
    ) -> OperationResult:
        user = await info.context.require_user()
        services = await info.context.services()
        await services.chat.delete_conversation(user, id)
        return OperationResult(success=True, message="Conversation deleted")

    @strawberry.mutation(extensions=[authenticated()])
    async def pin_conversation(self, info: GQLInfo, id: uuid.UUID) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(ConversationType, await services.chat.set_pinned(user, id, True))

    @strawberry.mutation(extensions=[authenticated()])
    async def unpin_conversation(
        self, info: GQLInfo, id: uuid.UUID
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            ConversationType, await services.chat.set_pinned(user, id, False)
        )

    @strawberry.mutation(extensions=[authenticated()])
    async def archive_conversation(
        self, info: GQLInfo, id: uuid.UUID
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            ConversationType, await services.chat.set_archived(user, id, True)
        )

    @strawberry.mutation(extensions=[authenticated()])
    async def unarchive_conversation(
        self, info: GQLInfo, id: uuid.UUID
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            ConversationType, await services.chat.set_archived(user, id, False)
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Show the branch containing this message (e.g. one of a message's siblingIds)",
    )
    async def set_active_message(
        self, info: GQLInfo, conversation_id: uuid.UUID, message_id: uuid.UUID
    ) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            ConversationType,
            await services.chat.set_active_message(user, conversation_id, message_id),
        )

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Stop a reply that's still streaming; the partial reply is saved as cancelled",
    )
    async def stop_generation(
        self, info: GQLInfo, conversation_id: uuid.UUID, message_id: uuid.UUID
    ) -> OperationResult:
        user = await info.context.require_user()
        services = await info.context.services()
        message = await services.chat.stop(user, conversation_id, message_id)
        if message.status == MessageStatus.STREAMING:
            return OperationResult(success=True, message=msg.REPLY_STOPPING)
        return OperationResult(
            success=False, message=f"Reply already {message.status.value}"
        )

    @strawberry.mutation(extensions=[authenticated()])
    async def rate_message(
        self, info: GQLInfo, message_id: uuid.UUID, input: FeedbackInput
    ) -> OperationResult:
        try:
            data = FeedbackRequest(rating=input.rating, comment=input.comment)
        except ValidationError as exc:
            raise ValidationException(
                msg.VALIDATION_FAILED, validation_details(exc.errors())
            ) from exc
        user = await info.context.require_user()
        services = await info.context.services()
        await services.feedback.rate(user, message_id, data.rating, data.comment)
        return OperationResult(success=True, message=msg.FEEDBACK_THANKS)
