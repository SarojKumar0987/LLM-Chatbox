"""Conversations and AI replies.

A reply is produced in two steps so that every check happens before streaming starts:
  prepare_*()   - in the request's transaction: ownership, idempotency, plan checks, context
                  fitting, usage reservation; saves the user message and an assistant
                  placeholder (status "streaming") and commits.
  stream_reply() - streams the provider's output as SSE and, whatever happens (done, error,
                  stop, client disconnect), saves the reply and reconciles usage in its own session.
"""

import time
import uuid
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, cast

import anyio
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.logger import get_logger
from app.core.metrics import record_llm_call, track_llm
from app.core.redis import get_redis
from app.exceptions.errors import (
    AppException,
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.integrations.llm.base import ChatMessage, ChatRequest, StreamEnd, TextDelta
from app.integrations.llm.factory import LLMProviderFactory
from app.models import Conversation, LLMModel, Message, MessageSource, User
from app.models.enums import MessageRole, MessageStatus
from app.models.token_usage import USAGE_TITLE
from app.repositories.conversation_repository import (
    ConversationRepository,
    MessageRepository,
)
from app.repositories.document_chunk_repository import ChunkMatch
from app.repositories.llm_repository import LLMModelRepository
from app.schemas.chat_schema import (
    ConversationCreate,
    ConversationUpdate,
    EditMessageRequest,
    GenerationOptions,
    MessageOut,
    RegenerateRequest,
    SendMessageRequest,
)
from app.services.chat_context import fit_context
from app.services.entitlement_service import (
    EntitlementService,
    PlanContext,
)
from app.services.generation_control import GenerationControl, StopWatcher
from app.services.rag.rag_service import RagService
from app.services.token_reservation_service import TokenReservationService
from app.services.usage_service import build_usage_services
from app.utils.text_utils import truncate
from app.utils.token_utils import estimate_tokens

logger = get_logger(__name__)
SNIPPET_CHARS = 300

TITLE_PROMPT = (
    "Write a short title (at most 6 words) for a chat that starts with the exchange below. "
    "Reply with the title only: no quotes, no trailing punctuation.\n\n"
    "<user>\n{user}\n</user>\n<assistant>\n{assistant}\n</assistant>"
)


@dataclass(frozen=True)
class ModelInfo:
    id: uuid.UUID
    name: str
    display_name: str
    provider: str
    input_price_per_million: Decimal
    output_price_per_million: Decimal
    settings: dict[str, Any]

    @classmethod
    def of(cls, model: LLMModel) -> ModelInfo:
        return cls(
            model.id,
            model.name,
            model.display_name,
            model.provider.name,
            model.input_price_per_million,
            model.output_price_per_million,
            dict(model.settings or {}),
        )


@dataclass
class PreparedReply:
    user_id: uuid.UUID
    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    model: ModelInfo
    request: ChatRequest
    reservation_id: uuid.UUID | None
    estimated_input_tokens: int
    dropped_messages: int = 0
    subscription_id: uuid.UUID | None = None
    sources: list[ChunkMatch] = field(default_factory=list)
    query_tokens: int = 0
    generate_title: bool = False
    first_user_text: str = ""


@dataclass(frozen=True)
class ReplyEvent:
    kind: str
    data: dict[str, Any]


def fallback_title(text: str) -> str:
    line = next(
        (ln.strip() for ln in text.strip().splitlines() if ln.strip()), "New chat"
    )
    return line[:80]


def clean_title(raw: str) -> str | None:
    line = next((ln.strip() for ln in raw.strip().splitlines() if ln.strip()), "")
    line = line.strip("\"'`*# ").rstrip(".!?:;,").strip()
    return line[:80] or None


class ChatService:
    def __init__(
        self,
        session: AsyncSession,
        conversations: ConversationRepository,
        messages: MessageRepository,
        models: LLMModelRepository,
        entitlements: EntitlementService,
        reservations: TokenReservationService,
        rag: RagService,
        control: GenerationControl | None = None,
    ):
        self.session = session
        self.conversations = conversations
        self.messages = messages
        self.models = models
        self.entitlements = entitlements
        self.reservations = reservations
        self.rag = rag
        self.control = control

    async def create_conversation(
        self, user: User, data: ConversationCreate
    ) -> Conversation:
        if data.model_id and not await self.models.get_active(data.model_id):
            raise BadRequestException("Unknown or inactive model")
        conversation = await self.conversations.add(
            Conversation(user_id=user.id, **data.model_dump())
        )
        await self.session.commit()
        return conversation

    async def get_conversation(
        self, user: User, conversation_id: uuid.UUID, *, for_update: bool = False
    ) -> Conversation:
        conversation = await self.conversations.get_for_user(
            conversation_id, user.id, for_update=for_update
        )
        if conversation is None:
            raise NotFoundException("Conversation not found")
        return conversation

    async def list_conversations(
        self,
        user: User,
        *,
        archived: bool | None,
        pinned: bool | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Conversation], int]:
        return await self.conversations.search_for_user(
            user.id,
            archived=archived,
            pinned=pinned,
            query=query,
            offset=offset,
            limit=limit,
        )

    async def update_conversation(
        self, user: User, conversation_id: uuid.UUID, data: ConversationUpdate
    ) -> Conversation:
        conversation = await self.get_conversation(user, conversation_id)
        values = data.model_dump(exclude_unset=True)
        if values.get("model_id") and not await self.models.get_active(
            values["model_id"]
        ):
            raise BadRequestException("Unknown or inactive model")
        if "title" in values and values["title"] is None:
            del values["title"]
        await self.conversations.update(conversation, values)
        await self.session.commit()
        return conversation

    async def set_pinned(
        self, user: User, conversation_id: uuid.UUID, pinned: bool
    ) -> Conversation:
        conversation = await self.get_conversation(user, conversation_id)
        if conversation.is_pinned != pinned:
            conversation.is_pinned = pinned
            conversation.pinned_at = datetime.now(UTC) if pinned else None
            await self.session.commit()
        return conversation

    async def set_archived(
        self, user: User, conversation_id: uuid.UUID, archived: bool
    ) -> Conversation:
        conversation = await self.get_conversation(user, conversation_id)
        conversation.is_archived = archived
        await self.session.commit()
        return conversation

    async def delete_conversation(self, user: User, conversation_id: uuid.UUID) -> None:
        conversation = await self.get_conversation(user, conversation_id)
        conversation.deleted_at = datetime.now(UTC)
        await self.session.commit()

    async def set_active_message(
        self, user: User, conversation_id: uuid.UUID, message_id: uuid.UUID
    ) -> Conversation:
        conversation = await self.get_conversation(
            user, conversation_id, for_update=True
        )
        if await self.messages.get_in_conversation(message_id, conversation.id) is None:
            raise NotFoundException("Message not found")
        conversation.active_message_id = await self.messages.latest_leaf_under(
            message_id
        )
        await self.session.commit()
        return conversation

    async def list_messages(
        self,
        user: User,
        conversation_id: uuid.UUID,
        leaf_id: uuid.UUID | None,
        offset: int,
        limit: int,
    ) -> tuple[list[MessageOut], int]:
        conversation = await self.get_conversation(user, conversation_id)
        if (
            leaf_id is not None
            and await self.messages.get_in_conversation(leaf_id, conversation.id)
            is None
        ):
            raise NotFoundException("Message not found")
        leaf = (
            leaf_id
            or conversation.active_message_id
            or await self.messages.latest_message_id(conversation.id)
        )
        if leaf is None:
            return [], 0
        path = await self.messages.branch(leaf, with_sources=True)
        page = path[offset : offset + limit]
        siblings = await self.messages.sibling_ids(conversation.id, page)
        items = []
        for m in page:
            out = MessageOut.model_validate(m)
            out.sibling_ids = siblings.get(m.id, [m.id])
            items.append(out)
        return items, len(path)

    async def prepare_send(
        self,
        user: User,
        conversation_id: uuid.UUID,
        data: SendMessageRequest,
        idempotency_key: str | None,
    ) -> PreparedReply:
        conversation = await self.get_conversation(
            user, conversation_id, for_update=True
        )
        await self._check_idempotency(conversation.id, idempotency_key)
        parent_id = data.parent_message_id or conversation.active_message_id
        if (
            data.parent_message_id
            and await self.messages.get_in_conversation(
                data.parent_message_id, conversation.id
            )
            is None
        ):
            raise NotFoundException("Parent message not found")
        history = await self._history(parent_id)
        return await self._prepare(
            user,
            conversation,
            data,
            history,
            parent_id,
            data.content,
            idempotency_key=idempotency_key,
        )

    async def prepare_edit(
        self,
        user: User,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        data: EditMessageRequest,
        idempotency_key: str | None,
    ) -> PreparedReply:
        conversation = await self.get_conversation(
            user, conversation_id, for_update=True
        )
        await self._check_idempotency(conversation.id, idempotency_key)
        original = await self.messages.get_in_conversation(message_id, conversation.id)
        if original is None:
            raise NotFoundException("Message not found")
        if original.role != MessageRole.USER:
            raise BadRequestException("Only your own messages can be edited")
        history = await self._history(original.parent_id)
        return await self._prepare(
            user,
            conversation,
            data,
            history,
            original.parent_id,
            data.content,
            idempotency_key=idempotency_key,
        )

    async def prepare_regenerate(
        self,
        user: User,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        data: RegenerateRequest,
        idempotency_key: str | None,
    ) -> PreparedReply:
        conversation = await self.get_conversation(
            user, conversation_id, for_update=True
        )
        await self._check_idempotency(conversation.id, idempotency_key)
        message = await self.messages.get_in_conversation(message_id, conversation.id)
        if message is None:
            raise NotFoundException("Message not found")
        if message.role == MessageRole.ASSISTANT:
            if message.status == MessageStatus.STREAMING:
                raise ConflictException("This reply is still being generated")
            if message.parent_id is None:
                raise BadRequestException("This reply has no question to answer again")
            user_message = await self.messages.get_in_conversation(
                message.parent_id, conversation.id
            )
            if user_message is None:
                raise NotFoundException("The question for this reply was not found")
        else:
            user_message = message
        history = await self._history(user_message.id)
        return await self._prepare(
            user,
            conversation,
            data,
            history,
            user_message.id,
            None,
            idempotency_key=idempotency_key,
            existing_user_message=user_message,
        )

    async def stop(
        self, user: User, conversation_id: uuid.UUID, message_id: uuid.UUID
    ) -> Message:
        conversation = await self.get_conversation(user, conversation_id)
        message = await self.messages.get_in_conversation(message_id, conversation.id)
        if message is None or message.role != MessageRole.ASSISTANT:
            raise NotFoundException("Reply not found")
        if message.status == MessageStatus.STREAMING:
            if self.control is None:
                raise ConflictException("Stopping replies isn't available")
            await self.control.request_stop(message.id)
        return message

    async def _check_idempotency(
        self, conversation_id: uuid.UUID, key: str | None
    ) -> None:
        if not key:
            return
        existing = await self.messages.get_by_idempotency_key(conversation_id, key)
        if existing is not None:
            raise _duplicate(existing)

    async def _history(self, leaf_id: uuid.UUID | None) -> list[Message]:
        if leaf_id is None:
            return []
        path = await self.messages.branch(leaf_id)
        usable = [
            m
            for m in path
            if m.role in (MessageRole.USER, MessageRole.ASSISTANT)
            and m.content
            and m.status != MessageStatus.FAILED
        ]
        return usable[-settings.CHAT_HISTORY_LIMIT :]

    async def _resolve_model(
        self, requested: uuid.UUID | None, conversation: Conversation, ctx: PlanContext
    ) -> LLMModel:
        model_id = requested or conversation.model_id
        if model_id:
            model = await self.models.get_active(model_id)
            if model is None:
                raise BadRequestException("Unknown or inactive model")
            return model
        candidates: list[LLMModel | None] = []
        if settings.DEFAULT_LLM_PROVIDER and settings.DEFAULT_LLM_MODEL:
            candidates.append(
                await self.models.get_active_by_name(
                    settings.DEFAULT_LLM_PROVIDER, settings.DEFAULT_LLM_MODEL
                )
            )
        candidates.append(await self.models.get_default())
        for model in candidates:
            if model is not None and model.id in ctx.allowed_model_ids:
                return model
        for model in await self.models.list_active():
            if model.id in ctx.allowed_model_ids:
                return model
        raise BadRequestException("No model is available on your plan")

    async def _prepare(
        self,
        user: User,
        conversation: Conversation,
        options: GenerationOptions,
        history: list[Message],
        parent_id: uuid.UUID | None,
        new_content: str | None,
        *,
        idempotency_key: str | None,
        existing_user_message: Message | None = None,
    ) -> PreparedReply:
        ctx = await self.entitlements.plan_context(user.id)
        model = await self._resolve_model(options.model_id, conversation, ctx)
        self.entitlements.require_model(ctx, model)

        temperature: float | None = None
        if options.temperature is not None:
            if not model.supports_temperature:
                raise BadRequestException(
                    f"{model.display_name} doesn't support temperature"
                )
            temperature = options.temperature
        elif model.supports_temperature and model.default_temperature is not None:
            temperature = float(model.default_temperature)

        question = (
            new_content
            if new_content is not None
            else (existing_user_message.content if existing_user_message else "")
        )
        sources: list[ChunkMatch] = []
        query_tokens = 0
        system = conversation.system_prompt
        if await self.rag.wants_documents(options, conversation.id):
            rag = await self.rag.build(user, ctx, conversation, question, options)
            sources, query_tokens, system = (
                rag.sources,
                rag.query_tokens,
                rag.system_prompt,
            )

        chat_history = [
            ChatMessage(
                role=cast("Literal['user', 'assistant']", m.role.value),
                content=m.content,
            )
            for m in history
        ]
        if new_content is not None:
            chat_history.append(ChatMessage(role="user", content=new_content))
        requested_max = min(
            settings.LLM_MAX_OUTPUT_TOKENS,
            model.max_output_tokens or settings.LLM_MAX_OUTPUT_TOKENS,
        )
        fitted = fit_context(
            chat_history,
            system,
            context_window=model.context_window or settings.DEFAULT_CONTEXT_WINDOW,
            max_tokens=requested_max,
            margin=settings.CHAT_CONTEXT_MARGIN_TOKENS,
            min_output_tokens=settings.USAGE_MIN_OUTPUT_TOKENS,
        )
        reservation = await self.reservations.reserve(
            user.id, ctx, fitted.input_tokens, fitted.max_tokens, model=model
        )

        now = datetime.now(UTC)
        if existing_user_message is None:
            user_message = await self.messages.add(
                Message(
                    conversation_id=conversation.id,
                    parent_id=parent_id,
                    role=MessageRole.USER,
                    content=new_content or "",
                    idempotency_key=idempotency_key,
                )
            )
            reply_key = None
        else:
            user_message = existing_user_message
            reply_key = idempotency_key
        assistant = await self.messages.add(
            Message(
                conversation_id=conversation.id,
                parent_id=user_message.id,
                role=MessageRole.ASSISTANT,
                status=MessageStatus.STREAMING,
                content="",
                model_id=model.id,
                idempotency_key=reply_key,
            )
        )
        conversation.active_message_id = assistant.id
        conversation.last_message_at = now
        generate_title = not conversation.title
        if generate_title:
            conversation.title = fallback_title(question)
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            existing = await self.messages.get_by_idempotency_key(
                conversation.id, idempotency_key or ""
            )
            if existing is not None:
                raise _duplicate(existing) from exc
            raise

        return PreparedReply(
            user_id=user.id,
            conversation_id=conversation.id,
            user_message_id=user_message.id,
            assistant_message_id=assistant.id,
            model=ModelInfo.of(model),
            request=ChatRequest(
                model=model.name,
                messages=fitted.messages,
                max_tokens=reservation.max_tokens,
                system=system,
                temperature=temperature,
                settings=dict(model.settings or {}),
            ),
            reservation_id=reservation.id,
            subscription_id=reservation.subscription_id,
            estimated_input_tokens=fitted.input_tokens,
            dropped_messages=fitted.dropped,
            sources=sources,
            query_tokens=query_tokens,
            generate_title=generate_title and settings.TITLE_GENERATION_ENABLED,
            first_user_text=question,
        )


