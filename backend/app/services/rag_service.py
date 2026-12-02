"""The RAG pipeline for chat: which documents a question may use, retrieval (or sampling
for summaries), and the system prompt with cited, untrusted excerpts.

Document scope, in order:
1. documentIds given with the message: each must be the user's live, READY document
   (otherwise NOT_FOUND / BAD_REQUEST: no silent fallback to other documents);
2. the documents attached to the conversation;
3. all the user's ready documents.
Searches are always limited to the user's own documents (see the chunk repository).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, field

from app.models import Conversation, MessageSource, User
from app.models.enums import DocumentStatus
from app.repositories.conversation_document_repository import (
    ConversationDocumentRepository,
)
from app.repositories.document_chunk_repository import ChunkMatch, SearchFilters
from app.repositories.document_repository import DocumentRepository
from app.repositories.message_source_repository import MessageSourceRepository
from app.responses.exceptions import BadRequestException, NotFoundException
from app.schemas.chat_schema import GenerationOptions
from app.services.entitlement_service import (
    FEATURE_RAG,
    EntitlementService,
    PlanContext,
)
from app.services.rag.context_builder import RagMode, prepare_context
from app.services.rag.retrieval_service import RetrievalService

SUMMARY_QUESTION = "Summarize the documents."


@dataclass
class RagContext:
    system_prompt: str
    sources: list[ChunkMatch] = field(default_factory=list)
    query_tokens: int = 0
    document_ids: list[uuid.UUID] | None = None
    mode: RagMode = RagMode.QA


class RagService:
    def __init__(
        self,
        entitlements: EntitlementService,
        documents: DocumentRepository,
        attachments: ConversationDocumentRepository,
        retrieval: Callable[[], RetrievalService],
        sources: MessageSourceRepository,
    ):
        self.entitlements = entitlements
        self.documents = documents
        self.attachments = attachments
        self._retrieval = retrieval
        self.sources = sources

    async def message_sources(
        self, user: User, message_id: uuid.UUID
    ) -> list[MessageSource]:
        found = await self.sources.for_message(message_id, user.id)
        if found is None:
            raise NotFoundException("Message not found")
        return found

    async def wants_documents(
        self, options: GenerationOptions, conversation_id: uuid.UUID
    ) -> bool:
        """Explicit useDocuments wins; otherwise documents are used when the
        conversation has documents attached (or specific documents were chosen)."""
        if options.use_documents is not None:
            return options.use_documents
        if options.document_ids:
            return True
        return bool(await self.attachments.document_ids(conversation_id))

    async def scope(
        self,
        user: User,
        conversation_id: uuid.UUID,
        requested: list[uuid.UUID] | None,
    ) -> list[uuid.UUID] | None:
        if requested:
            wanted = list(dict.fromkeys(requested))
            found = {d.id: d for d in await self.documents.owned(user.id, wanted)}
            missing = [str(i) for i in wanted if i not in found]
            if missing:
                raise NotFoundException("Document not found", {"document_ids": missing})
            not_ready = [
                str(i) for i, d in found.items() if d.status != DocumentStatus.READY
            ]
            if not_ready:
                raise BadRequestException(
                    "Some documents aren't ready yet", {"document_ids": not_ready}
                )
            return wanted
        attached = await self.attachments.document_ids(conversation_id)
        return attached or None

    async def build(
        self,
        user: User,
        ctx: PlanContext,
        conversation: Conversation,
        question: str,
        options: GenerationOptions,
    ) -> RagContext:
        self.entitlements.require_feature(
            ctx, FEATURE_RAG, "Chatting with documents isn't included in your plan"
        )
        document_ids = await self.scope(user, conversation.id, options.document_ids)
        mode = RagMode(options.document_mode)
        retrieval = self._retrieval()
        if mode == RagMode.SUMMARIZE:
            ids = document_ids or [
                d.id
                for d in (
                    await self.documents.search_for_user(
                        user.id, statuses=[DocumentStatus.READY], limit=10
                    )
                )[0]
            ]
            matches = await retrieval.sample(user.id, ids)
            query_tokens = 0
        else:
            result = await retrieval.retrieve(
                user.id, question, SearchFilters(document_ids=document_ids)
            )
            matches, query_tokens = result.matches, result.query_tokens
        system, used = prepare_context(conversation.system_prompt, matches, mode)
        return RagContext(system, used, query_tokens, document_ids, mode)
