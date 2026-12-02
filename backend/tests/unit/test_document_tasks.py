"""Celery document tasks with the database work replaced by fakes: run start and chaining,
superseded steps, chunking, and the scheduled maintenance jobs."""

import asyncio
import uuid
from types import SimpleNamespace

import fakeredis
import pytest

from app.responses.exceptions import BadGatewayException
from app.services.document_service import Superseded
from app.tasks import base as task_base
from app.tasks import document_tasks


@pytest.fixture(autouse=True)
def sync_redis():
    task_base.set_sync_redis(fakeredis.FakeRedis(decode_responses=True))
    yield
    task_base.set_sync_redis(None)


class FakeProcessor:
    def __init__(self, run=3, error: Exception | None = None):
        self.run = run
        self.error = error
        self.calls: list[tuple] = []
        self.failed: list[str] = []

    async def start(self, document_id):
        self.calls.append(("start", document_id))
        return self.run

    async def extract(self, document_id, run):
        self.calls.append(("extract", document_id, run))
        if self.error:
            raise self.error

    async def chunk(self, document_id, run, model_id):
        self.calls.append(("chunk", document_id, run, model_id))
        if self.error:
            raise self.error
        return 12

    async def embed(self, document_id, run, embedder):
        self.calls.append(("embed", document_id, run, embedder.model_id))
        return 321

    async def index(self, document_id, run, model_id):
        self.calls.append(("index", document_id, run, model_id))

    async def fail(self, document_id, run, exc):
        self.failed.append(type(exc).__name__)


class FakeMaintenance:
    def __init__(self, failed_ids=()):
        self.failed_ids = list(failed_ids)

    async def retry_failed(self):
        return self.failed_ids

    async def purge_deleted(self):
        return 2

    async def remove_abandoned_uploads(self):
        return 1

    async def remove_expired_quarantine(self):
        return 0

    async def remove_orphans(self):
        return 4

    async def reconcile_storage(self):
        return {"checked": 5, "resized": 1, "missing": 0}


@pytest.fixture
def worker(monkeypatch):
    holder = SimpleNamespace(
        processor=FakeProcessor(),
        maintenance=FakeMaintenance(),
        queued=[],
        chains=[],
    )
    monkeypatch.setattr(
        document_tasks, "run_with_session", lambda work: asyncio.run(work(None))
    )
    monkeypatch.setattr(
        document_tasks,
        "worker_services",
        lambda session: SimpleNamespace(
            document_processor=holder.processor,
            document_maintenance=holder.maintenance,
            embeddings=lambda: SimpleNamespace(model_id="embed-model-id"),
        ),
    )
    monkeypatch.setattr(
        document_tasks.process_document, "delay", lambda *a: holder.queued.append(a)
    )

    class FakeChain:
        def __init__(self, *signatures):
            self.signatures = signatures

        def apply_async(self):
            holder.chains.append(self.signatures)

    monkeypatch.setattr(document_tasks, "chain", FakeChain)
    return holder


def test_process_document_starts_a_run_and_chains_the_steps(worker):
    document_id = str(uuid.uuid4())
    result = document_tasks.process_document.apply(args=(document_id,))
    assert result.successful() and result.result == 3
    assert worker.processor.calls == [("start", uuid.UUID(document_id))]
    (signatures,) = worker.chains
    assert [s.task for s in signatures] == [
        "documents.extract",
        "documents.chunk",
        "embeddings.generate",
        "embeddings.index",
    ]
    assert all(tuple(s.args) == (document_id, 3) for s in signatures)
    assert all(s.immutable for s in signatures)


def test_process_document_refused_run_queues_nothing(worker):
    worker.processor = FakeProcessor(run=None)
    result = document_tasks.process_document.apply(args=(str(uuid.uuid4()),))
    assert result.successful() and result.result is None
    assert worker.chains == []


def test_chunk_step_uses_the_embedding_model(worker):
    document_id = uuid.uuid4()
    result = document_tasks.chunk_text.apply(args=(str(document_id), 2))
    assert result.successful() and result.result == 12
    assert worker.processor.calls == [("chunk", document_id, 2, "embed-model-id")]


def test_superseded_step_stops_quietly(worker):
    worker.processor = FakeProcessor(error=Superseded())
    result = document_tasks.extract_text.apply(args=(str(uuid.uuid4()), 1))
    assert result.state == "IGNORED"
    assert worker.processor.failed == []
    assert len(worker.processor.calls) == 1


def test_chunk_step_unexpected_error_marks_the_document_failed(worker):
    worker.processor = FakeProcessor(error=RuntimeError("bug"))
    result = document_tasks.chunk_text.apply(args=(str(uuid.uuid4()), 1))
    assert result.state == "IGNORED"
    assert worker.processor.failed == ["RuntimeError"]


def test_temporary_error_on_last_attempt_marks_failed(worker, monkeypatch):
    monkeypatch.setattr(document_tasks.extract_text, "max_retries", 0)
    worker.processor = FakeProcessor(error=BadGatewayException("down"))
    document_tasks.extract_text.apply(args=(str(uuid.uuid4()), 1))
    assert worker.processor.failed == ["BadGatewayException"]
    assert len(worker.processor.calls) == 1


def test_retry_failed_documents_requeues_them(worker):
    ids = [uuid.uuid4(), uuid.uuid4()]
    worker.maintenance = FakeMaintenance(ids)
    assert document_tasks.retry_failed_documents.apply().result == 2
    assert worker.queued == [(str(ids[0]),), (str(ids[1]),)]


def test_retry_failed_documents_with_nothing_to_do(worker):
    assert document_tasks.retry_failed_documents.apply().result == 0
    assert worker.queued == []


def test_maintenance_jobs_report_their_counts(worker):
    assert document_tasks.cleanup_deleted_documents.apply().result == {
        "deleted": 2,
        "abandoned_uploads": 1,
        "quarantine_expired": 0,
    }
    assert document_tasks.cleanup_orphaned_files.apply().result == 4
    assert document_tasks.reconcile_storage.apply().result == {
        "checked": 5,
        "resized": 1,
        "missing": 0,
    }


def test_maintenance_job_is_skipped_while_another_run_holds_the_lock(worker):
    with task_base.task_lock("documents.cleanup_orphans", 60) as acquired:
        assert acquired
        assert document_tasks.cleanup_orphaned_files.apply().result == {"skipped": True}


def test_embedding_steps(worker):
    from app.tasks.embedding_tasks import generate_embeddings, index_document

    document_id = uuid.uuid4()
    assert generate_embeddings.apply(args=(str(document_id), 4)).result == 321
    assert index_document.apply(args=(str(document_id), 4)).successful()
    assert worker.processor.calls == [
        ("embed", document_id, 4, "embed-model-id"),
        ("index", document_id, 4, "embed-model-id"),
    ]
