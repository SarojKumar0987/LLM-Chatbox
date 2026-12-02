from datetime import datetime, timedelta

from app.core.config import settings
from app.core.logger import get_logger
from app.core.redis import get_redis
from app.repositories.conversation_repository import MessageRepository
from app.repositories.usage_reservation_repository import UsageReservationRepository
from app.services.cache_service import CacheService
from app.services.usage_service import build_usage_services
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session
from app.utils.datetime_utils import usage_day, utcnow

logger = get_logger(__name__)


async def cleanup_usage(session, now: datetime | None = None) -> dict[str, int]:
    now = now or utcnow()
    reservations = await UsageReservationRepository(session).delete_expired(now)
    stale = await MessageRepository(session).fail_stale_generations(
        now - timedelta(minutes=settings.GENERATION_STALE_MINUTES)
    )
    await session.commit()
    return {"reservations": reservations, "stale_generations": stale}


async def reconcile_usage(session, now: datetime | None = None) -> dict[str, int]:
    now = now or utcnow()
    redis = get_redis()
    services = build_usage_services(session, redis, CacheService(redis))
    meters = await services.reservations.reconcile_meters(now)
    mismatched = await services.usage.check_daily_totals(
        usage_day(now) - timedelta(days=1)
    )
    return {
        "meters": meters.users,
        "meters_corrected": meters.changed,
        "daily_mismatches": mismatched,
    }


@celery_app.task(name="usage.cleanup", **RETRY)
@single_run("usage.cleanup")
def cleanup_usage_task() -> dict[str, int]:
    counts = run_with_session(cleanup_usage)
    logger.info("usage_cleanup", extra=counts)
    return counts


@celery_app.task(name="usage.reconcile", **RETRY)
@single_run("usage.reconcile")
def reconcile_usage_task() -> dict[str, int]:
    """Rewrites today's Redis usage counters from PostgreSQL and checks yesterday's daily
    totals against the token_usage records."""
    counts = run_with_session(reconcile_usage)
    logger.info("usage_reconciled", extra=counts)
    return counts
