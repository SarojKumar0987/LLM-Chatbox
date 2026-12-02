"""Celery settings (Redis broker and result backend).

Reliability:
- acks_late + reject_on_worker_lost: a task whose worker dies is redelivered, so every
  task is idempotent (rows claimed with SKIP LOCKED, dedupe keys, once-marks).
- Hard and soft time limits on every task; prefetch 1 so long tasks don't hold others.
- Transient failures retry with exponential backoff (app/tasks/base.py RETRY).
- Scheduled jobs take a Redis lock (single_run), so overlapping runs are skipped. Run
  exactly one beat process.
- broker visibility_timeout is longer than any task, so Redis doesn't redeliver a task
  that's still running.
- Redis must be 6.2 or newer (kombu uses ZADD GT). Use 127.0.0.1 rather than localhost in
  the Redis URLs on Windows (localhost resolution adds seconds per new connection there).
- The broker and result backend share REDIS_URL with app Redis clients. kombu's
  global_keyprefix isn't used: it breaks the transport's own Lua calls (EVALSHA).
"""

from typing import Any

from kombu import Queue

from app.core.config import settings

TASK_MODULES = [
    "app.tasks.subscription_tasks",
    "app.tasks.payment_tasks",
    "app.tasks.invoice_tasks",
    "app.tasks.usage_tasks",
    "app.tasks.email_tasks",
    "app.tasks.notification_tasks",
    "app.tasks.cleanup_tasks",
    "app.tasks.document_tasks",
    "app.tasks.embedding_tasks",
]

VISIBILITY_TIMEOUT = settings.CELERY_TASK_TIME_LIMIT_SECONDS * 2 + 600

BROKER_URL = settings.REDIS_URL.split("?", 1)[0]

CELERY_CONFIG: dict[str, Any] = {
    "broker_url": BROKER_URL,
    "result_backend": settings.REDIS_URL,
    "task_default_queue": "celery",
    "task_queues": tuple(
        Queue(name) for name in ("celery", "documents", "payments", "emails", "reports")
    ),
    "task_routes": {
        "documents.*": {"queue": "documents"},
        "embeddings.*": {"queue": "documents"},
        "payments.*": {"queue": "payments"},
        "emails.*": {"queue": "emails"},
        "invoices.*": {"queue": "reports"},
    },
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "timezone": "UTC",
    "enable_utc": True,
    "task_acks_late": True,
    "task_reject_on_worker_lost": True,
    "task_time_limit": settings.CELERY_TASK_TIME_LIMIT_SECONDS,
    "task_soft_time_limit": settings.CELERY_TASK_SOFT_TIME_LIMIT_SECONDS,
    "worker_prefetch_multiplier": 1,
    "worker_max_tasks_per_child": 1000,
    "result_expires": 3600,
    "task_ignore_result": True,
    "broker_connection_retry_on_startup": True,
    "broker_transport_options": {"visibility_timeout": VISIBILITY_TIMEOUT},
}
