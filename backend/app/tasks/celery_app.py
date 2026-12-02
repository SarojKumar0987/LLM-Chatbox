"""The Celery app. Settings: celery_config.py; schedule: celery_schedule.py.

celery -A app.tasks.celery_app worker --loglevel=info   (--pool=solo on Windows)
celery -A app.tasks.celery_app beat --loglevel=info     (exactly one)
"""

from typing import Any

from celery import Celery
from celery.signals import task_failure, task_retry

from app.core.config import settings
from app.core.logger import get_logger, setup_logging
from app.tasks.celery_config import CELERY_CONFIG, TASK_MODULES
from app.tasks.celery_schedule import BEAT_SCHEDULE

celery_app = Celery("llm_chatbox", include=TASK_MODULES)
celery_app.conf.update(CELERY_CONFIG, beat_schedule=BEAT_SCHEDULE)

setup_logging(settings.LOG_LEVEL, settings.LOG_JSON)
logger = get_logger("app.tasks")


@task_failure.connect
def _log_task_failure(
    sender: Any = None,
    task_id: str | None = None,
    exception: BaseException | None = None,
    **_: Any,
) -> None:
    """A task failed for good (retries exhausted, or a non-retryable error). Arguments are
    not logged: they can carry user data."""
    logger.error(
        "task_failed",
        extra={
            "task": getattr(sender, "name", None),
            "task_id": task_id,
            "error_type": type(exception).__name__ if exception else None,
        },
    )


@task_retry.connect
def _log_task_retry(sender: Any = None, reason: Any = None, **_: Any) -> None:
    logger.warning(
        "task_retry",
        extra={
            "task": getattr(sender, "name", None),
            "error_type": type(reason).__name__ if reason is not None else None,
        },
    )
