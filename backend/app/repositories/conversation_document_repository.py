import uuid
from typing import Any, cast

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.dialects.postgresql import insert

from app.models import ConversationDocument, Document
from app.repositories.base_repository import BaseRepository


class ConversationDocumentRepository(BaseRepository[ConversationDocument]):
    model = ConversationDocument

    async def attach(self, conversation_id: uuid.UUID, document_id: uuid.UUID) -> bool:
        stmt = (
            insert(ConversationDocument)
            .values(
                id=uuid.uuid4(),
                conversation_id=conversation_id,
                document_id=document_id,
            )
            .on_conflict_do_nothing(index_elements=["conversation_id", "document_id"])
            .returning(ConversationDocument.id)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none() is not None

    async def detach(self, conversation_id: uuid.UUID, document_id: uuid.UUID) -> bool:
        result = await self.session.execute(
            delete(ConversationDocument).where(
                ConversationDocument.conversation_id == conversation_id,
                ConversationDocument.document_id == document_id,
            )
        )
        return bool(cast("CursorResult[Any]", result).rowcount)

    async def detach_everywhere(self, document_id: uuid.UUID) -> int:
        result = await self.session.execute(
            delete(ConversationDocument).where(
                ConversationDocument.document_id == document_id
            )
        )
        return cast("CursorResult[Any]", result).rowcount or 0

    async def documents(self, conversation_id: uuid.UUID) -> list[Document]:
        stmt = (
            select(Document)
            .join(ConversationDocument, ConversationDocument.document_id == Document.id)
            .where(
                ConversationDocument.conversation_id == conversation_id,
                Document.deleted_at.is_(None),
            )
            .order_by(ConversationDocument.created_at)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def document_ids(self, conversation_id: uuid.UUID) -> list[uuid.UUID]:
        return [d.id for d in await self.documents(conversation_id)]