def _duplicate(message: Message) -> ConflictException:
    return ConflictException(
        "This request was already submitted (same Idempotency-Key)",
        {
            "message_id": str(message.id),
            "role": message.role.value,
            "status": message.status.value,
        },
    )


@dataclass
class _Outcome:
    text: str
    end: StreamEnd | None
    error: AppException | None
    stopped: bool
    duration_ms: int

    @property
    def status(self) -> MessageStatus:
        if self.end is not None and self.error is None and not self.stopped:
            return MessageStatus.COMPLETED
        if self.error is not None:
            return MessageStatus.FAILED
        return MessageStatus.CANCELLED


async def stream_reply(
    prepared: PreparedReply,
    llm_factory: LLMProviderFactory,
    session_factory: async_sessionmaker[AsyncSession],
    control: GenerationControl | None = None,
) -> AsyncGenerator[ReplyEvent]:
    parts: list[str] = []
    end: StreamEnd | None = None
    error: AppException | None = None
    stopped = False
    watcher = StopWatcher(control, prepared.assistant_message_id)
    started = time.monotonic()
    llm_started = time.perf_counter()
    try:
        yield ReplyEvent(
            "message_start",
            {
                "conversation_id": prepared.conversation_id,
                "user_message_id": prepared.user_message_id,
                "assistant_message_id": prepared.assistant_message_id,
                "model": prepared.model.name,
                "context": {"dropped_messages": prepared.dropped_messages},
            },
        )
        if prepared.sources:
            yield ReplyEvent(
                "sources",
                {
                    "sources": [
                        {
                            "index": i,
                            "chunk_id": s.chunk_id,
                            "document_id": s.document_id,
                            "file_name": s.file_name,
                            "score": round(s.score, 4),
                            "page_start": s.page_start,
                            "page_end": s.page_end,
                            "snippet": truncate(s.content, SNIPPET_CHARS),
                        }
                        for i, s in enumerate(prepared.sources, start=1)
                    ]
                },
            )
        provider = llm_factory.get(prepared.model.provider)
        async for event in provider.stream(prepared.request):
            if isinstance(event, TextDelta):
                parts.append(event.text)
                yield ReplyEvent("delta", {"text": event.text})
            elif isinstance(event, StreamEnd):
                end = event
            if await watcher.should_stop():
                stopped = True
                break
    except AppException as exc:
        error = exc
    except Exception:
        logger.exception("llm_stream_failed", extra={"model": prepared.model.name})
        error = AppException("The model failed to respond")
    finally:
        outcome = _Outcome(
            "".join(parts),
            end,
            error,
            stopped or (end is None and error is None),
            int((time.monotonic() - started) * 1000),
        )
        record_llm_call(
            prepared.model.provider,
            "reply",
            "error" if error else "stopped" if outcome.stopped else "ok",
            time.perf_counter() - llm_started,
        )
        with anyio.CancelScope(shield=True):
            usage = await _save_reply(prepared, outcome, session_factory)
            if control is not None:
                await control.clear(prepared.assistant_message_id)

    if error is not None:
        yield ReplyEvent(
            "error",
            {
                "code": error.code,
                "message": error.message,
                "assistant_message_id": prepared.assistant_message_id,
            },
        )
        return
    yield ReplyEvent(
        "done",
        {
            "assistant_message_id": prepared.assistant_message_id,
            "status": outcome.status.value,
            "finish_reason": end.finish_reason if end and not stopped else "stopped",
            "usage": usage,
            "duration_ms": outcome.duration_ms,
        },
    )
    if prepared.generate_title and outcome.status == MessageStatus.COMPLETED:
        title = await _generate_title(
            prepared, outcome.text, llm_factory, session_factory
        )
        if title:
            yield ReplyEvent(
                "title", {"conversation_id": prepared.conversation_id, "title": title}
            )


