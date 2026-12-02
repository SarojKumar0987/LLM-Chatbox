import uuid

from app.models import Feedback
from app.repositories.base_repository import BaseRepository


class FeedbackRepository(BaseRepository[Feedback]):
    model = Feedback

    async def get_for_message(
        self, user_id: uuid.UUID, message_id: uuid.UUID
    ) -> Feedback | None:
        return await self.get_by(
            Feedback.user_id == user_id, Feedback.message_id == message_id
        )
