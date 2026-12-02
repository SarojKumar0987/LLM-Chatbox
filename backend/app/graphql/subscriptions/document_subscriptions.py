"""documentProgress: a document's processing status, pushed whenever it changes, until it
finishes (READY, FAILED, QUARANTINED or deleted). Ownership is checked before the first
event; each poll uses its own short-lived session, so nothing is held open."""

import asyncio
import time
import uuid
from collections.abc import AsyncGenerator

import strawberry

from app.core.config import settings
from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated
from app.graphql.types.document_type import DocumentProgressType
from app.models.enums import DocumentStage, DocumentStatus
from app.schemas.document_schema import DocumentProgressOut
from app.utils.datetime_utils import utcnow

MAX_SECONDS = 3600


@strawberry.type
class DocumentSubscription:
    @strawberry.subscription(
        extensions=[authenticated()],
        description="Processing progress of one of your documents, until it's finished",
    )
    async def document_progress(
        self, info: GQLInfo, document_id: uuid.UUID
    ) -> AsyncGenerator[DocumentProgressType]:
        user = await info.context.require_user()
        last: tuple | None = None
        deadline = time.monotonic() + MAX_SECONDS
        first = True
        while time.monotonic() < deadline:
            async with info.context.isolated_services() as services:
                document = await services.documents.documents.get(document_id)
            if document is None or document.user_id != user.id:
                if first:
                    async with info.context.isolated_services() as services:
                        await services.documents.get(user, document_id)
                state = DocumentProgressOut(
                    id=document_id,
                    status=DocumentStatus.DELETED,
                    stage=DocumentStage.FAILED,
                    progress=0,
                    error_message="The document was deleted",
                    chunk_count=0,
                    updated_at=utcnow(),
                )
            else:
                if first and document.deleted_at is not None:
                    async with info.context.isolated_services() as services:
                        await services.documents.get(user, document_id)
                state = DocumentProgressOut.model_validate(document)
            first = False
            key = (state.status, state.stage, state.progress)
            if key != last:
                last = key
                yield DocumentProgressType.from_pydantic(state)
            if state.finished:
                return
            await asyncio.sleep(settings.DOCUMENT_PROGRESS_POLL_SECONDS)
