from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

from app.schemas.chat_schema import NotificationOut


@sp.type(model=NotificationOut, all_fields=True, name="Notification")
class NotificationType:
    data: JSON | None
