"""Housekeeping: expired tokens, temporary files and old API logs. Each runs at most once
at a time."""

import time
from datetime import datetime, timedelta
from pathlib import Path

from app.core.config import settings
from app.core.logger import get_logger
from app.repositories.audit_log_repository import APILogRepository
from app.repositories.token_repository import (
    PasswordResetTokenRepository,
    RefreshTokenRepository,
)
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session
from app.utils.datetime_utils import utcnow

logger = get_logger(__name__)


async def cleanup_tokens(session, now: datetime | None = None) -> dict[str, int]:
    """Deletes refresh tokens that expired, and reset tokens that expired or were used,
    over TOKEN_RETENTION_DAYS ago. Revoked refresh tokens are kept until they expire, so
    reuse of a revoked token is still detected while it could otherwise be valid."""
    before = (now or utcnow()) - timedelta(days=settings.TOKEN_RETENTION_DAYS)
    counts = {
        "refresh_tokens": await RefreshTokenRepository(session).delete_expired(before),
        "password_reset_tokens": await PasswordResetTokenRepository(
            session
        ).delete_finished(before),
    }
    await session.commit()
    return counts


def cleanup_temp_files(
    directory: Path, max_age_hours: int, now: float | None = None
) -> int:
    """Deletes regular files older than max_age_hours under `directory` (never follows
    symlinks out of it). Empty subdirectories are removed too."""
    if not directory.is_dir():
        return 0
    cutoff = (now or time.time()) - max_age_hours * 3600
    root = directory.resolve()
    removed = 0
    for path in sorted(root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        try:
            if path.is_symlink():
                continue
            if path.is_file() and path.stat().st_mtime < cutoff:
                if root not in path.resolve().parents:
                    continue
                path.unlink()
                removed += 1
            elif path.is_dir() and not any(path.iterdir()):
                path.rmdir()
        except OSError:
            logger.warning("temp_file_cleanup_failed", extra={"file": path.name})
    return removed


async def purge_api_logs(
    session, now: datetime | None = None, batch: int = 10_000
) -> int:
    before = (now or utcnow()) - timedelta(days=settings.API_LOG_RETENTION_DAYS)
    repository = APILogRepository(session)
    total = 0
    while True:
        deleted = await repository.delete_before(before, batch)
        await session.commit()
        total += deleted
        if deleted < batch:
            return total


@celery_app.task(name="logs.purge_api_logs", **RETRY)
@single_run("logs.purge_api_logs")
def purge_api_logs_task() -> int:
    count = run_with_session(purge_api_logs)
    if count:
        logger.info("api_logs_purged", extra={"count": count})
    return count


@celery_app.task(name="auth.cleanup_tokens", **RETRY)
@single_run("auth.cleanup_tokens")
def cleanup_tokens_task() -> dict[str, int]:
    counts = run_with_session(cleanup_tokens)
    logger.info("tokens_cleaned_up", extra=counts)
    return counts


@celery_app.task(name="files.cleanup_temp", **RETRY)
@single_run("files.cleanup_temp")
def cleanup_temp_files_task() -> int:
    count = cleanup_temp_files(settings.temp_dir, settings.TEMP_FILE_MAX_AGE_HOURS)
    if count:
        logger.info("temp_files_removed", extra={"count": count})
    return count
