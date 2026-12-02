"""Celery task bodies run against the disposable test database through the real
run_with_session / worker_services plumbing (Redis replaced by fakeredis, file storage by a
temporary directory). Tasks run in a worker thread, as they would in a Celery worker."""

import asyncio
import os
import time
import uuid
from datetime import timedelta

import fakeredis
import pytest
from sqlalchemy import func, select

from app.core import redis as redis_module
from app.core.config import Settings, settings
from app.models import APILog, Invoice, PasswordResetToken, RefreshToken
from app.services.storage import storage_factory
from app.services.storage.local_storage import LocalFileStorage
from app.tasks import base as task_base
from app.tasks import invoice_tasks, runner
from app.tasks.cleanup_tasks import (
    cleanup_temp_files_task,
    cleanup_tokens,
    cleanup_tokens_task,
    purge_api_logs,
    purge_api_logs_task,
)
from app.tasks.document_tasks import (
    cleanup_deleted_documents,
    cleanup_orphaned_files,
    reconcile_storage,
    retry_failed_documents,
)
from app.utils.datetime_utils import utcnow
from tests.fakes import FakeRedis
from tests.integration.conftest import register_and_login
from tests.integration.helpers import subscribe, user_by_email

pytestmark = pytest.mark.integration


@pytest.fixture
def worker_env(engine, session_factory, monkeypatch, tmp_path):
    """Points the worker plumbing at the test database, fakeredis and a temp storage."""
    monkeypatch.setattr(
        settings, "DATABASE_URL", engine.url.render_as_string(hide_password=False)
    )
    monkeypatch.setattr(settings, "SMTP_HOST", "")
    monkeypatch.setattr(settings, "EMAIL_DELIVERY", "background")
    created: list[FakeRedis] = []

    def fake_create_redis(url=None):
        client = FakeRedis()
        created.append(client)
        return client

    monkeypatch.setattr(runner, "create_redis", fake_create_redis)
    storage = LocalFileStorage(str(tmp_path / "worker-uploads"))
    monkeypatch.setattr(storage_factory, "get_storage", lambda: storage)
    monkeypatch.setattr(invoice_tasks, "get_storage", lambda: storage)
    task_base.set_sync_redis(fakeredis.FakeRedis(decode_responses=True))
    yield created
    task_base.set_sync_redis(None)


async def in_worker(task, *args):
    return await asyncio.to_thread(lambda: task.apply(args=args))


async def _user_id(session_factory, email="worker@example.com"):
    from app.core.security import hash_password
    from app.models import User

    async with session_factory() as session:
        user = User(email=email, password_hash=hash_password("password123"))
        session.add(user)
        await session.commit()
        return user.id


async def test_run_with_session_uses_its_own_redis_and_restores_the_previous_one(
    worker_env,
):
    previous = FakeRedis()
    redis_module.set_redis(previous)
    seen = {}

    async def work(session):
        seen["redis"] = redis_module.get_redis()
        seen["one"] = await session.scalar(select(1))
        return "done"

    try:
        assert await asyncio.to_thread(runner.run_with_session, work) == "done"
        assert seen["one"] == 1
        assert seen["redis"] is worker_env[0] and seen["redis"] is not previous
        assert redis_module.current_redis() is previous
    finally:
        redis_module.set_redis(None)


async def test_run_with_session_cleans_up_when_work_fails(worker_env):
    async def work(session):
        raise RuntimeError("boom")

    redis_module.set_redis(None)
    with pytest.raises(RuntimeError, match="boom"):
        await asyncio.to_thread(runner.run_with_session, work)
    assert redis_module.current_redis() is None


async def test_purge_api_logs_task_removes_only_old_rows(worker_env, session_factory):
    old = utcnow() - timedelta(days=settings.API_LOG_RETENTION_DAYS + 1)
    async with session_factory() as session:
        for i in range(3):
            session.add(
                APILog(
                    method="GET",
                    path=f"/old/{i}",
                    status_code=200,
                    duration_ms=1,
                    created_at=old,
                )
            )
        session.add(APILog(method="GET", path="/new", status_code=200, duration_ms=1))
        await session.commit()

    result = await in_worker(purge_api_logs_task)
    assert result.successful() and result.result == 3
    again = await in_worker(purge_api_logs_task)
    assert again.result == 0
    async with session_factory() as session:
        paths = (await session.scalars(select(APILog.path))).all()
    assert paths == ["/new"]


async def test_purge_api_logs_deletes_in_batches(session_factory):
    old = utcnow() - timedelta(days=settings.API_LOG_RETENTION_DAYS + 1)
    async with session_factory() as session:
        session.add_all(
            APILog(
                method="POST", path="/x", status_code=500, duration_ms=2, created_at=old
            )
            for _ in range(5)
        )
        await session.commit()
        assert await purge_api_logs(session, batch=2) == 5
        assert await session.scalar(select(func.count()).select_from(APILog)) == 0


