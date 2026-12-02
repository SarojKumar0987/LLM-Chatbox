import uuid

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.inputs.document_input import DocumentSearchInput, DocumentSort
from app.graphql.permissions import authenticated
from app.graphql.types.common import Page, check_page, convert, convert_all, page
from app.graphql.types.document_type import (
    DocumentProgressType,
    DocumentSearchHitType,
    DocumentType,
)
from app.graphql.types.message_source_type import SourceType
from app.models.enums import DocumentStatus
from app.schemas.document_schema import DocumentProgressOut


@strawberry.type
class DocumentQuery:
    @strawberry.field(
        extensions=[authenticated()],
        description="Your documents: search by file name, filter by status, sort and page",
    )
    async def documents(
        self,
        info: GQLInfo,
        search: str | None = None,
        status: list[DocumentStatus] | None = None,
        sort_by: DocumentSort = DocumentSort.CREATED_AT,
        descending: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[DocumentType]:
        check_page(offset, limit)
        user = await info.context.require_user()
        items, total = await (await info.context.services()).documents.list(
            user,
            query=(search or "").strip()[:200] or None,
            statuses=status,
            sort_by=sort_by.value,
            descending=descending,
            offset=offset,
            limit=limit,
        )
        return page(DocumentType, items, total, offset, limit)

    @strawberry.field(extensions=[authenticated()])
    async def document(self, info: GQLInfo, id: uuid.UUID) -> DocumentType:
        user = await info.context.require_user()
        return convert(
            DocumentType, await (await info.context.services()).documents.get(user, id)
        )

    @strawberry.field(
        extensions=[authenticated()],
        description="Processing status; or subscribe to documentProgress",
    )
    async def document_status(
        self, info: GQLInfo, id: uuid.UUID
    ) -> DocumentProgressType:
        user = await info.context.require_user()
        document = await (await info.context.services()).documents.get(user, id)
        return DocumentProgressType.from_pydantic(
            DocumentProgressOut.model_validate(document)
        )

    @strawberry.field(extensions=[authenticated()])
    async def conversation_documents(
        self, info: GQLInfo, conversation_id: uuid.UUID
    ) -> list[DocumentType]:
        user = await info.context.require_user()
        documents = await (
            await info.context.services()
        ).documents.conversation_documents(user, conversation_id)
        return convert_all(DocumentType, documents)

    @strawberry.field(
        extensions=[authenticated()],
        description="Passages from your ready documents most relevant to a query (vector, "
        "or hybrid keyword + vector)",
    )
    async def search_documents(
        self, info: GQLInfo, input: DocumentSearchInput
    ) -> list[DocumentSearchHitType]:
        request = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        hits = await services.documents.search(user, request, services.retrieval())
        return [DocumentSearchHitType.from_pydantic(h) for h in hits]

    @strawberry.field(
        extensions=[authenticated()], description="The passages a reply cited"
    )
    async def message_sources(
        self, info: GQLInfo, message_id: uuid.UUID
    ) -> list[SourceType]:
        user = await info.context.require_user()
        sources = await (await info.context.services()).rag.message_sources(
            user, message_id
        )
        return convert_all(SourceType, sources)

    @strawberry.field(
        extensions=[authenticated()],
        description="Your documents as CSV (cells are safe to open in spreadsheets)",
    )
    async def documents_csv(self, info: GQLInfo) -> str:
        user = await info.context.require_user()
        return await (await info.context.services()).documents.export_csv(user)
