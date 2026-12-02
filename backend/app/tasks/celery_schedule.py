from celery.schedules import crontab

BEAT_SCHEDULE: dict[str, dict] = {
    "process-subscription-expirations": {
        "task": "subscriptions.process_expirations",
        "schedule": crontab(minute="*/10"),
    },
    "renewal-reminders": {
        "task": "subscriptions.send_renewal_reminders",
        "schedule": crontab(minute=15),
    },
    "assign-missing-free-plans": {
        "task": "subscriptions.assign_missing_free",
        "schedule": crontab(minute=30, hour="*/6"),
    },
    "reconcile-payments": {
        "task": "payments.reconcile",
        "schedule": crontab(minute="*/5"),
    },
    "retry-webhooks": {
        "task": "payments.retry_webhooks",
        "schedule": crontab(minute="*"),
    },
    "store-missing-invoice-pdfs": {
        "task": "invoices.store_missing_pdfs",
        "schedule": crontab(minute="*/15"),
    },
    "usage-cleanup": {
        "task": "usage.cleanup",
        "schedule": crontab(minute="*/10"),
    },
    "usage-reconcile": {
        "task": "usage.reconcile",
        "schedule": crontab(minute="*/5"),
    },
    "cleanup-tokens": {
        "task": "auth.cleanup_tokens",
        "schedule": crontab(minute=40, hour=3),
    },
    "cleanup-temp-files": {
        "task": "files.cleanup_temp",
        "schedule": crontab(minute=20),
    },
    "purge-api-logs": {
        "task": "logs.purge_api_logs",
        "schedule": crontab(minute=20, hour=4),
    },
    "purge-read-notifications": {
        "task": "notifications.purge_read",
        "schedule": crontab(minute=50, hour=3),
    },
    "retry-failed-documents": {
        "task": "documents.retry_failed",
        "schedule": crontab(minute="*/10"),
    },
    "cleanup-deleted-documents": {
        "task": "documents.cleanup_deleted",
        "schedule": crontab(minute="*/10"),
    },
    "cleanup-orphaned-files": {
        "task": "documents.cleanup_orphans",
        "schedule": crontab(minute=45),
    },
    "reconcile-document-storage": {
        "task": "documents.reconcile_storage",
        "schedule": crontab(minute=10, hour=4),
    },
}
