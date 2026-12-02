import uuid
from datetime import datetime

from sqlalchemy import func, or_, select, update

from app.models import Document
from app.models.enums import DocumentStage, DocumentStatus
from app.repositories.base_repository import BaseRepository, like_pattern

LIVE = Document.deleted_at.is_(None)
SORT_COLUMNS = {
    "created_at": Document.created_at,
    "file_name": Document.file_name,
    "size_bytes": Document.size_bytes,
}


class DocumentRepository(BaseRepository[Document]):
    model = Document

    async def get_for_user(
        self, document_id: uuid.UUID, user_id: uuid.UUID, *, for_update: bool = False
    ) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id, Document.user_id == user_id, LIVE
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def lock(self, document_id: uuid.UUID) -> Document | None:
        stmt = (
            select(Document)
            .where(Document.id == document_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        query: str | None = None,
        statuses: list[DocumentStatus] | None = None,
        sort_by: str = "created_at",
        descending: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Document], int]:
        conditions = [Document.user_id == user_id, LIVE]
        if query:
            conditions.append(
                Document.file_name.ilike(like_pattern(query), escape="\\")
            )
        if statuses:
            conditions.append(Document.status.in_(statuses))
        column = SORT_COLUMNS.get(sort_by, Document.created_at)
        order = column.desc() if descending else column.asc()
        items = list(
            (
                await self.session.execute(
                    select(Document)
                    .where(*conditions)
                    .order_by(order, Document.id)
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        total = await self.session.scalar(
            select(func.count()).select_from(Document).where(*conditions)
        )
        return items, int(total or 0)

    async def owned_ready(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID]
    ) -> list[Document]:
        stmt = select(Document).where(
            Document.user_id == user_id,
            Document.id.in_(document_ids),
            Document.status == DocumentStatus.READY,
            LIVE,
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def owned(
        self, user_id: uuid.UUID, document_ids: list[uuid.UUID]
    ) -> list[Document]:
        stmt = select(Document).where(
            Document.user_id == user_id, Document.id.in_(document_ids), LIVE
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def count_live(self, user_id: uuid.UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.count())
                .select_from(Document)
                .where(Document.user_id == user_id, LIVE)
            )
            or 0
        )

    async def storage_used(self, user_id: uuid.UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.coalesce(func.sum(Document.size_bytes), 0)).where(
                    Document.user_id == user_id, LIVE
                )
            )
            or 0
        )

    async def find_duplicate(self, user_id: uuid.UUID, sha256: str) -> Document | None:
        return await self.get_by(
            Document.user_id == user_id, Document.sha256 == sha256, LIVE
        )

    async def claim_run(self, document_id: uuid.UUID) -> int | None:
        """Starts a processing run (superseding any run in progress); None when the
        document can't be processed (deleted, quarantined, still uploading)."""
        stmt = (
            update(Document)
            .where(
                Document.id == document_id,
                LIVE,
                Document.status.in_(
                    (
                        DocumentStatus.PENDING,
                        DocumentStatus.FAILED,
                        DocumentStatus.PROCESSING,
                        DocumentStatus.READY,
                    )
                ),
            )
            .values(
                processing_run=Document.processing_run + 1,
                attempts=Document.attempts + 1,
                status=DocumentStatus.PROCESSING,
                stage=DocumentStage.EXTRACTING,
                progress=5,
                error_code=None,
                error_message=None,
                updated_at=func.now(),
            )
            .returning(Document.processing_run)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def failed_for_retry(
        self, max_attempts: int, limit: int = 50
    ) -> list[uuid.UUID]:
        stmt = (
            select(Document.id)
            .where(
                Document.status == DocumentStatus.FAILED,
                Document.error_code == "temporary",
                Document.attempts < max_attempts,
                LIVE,
            )
            .order_by(Document.updated_at)
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def deleted_before(
        self, before: datetime, limit: int = 100
    ) -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.deleted_at.is_not(None), Document.deleted_at < before)
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def abandoned_uploads(
        self, before: datetime, limit: int = 100
    ) -> list[Document]:
        stmt = (
            select(Document)
            .where(
                Document.status == DocumentStatus.UPLOADING,
                Document.created_at < before,
                LIVE,
            )
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def quarantined_before(
        self, before: datetime, limit: int = 100
    ) -> list[Document]:
        stmt = (
            select(Document)
            .where(
                Document.status == DocumentStatus.QUARANTINED,
                Document.updated_at < before,
            )
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def stored(self, after_id: uuid.UUID | None, limit: int) -> list[Document]:
        conditions = [
            LIVE,
            or_(
                Document.status == DocumentStatus.READY,
                Document.status == DocumentStatus.PENDING,
                Document.status == DocumentStatus.PROCESSING,
                Document.status == DocumentStatus.FAILED,
            ),
        ]
        if after_id is not None:
            conditions.append(Document.id > after_id)
        stmt = select(Document).where(*conditions).order_by(Document.id).limit(limit)
        return list((await self.session.execute(stmt)).scalars().all())

    async def existing_ids(self, ids: set[uuid.UUID]) -> set[uuid.UUID]:
        if not ids:
            return set()
        stmt = select(Document.id).where(Document.id.in_(ids))
        return set((await self.session.execute(stmt)).scalars().all())
