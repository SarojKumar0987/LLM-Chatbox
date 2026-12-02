"""Document processing and housekeeping.

documents.process starts a processing run and chains its steps:
    documents.extract -> documents.chunk -> embeddings.generate -> embeddings.index
Each step is its own task (retried on temporary failures with backoff) and checks it still
belongs to the document's current run, so retries, duplicate deliveries and deletions
can't mix two runs. A permanent failure (corrupted/encrypted/empty file, limits) marks
the document failed without retrying; so does running out of attempts.
"""

import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from celery import chain
from celery.exceptions import Ignore

from app.core.config import settings
from app.core.logger import get_logger
from app.services.container import ServiceContainer
from app.services.document_service import TEMPORARY_ERRORS, Superseded
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session, worker_services

logger = get_logger(__name__)

STEP_RETRY: dict[str, Any] = {
    "bind": True,
    "max_retries": settings.DOCUMENT_MAX_PROCESSING_ATTEMPTS,
    "acks_late": True,
}


def run_step(
    task: Any,
    document_id: str,
    run: int,
    step: Callable[[ServiceContainer, uuid.UUID, int], Awaitable[Any]],
) -> Any:
    """Runs one pipeline step. Temporary errors: retried with exponential backoff until
    attempts run out. Anything else (or no attempts left): the document is marked failed
    and the chain stops."""
    doc_id = uuid.UUID(document_id)

    async def work(session) -> Any:
        services = worker_services(session)
        try:
            return await step(services, doc_id, run)
        except Superseded:
            logger.info("document_step_superseded", extra={"document_id": document_id})
            return Ignore
        except TEMPORARY_ERRORS as exc:
            if task.request.retries < task.max_retries:
                return exc
            await services.document_processor.fail(doc_id, run, exc)
            return Ignore
        except Exception as exc:
            await services.document_processor.fail(doc_id, run, exc)
            return Ignore

    outcome = run_with_session(work)
    if outcome is Ignore:
        raise Ignore()
    if isinstance(outcome, Exception):
        countdown = min(30 * 2**task.request.retries, 900)
        raise task.retry(exc=outcome, countdown=countdown)
    return outcome


@celery_app.task(name="documents.process", **RETRY)
def process_document(document_id: str) -> int | None:
    """Starts a run (refused when the owner's plan no longer includes documents) and
    queues its steps. Returns the run number."""

    async def start(session) -> int | None:
        return await worker_services(session).document_processor.start(
            uuid.UUID(document_id)
        )

    run = run_with_session(start)
    if run is None:
        return None
    chain(
        extract_text.si(document_id, run),
        chunk_text.si(document_id, run),
        celery_app.signature(
            "embeddings.generate", args=(document_id, run), immutable=True
        ),
        celery_app.signature(
            "embeddings.index", args=(document_id, run), immutable=True
        ),
    ).apply_async()
    return run


@celery_app.task(name="documents.extract", **STEP_RETRY)
def extract_text(self, document_id: str, run: int) -> None:
    async def step(services: ServiceContainer, doc_id: uuid.UUID, run: int) -> None:
        await services.document_processor.extract(doc_id, run)

    run_step(self, document_id, run, step)


@celery_app.task(name="documents.chunk", **STEP_RETRY)
def chunk_text(self, document_id: str, run: int) -> int:
    async def step(services: ServiceContainer, doc_id: uuid.UUID, run: int) -> int:
        return await services.document_processor.chunk(
            doc_id, run, services.embeddings().model_id
        )

    return run_step(self, document_id, run, step)


@celery_app.task(name="documents.retry_failed", **RETRY)
@single_run("documents.retry_failed")
def retry_failed_documents() -> int:
    async def work(session) -> list[uuid.UUID]:
        return await worker_services(session).document_maintenance.retry_failed()

    ids = run_with_session(work)
    for document_id in ids:
        process_document.delay(str(document_id))
    if ids:
        logger.info("documents_requeued", extra={"count": len(ids)})
    return len(ids)


@celery_app.task(name="documents.cleanup_deleted", **RETRY)
@single_run("documents.cleanup_deleted")
def cleanup_deleted_documents() -> dict[str, int]:
    """Finishes deletions (files, then records), drops uploads never completed and
    quarantined files past QUARANTINE_RETENTION_DAYS."""

    async def work(session) -> dict[str, int]:
        maintenance = worker_services(session).document_maintenance
        return {
            "deleted": await maintenance.purge_deleted(),
            "abandoned_uploads": await maintenance.remove_abandoned_uploads(),
            "quarantine_expired": await maintenance.remove_expired_quarantine(),
        }

    counts = run_with_session(work)
    logger.info("documents_cleaned_up", extra=counts)
    return counts


@celery_app.task(name="documents.cleanup_orphans", **RETRY)
@single_run("documents.cleanup_orphans")
def cleanup_orphaned_files() -> int:
    async def work(session) -> int:
        return await worker_services(session).document_maintenance.remove_orphans()

    return run_with_session(work)


@celery_app.task(name="documents.reconcile_storage", **RETRY)
@single_run("documents.reconcile_storage")
def reconcile_storage() -> dict[str, int]:
    async def work(session) -> dict[str, int]:
        return await worker_services(session).document_maintenance.reconcile_storage()

    counts = run_with_session(work)
    logger.info("storage_reconciled", extra=counts)
    return counts
