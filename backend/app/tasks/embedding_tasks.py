import uuid

from app.services.container import ServiceContainer
from app.tasks.celery_app import celery_app
from app.tasks.document_tasks import STEP_RETRY, run_step


@celery_app.task(name="embeddings.generate", **STEP_RETRY)
def generate_embeddings(self, document_id: str, run: int) -> int:
    """Embeds the document's chunks in batches (identical text reuses vectors), within
    the plan's embedding budget. Returns the tokens embedded."""

    async def step(services: ServiceContainer, doc_id: uuid.UUID, run: int) -> int:
        return await services.document_processor.embed(
            doc_id, run, services.embeddings()
        )

    return run_step(self, document_id, run, step)


@celery_app.task(name="embeddings.index", **STEP_RETRY)
def index_document(self, document_id: str, run: int) -> None:
    async def step(services: ServiceContainer, doc_id: uuid.UUID, run: int) -> None:
        await services.document_processor.index(
            doc_id, run, services.embeddings().model_id
        )

    run_step(self, document_id, run, step)
