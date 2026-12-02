"""Email delivery with retries. Used when EMAIL_DELIVERY=celery; password-reset emails are
always sent from the API process, so reset tokens never pass through the broker."""

import asyncio

from app.core.logger import get_logger
from app.services.email_service import Email, EmailService
from app.tasks.base import RETRY, already_done, mark_done
from app.tasks.celery_app import celery_app

logger = get_logger(__name__)


@celery_app.task(
    name="emails.send", bind=True, **{**RETRY, "autoretry_for": (Exception,)}
)
def send_email(
    self,
    to: str,
    subject: str,
    text: str,
    html: str | None = None,
    idempotency_key: str | None = None,
) -> bool:
    """Sends one email; SMTP failures are retried with backoff. With an idempotency_key,
    a redelivered or retried message never sends the same email twice."""
    if idempotency_key and already_done("email", idempotency_key):
        logger.info("email_already_sent", extra={"subject": subject})
        return False
    sent = asyncio.run(
        EmailService().send_or_raise(
            Email(to=to, subject=subject, text=text, html=html)
        )
    )
    if idempotency_key:
        mark_done("email", idempotency_key)
    return sent