async def abandon_reply(
    prepared: PreparedReply,
    session_factory: async_sessionmaker[AsyncSession],
    control: GenerationControl | None = None,
) -> None:
    """Close out a prepared reply whose stream never started (the client left
    first): saved as cancelled, so the message isn't left streaming and the usage
    hold is released."""
    with anyio.CancelScope(shield=True):
        await _save_reply(prepared, _Outcome("", None, None, True, 0), session_factory)
        if control is not None:
            await control.clear(prepared.assistant_message_id)


def _usage_for(prepared: PreparedReply, outcome: _Outcome) -> tuple[int, int] | None:
    if outcome.end is not None:
        return outcome.end.input_tokens, outcome.end.output_tokens
    if not outcome.text:
        return None
    return prepared.estimated_input_tokens, estimate_tokens(outcome.text)


async def _save_reply(
    prepared: PreparedReply,
    outcome: _Outcome,
    session_factory: async_sessionmaker[AsyncSession],
) -> dict[str, int] | None:
    tokens = _usage_for(prepared, outcome)
    try:
        async with session_factory() as session:
            usage = build_usage_services(session, get_redis())
            if prepared.query_tokens:
                await usage.usage.record_query_embedding(
                    prepared.user_id,
                    prepared.assistant_message_id,
                    prepared.conversation_id,
                    prepared.query_tokens,
                    prepared.subscription_id,
                )
            if tokens is None:
                if prepared.reservation_id:
                    await usage.reservations.release(prepared.reservation_id)
            else:
                await usage.usage.finalize(
                    prepared.reservation_id,
                    prepared.user_id,
                    prepared.model,
                    tokens[0],
                    tokens[1],
                    conversation_id=prepared.conversation_id,
                    message_id=prepared.assistant_message_id,
                    subscription_id=prepared.subscription_id,
                )
            await session.execute(
                update(Message)
                .where(Message.id == prepared.assistant_message_id)
                .values(
                    content=outcome.text,
                    status=outcome.status,
                    input_tokens=tokens[0] if tokens else None,
                    output_tokens=tokens[1] if tokens else None,
                    finish_reason=(
                        outcome.end.finish_reason
                        if outcome.status == MessageStatus.COMPLETED and outcome.end
                        else "error"
                        if outcome.error
                        else "stopped"
                    ),
                    error_message=outcome.error.message if outcome.error else None,
                    duration_ms=outcome.duration_ms,
                    updated_at=datetime.now(UTC),
                )
            )
            session.add_all(
                MessageSource(
                    message_id=prepared.assistant_message_id,
                    chunk_id=s.chunk_id,
                    score=s.score,
                    rank=i,
                    document_id=s.document_id,
                    file_name=s.file_name,
                    page_start=s.page_start,
                    page_end=s.page_end,
                    snippet=truncate(s.content, SNIPPET_CHARS),
                )
                for i, s in enumerate(prepared.sources, start=1)
            )
            await session.execute(
                update(Conversation)
                .where(Conversation.id == prepared.conversation_id)
                .values(last_message_at=datetime.now(UTC))
            )
            await session.commit()
    except Exception:
        logger.exception(
            "save_reply_failed",
            extra={"message_id": str(prepared.assistant_message_id)},
        )
    return {"input_tokens": tokens[0], "output_tokens": tokens[1]} if tokens else None


