"""Streamed AI replies (replaces the REST SSE endpoints), over graphql-transport-ws.

Every check (ownership, plan, usage limits, context size, duplicate clientRequestId) runs before
the first event and fails as a normal GraphQL error. Preparation uses its own short-lived
session; the reply is saved by stream_reply in its own session, also when the client
disconnects or calls stopGeneration.
"""

import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import aclosing

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.extensions.rate_limit import plan_limited
from app.graphql.inputs.chat_inputs import (
    EditMessageInput,
    RegenerateInput,
    SendMessageInput,
)
from app.graphql.inputs.document_input import DocumentMessageInput
from app.graphql.types.chat_types import (
    ChatEvent,
    ContextInfo,
    DeltaEvent,
    DoneEvent,
    ErrorEvent,
    MessageStartEvent,
    SourceRef,
    SourcesEvent,
    TitleEvent,
    TokenUsage,
)
from app.models import User
from app.services.chat_service import (
    PreparedReply,
    ReplyEvent,
    abandon_reply,
    stream_reply,
)
from app.services.container import ServiceContainer

Prepare = Callable[[ServiceContainer, User], Awaitable[PreparedReply]]


def to_chat_event(event: ReplyEvent) -> ChatEvent:
    d = event.data
    match event.kind:
        case "message_start":
            return MessageStartEvent(
                conversation_id=d["conversation_id"],
                user_message_id=d["user_message_id"],
                assistant_message_id=d["assistant_message_id"],
                model=d["model"],
                context=ContextInfo(dropped_messages=d["context"]["dropped_messages"]),
            )
        case "sources":
            return SourcesEvent(sources=[SourceRef(**s) for s in d["sources"]])
        case "delta":
            return DeltaEvent(text=d["text"])
        case "done":
            usage = d["usage"]
            return DoneEvent(
                assistant_message_id=d["assistant_message_id"],
                status=d["status"],
                finish_reason=d["finish_reason"],
                duration_ms=d["duration_ms"],
                usage=TokenUsage(**usage) if usage else None,
            )
        case "error":
            return ErrorEvent(
                code=d["code"],
                message=d["message"],
                assistant_message_id=d["assistant_message_id"],
            )
        case "title":
            return TitleEvent(conversation_id=d["conversation_id"], title=d["title"])
    raise ValueError(f"Unknown reply event '{event.kind}'")


async def _stream(info: GQLInfo, prepare: Prepare) -> AsyncGenerator[ChatEvent]:
    user = await info.context.require_user()
    infra = info.context.infra
    prepared: PreparedReply | None = None
    started = False
    try:
        async with info.context.isolated_services() as services:
            prepared = await prepare(services, user)
        async with aclosing(
            stream_reply(
                prepared,
                infra.llm_factory,
                infra.session_factory,
                infra.generation_control,
            )
        ) as events:
            async for event in events:
                started = True
                yield to_chat_event(event)
    finally:
        if prepared is not None and not started:
            await abandon_reply(
                prepared, infra.session_factory, infra.generation_control
            )


@strawberry.type
class ChatSubscription:
    @strawberry.subscription(
        extensions=[plan_limited()],
        description="Send a message and stream the reply",
    )
    async def send_message(
        self, info: GQLInfo, conversation_id: uuid.UUID, input: SendMessageInput
    ) -> AsyncGenerator[ChatEvent]:
        data = input.to_pydantic()

        async def prepare(services: ServiceContainer, user: User) -> PreparedReply:
            return await services.chat.prepare_send(
                user, conversation_id, data, data.client_request_id
            )

        async with aclosing(_stream(info, prepare)) as events:
            async for event in events:
                yield event

    @strawberry.subscription(
        extensions=[plan_limited()],
        description="Edit one of your messages: a new branch with a new reply",
    )
    async def edit_message(
        self,
        info: GQLInfo,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        input: EditMessageInput,
    ) -> AsyncGenerator[ChatEvent]:
        data = input.to_pydantic()

        async def prepare(services: ServiceContainer, user: User) -> PreparedReply:
            return await services.chat.prepare_edit(
                user, conversation_id, message_id, data, data.client_request_id
            )

        async with aclosing(_stream(info, prepare)) as events:
            async for event in events:
                yield event

    @strawberry.subscription(
        extensions=[plan_limited()],
        description="Another reply to the same question; the old one stays as a sibling",
    )
    async def regenerate_reply(
        self,
        info: GQLInfo,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        input: RegenerateInput | None = None,
    ) -> AsyncGenerator[ChatEvent]:
        data = (
            input.to_pydantic()
            if input is not None
            else RegenerateInput.to_pydantic(RegenerateInput())
        )

        async def prepare(services: ServiceContainer, user: User) -> PreparedReply:
            return await services.chat.prepare_regenerate(
                user, conversation_id, message_id, data, data.client_request_id
            )

        async with aclosing(_stream(info, prepare)) as events:
            async for event in events:
                yield event

    @strawberry.subscription(
        extensions=[plan_limited()],
        description="Ask about documents and stream the reply: SourcesEvent (citations "
        "with file names and pages) first, then the text. Uses the conversation's attached "
        "documents, or documentIds, or all your documents.",
    )
    async def document_chat(
        self, info: GQLInfo, conversation_id: uuid.UUID, input: DocumentMessageInput
    ) -> AsyncGenerator[ChatEvent]:
        data = input.to_pydantic()

        async def prepare(services: ServiceContainer, user: User) -> PreparedReply:
            return await services.chat.prepare_send(
                user, conversation_id, data, data.client_request_id
            )

        async with aclosing(_stream(info, prepare)) as events:
            async for event in events:
                yield event
