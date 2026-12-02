import uuid

from sqlalchemy import select

from app.models import Conversation, Message, MessageSource
from app.repositories.base_repository import BaseRepository


class MessageSourceRepository(BaseRepository[MessageSource]):
    model = MessageSource

    async def for_message(
        self, message_id: uuid.UUID, user_id: uuid.UUID
    ) -> list[MessageSource] | None:
        """The message's sources, or None if the message isn't the user's (or is in a
        deleted conversation)."""
        owner = await self.session.scalar(
            select(Conversation.user_id)
            .join(Message, Message.conversation_id == Conversation.id)
            .where(Message.id == message_id, Conversation.deleted_at.is_(None))
        )
        if owner != user_id:
            return None
        stmt = (
            select(MessageSource)
            .where(MessageSource.message_id == message_id)
            .order_by(MessageSource.rank)
        )
        return list((await self.session.execute(stmt)).scalars().all())
