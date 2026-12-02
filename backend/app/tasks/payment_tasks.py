from app.core.logger import get_logger
from app.integrations.payments.factory import payment_factory
from app.repositories.audit_log_repository import AuditLogRepository
from app.repositories.notification_repository import NotificationRepository
from app.repositories.payment_repository import (
    PaymentAttemptRepository,
    PaymentRepository,
    PaymentWebhookRepository,
    RefundRepository,
)
from app.repositories.plan_repository import PlanRepository
from app.repositories.subscription_repository import SubscriptionRepository
from app.services.audit_service import AuditService
from app.services.email_service import EmailService
from app.services.notification_service import NotificationService
from app.services.payment_service import PaymentService
from app.services.subscription_service import SubscriptionService
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.invoice_tasks import invoice_service
from app.tasks.runner import run_with_session

logger = get_logger(__name__)


def _service(session) -> PaymentService:
    notifications = NotificationService(session, NotificationRepository(session))
    audit = AuditService(AuditLogRepository(session))
    subscriptions = SubscriptionService(
        session,
        SubscriptionRepository(session),
        PlanRepository(session),
        payment_factory,
        notifications,
        audit,
    )
    return PaymentService(
        session,
        PaymentRepository(session),
        PaymentAttemptRepository(session),
        RefundRepository(session),
        PaymentWebhookRepository(session),
        SubscriptionRepository(session),
        payment_factory,
        subscriptions,
        invoice_service(session),
        notifications,
        audit,
        EmailService(),
    )


@celery_app.task(name="payments.reconcile", **RETRY)
@single_run("payments.reconcile")
def reconcile_payments() -> dict[str, int]:
    counts = run_with_session(lambda session: _service(session).reconcile())
    logger.info("payments_reconciled", extra=counts)
    return counts


@celery_app.task(name="payments.retry_webhooks", **RETRY)
@single_run("payments.retry_webhooks")
def retry_webhooks() -> dict[str, int]:
    counts = run_with_session(lambda session: _service(session).retry_webhooks())
    if counts:
        logger.info("webhooks_retried", extra=counts)
    return counts
