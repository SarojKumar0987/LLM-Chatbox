import uuid
from typing import Annotated

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.chat_types import ConversationType, LLMModelType, MessageType
from app.graphql.types.common import Page, check_page, convert, page
from app.schemas.chat_schema import LLMModelOut


@strawberry.type
class ChatQuery:
    @strawberry.field(
        extensions=[authenticated()],
        description="Active models; `available` = on your plan and the provider is configured",
    )
    async def models(self, info: GQLInfo) -> list[LLMModelType]:
        user = await info.context.require_user()
        services = await info.context.services()
        plan = await services.entitlements.plan_context(user.id)
        factory = info.context.infra.llm_factory
        return [
            LLMModelType.from_pydantic(
                LLMModelOut(
                    **m,
                    available=uuid.UUID(m["id"]) in plan.allowed_model_ids
                    and factory.is_configured(m["provider"]),
                )
            )
            for m in await services.catalog.active()
        ]

    @strawberry.field(
        extensions=[authenticated()],
        description="Your conversations, pinned first, then most recent",
    )
    async def conversations(
        self,
        info: GQLInfo,
        q: Annotated[
            str | None,
            strawberry.argument(description="Search titles and message text"),
        ] = None,
        archived: bool = False,
        pinned: bool | None = None,
        all: Annotated[
            bool, strawberry.argument(description="Include archived and unarchived")
        ] = False,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[ConversationType]:
        check_page(offset, limit)
        if q is not None and len(q) > 200:
            q = q[:200]
        user = await info.context.require_user()
        services = await info.context.services()
        items, total = await services.chat.list_conversations(
            user,
            archived=None if all else archived,
            pinned=pinned,
            query=q,
            offset=offset,
            limit=limit,
        )
        return page(ConversationType, items, total, offset, limit)

    @strawberry.field(extensions=[authenticated()])
    async def conversation(self, info: GQLInfo, id: uuid.UUID) -> ConversationType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(ConversationType, await services.chat.get_conversation(user, id))

    @strawberry.field(
        extensions=[authenticated()],
        description="One branch of a conversation (the active one by default), oldest first",
    )
    async def messages(
        self,
        info: GQLInfo,
        conversation_id: uuid.UUID,
        leaf_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Page[MessageType]:
        check_page(offset, limit, max_limit=200)
        user = await info.context.require_user()
        services = await info.context.services()
        items, total = await services.chat.list_messages(
            user, conversation_id, leaf_id, offset, limit
        )
        return page(MessageType, items, total, offset, limit)
