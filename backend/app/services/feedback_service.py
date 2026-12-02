import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions.errors import NotFoundException
from app.models import Feedback, User
from app.repositories.conversation_repository import MessageRepository
from app.repositories.feedback_repository import FeedbackRepository


class FeedbackService:
    def __init__(
        self,
        session: AsyncSession,
        feedback: FeedbackRepository,
        messages: MessageRepository,
    ):
        self.session = session
        self.feedback = feedback
        self.messages = messages

    async def rate(
        self, user: User, message_id: uuid.UUID, rating: int, comment: str | None
    ) -> Feedback:
        if await self.messages.get_for_user(message_id, user.id) is None:
            raise NotFoundException("Message not found")
        existing = await self.feedback.get_for_message(user.id, message_id)
        if existing:
            existing.rating, existing.comment = rating, comment
            item = existing
        else:
            item = await self.feedback.add(
                Feedback(
                    user_id=user.id,
                    message_id=message_id,
                    rating=rating,
                    comment=comment,
                )
            )
        await self.session.commit()
        return item
