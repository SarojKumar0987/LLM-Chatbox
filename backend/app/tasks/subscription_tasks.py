"""Periodic subscription jobs. All are idempotent and safe to overlap:
rows are claimed with FOR UPDATE SKIP LOCKED and notifications carry a dedupe key."""

from app.core.logger import get_logger
from app.integrations.payments.factory import payment_factory
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.audit_service import AuditService
from app.services.notification_service import NotificationService
from app.services.subscription_service import SubscriptionService
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session

logger = get_logger(__name__)


def _service(session) -> SubscriptionService:
    return SubscriptionService(
        session,
        SubscriptionRepository(session),
        PlanRepository(session),
        payment_factory,
        NotificationService(session, NotificationRepository(session)),
        AuditService(AuditLogRepository(session)),
    )


@celery_app.task(name="subscriptions.process_expirations", **RETRY)
@single_run("subscriptions.process_expirations")
def process_expirations() -> dict[str, int]:
    """Ends paid periods (renewal due, cancelled, downgraded or expired -> free plan),
    expires past_due subscriptions after the grace period, and drops unpaid pending ones."""
    counts = run_with_session(lambda session: _service(session).process_expirations())
    logger.info("subscriptions_processed", extra=counts)
    return counts


@celery_app.task(name="subscriptions.send_renewal_reminders", **RETRY)
@single_run("subscriptions.send_renewal_reminders")
def send_renewal_reminders() -> int:
    count = run_with_session(lambda session: _service(session).send_renewal_reminders())
    logger.info("renewal_reminders_sent", extra={"count": count})
    return count


@celery_app.task(name="subscriptions.assign_missing_free", **RETRY)
@single_run("subscriptions.assign_missing_free")
def assign_missing_free() -> int:
    count = run_with_session(lambda session: _service(session).assign_missing_free())
    if count:
        logger.info("free_plans_assigned", extra={"count": count})
    return count