async def _generate_title(
    prepared: PreparedReply,
    reply: str,
    llm_factory: LLMProviderFactory,
    session_factory: async_sessionmaker[AsyncSession],
) -> str | None:
    prompt = TITLE_PROMPT.format(
        user=prepared.first_user_text[:2000], assistant=reply[:2000]
    )
    try:
        with (
            anyio.fail_after(30),
            track_llm(prepared.model.provider, "title"),
        ):
            result = await llm_factory.get(prepared.model.provider).complete(
                ChatRequest(
                    model=prepared.model.name,
                    messages=[ChatMessage("user", prompt)],
                    max_tokens=1024,
                    settings=prepared.model.settings,
                )
            )
        title = clean_title(result.text)
        async with session_factory() as session:
            if title:
                await session.execute(
                    update(Conversation)
                    .where(Conversation.id == prepared.conversation_id)
                    .values(title=title)
                )
            usage = build_usage_services(session, get_redis()).usage
            await usage.finalize(
                None,
                prepared.user_id,
                prepared.model,
                result.input_tokens,
                result.output_tokens,
                conversation_id=prepared.conversation_id,
                subscription_id=prepared.subscription_id,
                usage_type=USAGE_TITLE,
                count_message=False,
            )
            await session.commit()
        return title
    except Exception:
        logger.warning(
            "title_generation_failed",
            exc_info=True,
            extra={"conversation_id": str(prepared.conversation_id)},
        )
        return None
