import os
import smtplib
import time

import fakeredis
import pytest

from app.core.config import settings
from app.tasks import base as task_base
from app.tasks.celery_config import CELERY_CONFIG
from app.tasks.cleanup_tasks import cleanup_temp_files


@pytest.fixture
def sync_redis():
    client = fakeredis.FakeRedis(decode_responses=True)
    task_base.set_sync_redis(client)
    yield client
    task_base.set_sync_redis(None)


def test_celery_uses_shared_redis_url():
    assert CELERY_CONFIG["broker_url"] == settings.REDIS_URL.split("?", 1)[0]
    assert "?" not in CELERY_CONFIG["broker_url"]
    assert CELERY_CONFIG["result_backend"] == settings.REDIS_URL


def test_scheduled_jobs_never_run_twice_at_once(sync_redis):
    runs = []

    @task_base.single_run("test.job", ttl_seconds=60)
    def job():
        runs.append(1)
        assert inner() == {"skipped": True}
        return "done"

    @task_base.single_run("test.job", ttl_seconds=60)
    def inner():
        runs.append(2)

    assert job() == "done" and runs == [1]
    assert job() == "done"


def test_scheduled_jobs_still_run_when_redis_is_down():
    class Down(fakeredis.FakeRedis):
        def set(self, *args, **kwargs):
            from redis.exceptions import ConnectionError as RedisConnectionError

            raise RedisConnectionError("down")

    task_base.set_sync_redis(Down())
    try:
        assert task_base.single_run("test.down")(lambda: "ran")() == "ran"
    finally:
        task_base.set_sync_redis(None)


def test_tasks_have_retries_backoff_and_time_limits():
    from app.tasks.celery_app import celery_app

    celery_app.loader.import_default_modules()
    assert celery_app.conf.task_time_limit == settings.CELERY_TASK_TIME_LIMIT_SECONDS
    assert celery_app.conf.task_soft_time_limit < celery_app.conf.task_time_limit
    assert celery_app.conf.task_acks_late and celery_app.conf.task_reject_on_worker_lost
    for name in (
        "usage.reconcile",
        "auth.cleanup_tokens",
        "payments.reconcile",
        "subscriptions.process_expirations",
        "emails.send",
    ):
        task = celery_app.tasks[name]
        assert task.max_retries == settings.CELERY_TASK_MAX_RETRIES, name
        assert task.retry_backoff and task.retry_jitter, name
    schedule = {v["task"] for v in celery_app.conf.beat_schedule.values()}
    assert {
        "usage.reconcile",
        "auth.cleanup_tokens",
        "files.cleanup_temp",
        "subscriptions.process_expirations",
        "subscriptions.send_renewal_reminders",
        "payments.reconcile",
        "payments.retry_webhooks",
        "invoices.store_missing_pdfs",
    } <= schedule


def test_email_task_retries_then_sends_once(sync_redis, monkeypatch):
    from app.services.email_service import EmailService
    from app.tasks.email_tasks import send_email

    attempts = []

    async def flaky(self, email):
        attempts.append(email.subject)
        if len(attempts) < 3:
            raise smtplib.SMTPServerDisconnected("try again")
        return True

    monkeypatch.setattr(EmailService, "send_or_raise", flaky)
    monkeypatch.setattr(send_email, "retry_backoff", False)
    result = send_email.apply(
        args=("a@example.com", "Receipt", "Thanks"),
        kwargs={"idempotency_key": "payment-receipt:1"},
    )
    assert result.successful() and result.result is True and len(attempts) == 3
    again = send_email.apply(
        args=("a@example.com", "Receipt", "Thanks"),
        kwargs={"idempotency_key": "payment-receipt:1"},
    )
    assert again.result is False and len(attempts) == 3


def test_email_task_gives_up_after_max_retries(sync_redis, monkeypatch):
    from app.services.email_service import EmailService
    from app.tasks.email_tasks import send_email

    attempts = []

    async def broken(self, email):
        attempts.append(1)
        raise smtplib.SMTPServerDisconnected("down")

    monkeypatch.setattr(EmailService, "send_or_raise", broken)
    result = send_email.apply(args=("a@example.com", "Receipt", "Thanks"))
    assert result.failed() and len(attempts) == settings.CELERY_TASK_MAX_RETRIES + 1


def test_temp_file_cleanup(tmp_path):
    old, new = tmp_path / "old.pdf", tmp_path / "sub" / "new.txt"
    new.parent.mkdir()
    old.write_text("x")
    new.write_text("y")
    past = time.time() - 48 * 3600
    os.utime(old, (past, past))
    empty = tmp_path / "empty"
    empty.mkdir()
    assert cleanup_temp_files(tmp_path, 24) == 1
    assert not old.exists() and new.exists() and not empty.exists()
    assert cleanup_temp_files(tmp_path / "missing", 24) == 0


def test_every_task_module_is_loaded_and_scheduled_jobs_exist():
    from app.tasks.celery_app import celery_app
    from app.tasks.celery_config import TASK_MODULES
    from app.tasks.celery_schedule import BEAT_SCHEDULE

    celery_app.loader.import_default_modules()
    names = set(celery_app.tasks)
    for entry in BEAT_SCHEDULE.values():
        assert entry["task"] in names, entry["task"]
    assert {
        "app.tasks.invoice_tasks",
        "app.tasks.usage_tasks",
        "app.tasks.cleanup_tasks",
        "app.tasks.notification_tasks",
        "app.tasks.email_tasks",
    } <= set(TASK_MODULES)
    assert {
        "invoices.generate_pdf",
        "notifications.send",
        "emails.send",
        "documents.process",
    } <= names