async def test_cleanup_tokens_keeps_live_and_recently_finished_tokens(
    worker_env, session_factory
):
    user_id = await _user_id(session_factory)
    now = utcnow()
    long_ago = now - timedelta(days=settings.TOKEN_RETENTION_DAYS + 1)
    async with session_factory() as session:
        session.add_all(
            [
                RefreshToken(user_id=user_id, token_hash="r-old", expires_at=long_ago),
                RefreshToken(
                    user_id=user_id,
                    token_hash="r-revoked-live",
                    expires_at=now + timedelta(days=1),
                    revoked_at=now,
                ),
                PasswordResetToken(
                    user_id=user_id, token_hash="p-old", expires_at=long_ago
                ),
                PasswordResetToken(
                    user_id=user_id,
                    token_hash="p-used-long-ago",
                    expires_at=now + timedelta(days=1),
                    used_at=long_ago,
                ),
                PasswordResetToken(
                    user_id=user_id,
                    token_hash="p-live",
                    expires_at=now + timedelta(hours=1),
                ),
            ]
        )
        await session.commit()

    result = await in_worker(cleanup_tokens_task)
    assert result.result == {"refresh_tokens": 1, "password_reset_tokens": 2}
    async with session_factory() as session:
        refresh = (await session.scalars(select(RefreshToken.token_hash))).all()
        reset = (await session.scalars(select(PasswordResetToken.token_hash))).all()
        assert refresh == ["r-revoked-live"] and reset == ["p-live"]
        assert await cleanup_tokens(session) == {
            "refresh_tokens": 0,
            "password_reset_tokens": 0,
        }


async def test_cleanup_temp_files_task(worker_env, monkeypatch, tmp_path):
    temp = tmp_path / "tmp-files"
    temp.mkdir()
    old, fresh = temp / "old.bin", temp / "fresh.bin"
    old.write_bytes(b"x")
    fresh.write_bytes(b"y")
    past = time.time() - (settings.TEMP_FILE_MAX_AGE_HOURS + 1) * 3600
    os.utime(old, (past, past))
    monkeypatch.setattr(Settings, "temp_dir", property(lambda self: temp))
    assert (await in_worker(cleanup_temp_files_task)).result == 1
    assert (await in_worker(cleanup_temp_files_task)).result == 0
    assert not old.exists() and fresh.exists()


async def test_document_maintenance_jobs_on_an_empty_database(worker_env):
    assert (await in_worker(retry_failed_documents)).result == 0
    assert (await in_worker(cleanup_deleted_documents)).result == {
        "deleted": 0,
        "abandoned_uploads": 0,
        "quarantine_expired": 0,
    }
    assert (await in_worker(cleanup_orphaned_files)).result == 0
    counts = (await in_worker(reconcile_storage)).result
    assert set(counts.values()) == {0}


async def test_invoice_pdf_tasks(worker_env, client, ctx, session_factory):
    await register_and_login(client, "payer@example.com")
    await subscribe(ctx, "payer@example.com", "monthly")
    async with session_factory() as session:
        user = await user_by_email(session, "payer@example.com")
        invoice = (
            await session.scalars(select(Invoice).where(Invoice.user_id == user.id))
        ).one()
        invoice.pdf_storage_key = None
        await session.commit()
        invoice_id = invoice.id

    assert (await in_worker(invoice_tasks.store_missing_invoice_pdfs)).result == 1
    assert (await in_worker(invoice_tasks.store_missing_invoice_pdfs)).result == 0
    async with session_factory() as session:
        key = (await session.get(Invoice, invoice_id)).pdf_storage_key
        assert key and key.endswith(".pdf")
        (await session.get(Invoice, invoice_id)).pdf_storage_key = None
        await session.commit()

    generated = await in_worker(invoice_tasks.generate_invoice_pdf, str(invoice_id))
    assert generated.result is True
    async with session_factory() as session:
        assert (await session.get(Invoice, invoice_id)).pdf_storage_key == key
    missing = await in_worker(invoice_tasks.generate_invoice_pdf, str(uuid.uuid4()))
    assert missing.result is False


async def test_scheduled_billing_and_usage_jobs_on_a_quiet_database(worker_env):
    from app.tasks import payment_tasks, subscription_tasks, usage_tasks

    assert (await in_worker(payment_tasks.reconcile_payments)).successful()
    assert (await in_worker(payment_tasks.retry_webhooks)).successful()
    expirations = await in_worker(subscription_tasks.process_expirations)
    assert expirations.successful() and set(expirations.result.values()) <= {0}
    assert (await in_worker(subscription_tasks.send_renewal_reminders)).result == 0
    cleanup = await in_worker(usage_tasks.cleanup_usage_task)
    assert cleanup.result == {"reservations": 0, "stale_generations": 0}
    reconciled = await in_worker(usage_tasks.reconcile_usage_task)
    assert reconciled.successful()
    assert reconciled.result["daily_mismatches"] == 0


async def test_free_plan_is_assigned_to_users_without_one(worker_env, session_factory):
    from app.models import Subscription
    from app.tasks import subscription_tasks

    user_id = await _user_id(session_factory)
    assert (await in_worker(subscription_tasks.assign_missing_free)).result == 1
    assert (await in_worker(subscription_tasks.assign_missing_free)).result == 0
    async with session_factory() as session:
        count = await session.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.user_id == user_id)
        )
    assert count == 1


async def test_notification_tasks(worker_env, session_factory):
    from app.models import Notification
    from app.tasks import notification_tasks

    user_id = await _user_id(session_factory)
    args = (str(user_id), "system", "Hello", "Body", {"k": "v"}, "welcome-1")
    first = await in_worker(notification_tasks.send_notification, *args)
    again = await in_worker(notification_tasks.send_notification, *args)
    assert (first.result, again.result) == (True, False)
    no_key = await in_worker(
        notification_tasks.send_notification, str(user_id), "system", "Hi"
    )
    assert no_key.result is True

    async with session_factory() as session:
        for notification in await session.scalars(select(Notification)):
            notification.read_at = utcnow() - timedelta(
                days=settings.NOTIFICATION_RETENTION_DAYS + 1
            )
        await session.commit()
    purged = await in_worker(notification_tasks.purge_read_notifications_task)
    assert purged.result == 2
    assert (await in_worker(notification_tasks.purge_read_notifications_task)).result == 0
