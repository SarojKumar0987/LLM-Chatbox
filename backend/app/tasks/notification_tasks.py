import uuid
from datetime import timedelta
from typing import Any

from app.core.config import settings
from app.core.logger import get_logger
from app.repositories.notification_repository import NotificationRepository
from app.services.notification_service import NotificationService
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session
from app.utils.datetime_utils import utcnow

logger = get_logger(__name__)


@celery_app.task(name="notifications.send", bind=True, **RETRY)
def send_notification(
    self,
    user_id: str,
    type: str,
    title: str,
    body: str | None = None,
    data: dict[str, Any] | None = None,
    dedupe_key: str | None = None,
) -> bool:
    """Creates an in-app notification. Idempotent: without a dedupe_key the task id is
    used, so a redelivered or retried message never notifies twice. False: already sent."""
    key = dedupe_key or f"task:{self.request.id}"
    return run_with_session(
        lambda session: create_notification(
            session, key, uuid.UUID(user_id), type, title, body, data
        )
    )


async def create_notification(
    session,
    dedupe_key: str,
    user_id: uuid.UUID,
    type: str,
    title: str,
    body: str | None = None,
    data: dict[str, Any] | None = None,
) -> bool:
    created = await NotificationService(
        session, NotificationRepository(session)
    ).notify_once(dedupe_key, user_id, type, title, body, data)
    await session.commit()
    return created


async def purge_read_notifications(session) -> int:
    before = utcnow() - timedelta(days=settings.NOTIFICATION_RETENTION_DAYS)
    count = await NotificationRepository(session).delete_read_before(before)
    await session.commit()
    return count


@celery_app.task(name="notifications.purge_read", **RETRY)
@single_run("notifications.purge_read")
def purge_read_notifications_task() -> int:
    count = run_with_session(purge_read_notifications)
    if count:
        logger.info("notifications_purged", extra={"count": count})
    return count
