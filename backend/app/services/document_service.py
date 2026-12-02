"""Documents: upload (direct/presigned or through the API), validation, scanning and
quarantine, listing and search, conversation attachments, secure deletion, and the
processing pipeline (extract -> chunk -> embed -> index) the Celery tasks run.

Ownership: every user-facing method loads documents through the owner-scoped repository,
so another user's document is simply "not found".
"""

import builtins
import csv
import io
import json
import uuid
from collections.abc import AsyncIterable, Callable
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.models import Document, DocumentChunk, User
from app.models.enums import DocumentStage, DocumentStatus
from app.repositories.conversation_document_repository import (
    ConversationDocumentRepository,
)
from app.repositories.conversation_repository import ConversationRepository
from app.repositories.document_chunk_repository import (
    DocumentChunkRepository,
    SearchFilters,
)
from app.repositories.document_repository import DocumentRepository
from app.responses.exceptions import (
    AppException,
    BadGatewayException,
    BadRequestException,
    ConflictException,
    FeatureNotAvailableException,
    ForbiddenException,
    GatewayTimeoutException,
    NotFoundException,
    ServiceUnavailableException,
    UnsupportedMediaTypeException,
    UsageLimitException,
)
from app.schemas.document_schema import (
    DocumentSearchHit,
    DocumentSearchRequest,
    UploadRequest,
    UploadTargetOut,
)
from app.services.entitlement_service import (
    FEATURE_DOCUMENT_UPLOAD,
    FEATURE_MAX_DOCUMENTS,
    FEATURE_MAX_FILE_SIZE_MB,
    FEATURE_MAX_STORAGE_MB,
    FEATURE_RAG,
    EntitlementService,
    PlanContext,
)
from app.services.rag.document_loader import (
    DocumentLoadError,
    LoadedDocument,
    PageText,
    load_document,
)
from app.services.rag.embedding_service import EmbeddingService
from app.services.rag.retrieval_service import RetrievalService
from app.services.rag.text_splitter import TextSplitter
from app.services.storage_service import StorageService
from app.services.token_reservation_service import TokenReservationService
from app.services.usage_service import UsageService
from app.utils.datetime_utils import utcnow
from app.utils.file_hash import sha256_bytes, sha256_text
from app.utils.file_validator import (
    EXTENSION_FOR,
    check_signature,
    scan,
    validate_upload,
)
from app.utils.text_utils import csv_safe

logger = get_logger(__name__)

Enqueue = Callable[[uuid.UUID], None]
MB = 1024 * 1024
MAX_ATTACHMENTS = 20
INSERT_BATCH = 200
TEMPORARY_ERRORS = (
    BadGatewayException,
    GatewayTimeoutException,
    ServiceUnavailableException,
)


class Superseded(Exception):
    pass


class DocumentService:
    def __init__(
        self,
        session: AsyncSession,
        documents: DocumentRepository,
        chunks: DocumentChunkRepository,
        attachments: ConversationDocumentRepository,
        conversations: ConversationRepository,
        storage: StorageService,
        entitlements: EntitlementService,
        reservations: TokenReservationService | None = None,
        usage: UsageService | None = None,
        embeddings: Callable[[], EmbeddingService] | None = None,
        enqueue: Enqueue | None = None,
    ):
        self.session = session
        self.documents = documents
        self.chunks = chunks
        self.attachments = attachments
        self.conversations = conversations
        self.storage = storage
        self.entitlements = entitlements
        self.reservations = reservations
        self.usage = usage
        self._embeddings = embeddings
        self.enqueue = enqueue

    async def _upload_limits(self, user: User, size: int) -> tuple[PlanContext, int]:
        """The plan allows uploads, another document, a file this size and the storage it
        needs. Returns (plan, maximum file size in bytes)."""
        ctx = await self.entitlements.plan_context(user.id)
        self.entitlements.require_feature(
            ctx, FEATURE_DOCUMENT_UPLOAD, "Document upload isn't included in your plan"
        )
        max_documents = ctx.feature_int(FEATURE_MAX_DOCUMENTS)
        if max_documents and await self.documents.count_live(user.id) >= max_documents:
            raise FeatureNotAvailableException(
                f"Your plan allows up to {max_documents} documents",
                {"limit": max_documents},
            )
        max_mb = min(
            ctx.feature_int(FEATURE_MAX_FILE_SIZE_MB, settings.MAX_UPLOAD_MB)
            or settings.MAX_UPLOAD_MB,
            settings.MAX_UPLOAD_MB,
        )
        if size > max_mb * MB:
            raise FeatureNotAvailableException(
                f"Your plan allows files up to {max_mb} MB",
                {"max_file_size_mb": max_mb},
            )
        quota_mb = ctx.feature_int(FEATURE_MAX_STORAGE_MB)
        if quota_mb:
            used = await self.documents.storage_used(user.id)
            if used + size > quota_mb * MB:
                raise FeatureNotAvailableException(
                    f"Your plan's {quota_mb} MB of document storage is used up",
                    {
                        "quota_mb": quota_mb,
                        "used_bytes": used,
                        "needed_bytes": size,
                    },
                )
        return ctx, max_mb * MB

    async def _create(self, user: User, request: UploadRequest) -> Document:
        _ctx, max_bytes = await self._upload_limits(user, request.size_bytes)
        spec = validate_upload(
            request.file_name, request.content_type, request.size_bytes, max_bytes
        )
        if request.sha256:
            await self._refuse_duplicate(user.id, request.sha256)
        document_id = uuid.uuid4()
        document = await self.documents.add(
            Document(
                id=document_id,
                user_id=user.id,
                file_name=spec.file_name,
                content_type=spec.content_type,
                size_bytes=request.size_bytes,
                storage_key=self.storage.document_key(
                    user.id, document_id, EXTENSION_FOR[spec.content_type]
                ),
                storage_backend=self.storage.backend,
                sha256=None,
                status=DocumentStatus.UPLOADING,
                stage=DocumentStage.UPLOADING,
                doc_metadata={"declared_sha256": request.sha256}
                if request.sha256
                else None,
            )
        )
        return document

    async def _refuse_duplicate(self, user_id: uuid.UUID, sha256: str) -> None:
        existing = await self.documents.find_duplicate(user_id, sha256)
        if existing is not None:
            raise ConflictException(
                f"You already uploaded this file ({existing.file_name})",
                {"document_id": str(existing.id)},
                reason="DUPLICATE_RECORD",
            )

    async def initialize_upload(
        self, user: User, request: UploadRequest
    ) -> UploadTargetOut:
        """Step 1 of a direct upload: checks, a document in UPLOADING, and where to send
        the file (the signed local upload URL)."""
        document = await self._create(user, request)
        await self.session.commit()
        target = await self.storage.upload_target(
            user.id,
            document.id,
            document.storage_key,
            document.content_type,
            document.size_bytes,
        )
        return UploadTargetOut(
            document_id=document.id,
            method=target.method,
            url=target.url,
            fields=target.fields,
            headers=target.headers,
            max_bytes=document.size_bytes,
            expires_at=target.expires_at,
        )

    async def receive_upload(
        self, user: User, token: str, chunks: AsyncIterable[bytes], length: int | None
    ) -> None:
        grant = self.storage.read_upload_token(token)
        if grant.user_id != user.id:
            raise ForbiddenException("This upload URL belongs to another account")
        document = await self.documents.get_for_user(grant.document_id, user.id)
        if (
            document is None
            or document.status != DocumentStatus.UPLOADING
            or document.storage_key != grant.key
        ):
            raise NotFoundException("Upload not found")
        if length is not None and length > grant.max_bytes:
            raise BadRequestException("The upload is larger than declared")
        await self.storage.storage.save_stream(
            grant.key, chunks, grant.content_type, grant.max_bytes
        )

    async def complete_upload(self, user: User, document_id: uuid.UUID) -> Document:
        """Step 2: the file is checked (size, checksum, type signature, duplicate, scan);
        clean files are queued for processing, suspicious ones quarantined."""
        document = await self.documents.get_for_user(
            document_id, user.id, for_update=True
        )
        if document is None:
            raise NotFoundException("Document not found")
        if document.status != DocumentStatus.UPLOADING:
            return document
        size = await self.storage.size(document.storage_key)
        if size is None:
            raise BadRequestException("The file hasn't been uploaded yet")
        if size != document.size_bytes:
            await self._reject(document)
            raise BadRequestException(
                "The uploaded file's size doesn't match",
                {"expected": document.size_bytes},
            )
        data = await self.storage.read(document.storage_key)
        return await self._accept(user, document, data)

    async def upload_bytes(
        self, user: User, file_name: str, content_type: str | None, data: bytes
    ) -> Document:
        request = UploadRequest(
            file_name=file_name or "document",
            content_type=content_type,
            size_bytes=len(data) or 1,
            sha256=sha256_bytes(data),
        )
        if not data:
            validate_upload(request.file_name, content_type, 0, 1)
        document = await self._create(user, request)
        await self.storage.save(document.storage_key, data, document.content_type)
        return await self._accept(user, document, data)

    async def _accept(self, user: User, document: Document, data: bytes) -> Document:
        digest = sha256_bytes(data)
        declared = (document.doc_metadata or {}).get("declared_sha256")
        if declared and declared != digest:
            await self._reject(document)
            raise BadRequestException(
                "The file's SHA-256 doesn't match the declared one"
            )
        try:
            check_signature(data, document.content_type)
        except UnsupportedMediaTypeException:
            await self._reject(document)
            raise
        verdict = await scan(data, document.content_type)
        if (
            not verdict.clean
            and verdict.threat
            and verdict.threat.startswith(("corrupt", "not_a_"))
        ):
            await self._reject(document)
            raise UnsupportedMediaTypeException("The file is damaged or not that type")
        existing = await self.documents.find_duplicate(user.id, digest)
        if existing is not None and existing.id != document.id:
            await self._reject(document)
            await self._refuse_duplicate(user.id, digest)
        document.sha256 = digest
        document.doc_metadata = None
        if not verdict.clean:
            document.storage_key = await self.storage.quarantine(document.storage_key)
            document.status = DocumentStatus.QUARANTINED
            document.stage = DocumentStage.FAILED
            document.error_code = "quarantined"
            document.error_message = "The file was blocked by the security scan"
            logger.warning(
                "document_quarantined",
                extra={
                    "document_id": str(document.id),
                    "threat": verdict.threat,
                    "scanner": verdict.scanner,
                },
            )
        else:
            document.status = DocumentStatus.PENDING
            document.stage = DocumentStage.QUEUED
            document.progress = 0
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictException(
                "You already uploaded this file", reason="DUPLICATE_RECORD"
            ) from exc
        if document.status == DocumentStatus.PENDING:
            self._queue(document.id)
        return document

    async def _reject(self, document: Document) -> None:
        key = document.storage_key
        await self.documents.delete(document)
        await self.session.commit()
        try:
            await self.storage.delete(key)
        except Exception:
            logger.warning(
                "rejected_upload_delete_failed", extra={"document_id": str(document.id)}
            )

    def _queue(self, document_id: uuid.UUID) -> None:
        if self.enqueue is None:
            return
        try:
            self.enqueue(document_id)
        except Exception:
            logger.exception(
                "document_enqueue_failed", extra={"document_id": str(document_id)}
            )

    async def get(self, user: User, document_id: uuid.UUID) -> Document:
        document = await self.documents.get_for_user(document_id, user.id)
        if document is None:
            raise NotFoundException("Document not found")
        return document

    async def list(
        self,
        user: User,
        *,
        query: str | None = None,
        statuses: list[DocumentStatus] | None = None,
        sort_by: str = "created_at",
        descending: bool = True,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[Document], int]:
        return await self.documents.search_for_user(
            user.id,
            query=query,
            statuses=statuses,
            sort_by=sort_by,
            descending=descending,
            offset=offset,
            limit=limit,
        )

    async def export_csv(self, user: User) -> str:
        items, _ = await self.documents.search_for_user(user.id, limit=10_000)
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(
            ["file_name", "status", "size_bytes", "pages", "chunks", "created_at"]
        )
        for d in items:
            writer.writerow(
                [
                    csv_safe(d.file_name),
                    csv_safe(d.status.value),
                    d.size_bytes,
                    d.page_count or "",
                    d.chunk_count,
                    d.created_at.isoformat(),
                ]
            )
        return out.getvalue()

    async def search(
        self, user: User, request: DocumentSearchRequest, retrieval: RetrievalService
    ) -> builtins.list[DocumentSearchHit]:
        ctx = await self.entitlements.plan_context(user.id)
        self.entitlements.require_feature(
            ctx, FEATURE_RAG, "Searching documents isn't included in your plan"
        )
        if request.document_ids:
            owned = {
                d.id for d in await self.documents.owned(user.id, request.document_ids)
            }
            if missing := [str(i) for i in request.document_ids if i not in owned]:
                raise NotFoundException("Document not found", {"document_ids": missing})
        result = await retrieval.retrieve(
            user.id,
            request.query,
            SearchFilters(
                document_ids=request.document_ids,
                content_types=request.content_types,
                page_from=request.page_from,
                page_to=request.page_to,
            ),
            top_k=request.top_k,
            min_score=request.min_score,
            hybrid=request.hybrid,
        )
        if self.usage is not None and result.query_tokens:
            await self.usage.record_query_embedding(
                user.id, None, None, result.query_tokens
            )
            await self.session.commit()
        return [
            DocumentSearchHit(
                chunk_id=m.chunk_id,
                document_id=m.document_id,
                file_name=m.file_name,
                content=m.content,
                score=round(m.score, 4),
                page_start=m.page_start,
                page_end=m.page_end,
                heading=m.metadata.get("heading"),
            )
            for m in result.matches
        ]

    async def _conversation(self, user: User, conversation_id: uuid.UUID):
        conversation = await self.conversations.get_for_user(conversation_id, user.id)
        if conversation is None:
            raise NotFoundException("Conversation not found")
        return conversation

    async def attach(
        self, user: User, conversation_id: uuid.UUID, document_id: uuid.UUID
    ) -> builtins.list[Document]:
        ctx = await self.entitlements.plan_context(user.id)
        self.entitlements.require_feature(
            ctx, FEATURE_RAG, "Chatting with documents isn't included in your plan"
        )
        await self._conversation(user, conversation_id)
        document = await self.get(user, document_id)
        if document.status in (DocumentStatus.QUARANTINED, DocumentStatus.UPLOADING):
            raise BadRequestException("This document can't be used in chats")
        attached = await self.attachments.document_ids(conversation_id)
        if document_id not in attached and len(attached) >= MAX_ATTACHMENTS:
            raise BadRequestException(
                f"A conversation can have at most {MAX_ATTACHMENTS} documents"
            )
        await self.attachments.attach(conversation_id, document_id)
        await self.session.commit()
        return await self.attachments.documents(conversation_id)

    async def detach(
        self, user: User, conversation_id: uuid.UUID, document_id: uuid.UUID
    ) -> builtins.list[Document]:
        await self._conversation(user, conversation_id)
        await self.attachments.detach(conversation_id, document_id)
        await self.session.commit()
        return await self.attachments.documents(conversation_id)

    async def conversation_documents(
        self, user: User, conversation_id: uuid.UUID
    ) -> builtins.list[Document]:
        await self._conversation(user, conversation_id)
        return await self.attachments.documents(conversation_id)

    async def delete(self, user: User, document_id: uuid.UUID) -> None:
        """Secure deletion: at once, the document disappears everywhere, its chunks
        (text and vectors) are deleted, it's detached from conversations and any
        processing run is cancelled; then the stored file is deleted and the record
        removed (a cleanup job retries if storage is unavailable). Citations already
        shown in chats keep only the file name, page and a short snippet."""
        document = await self.documents.get_for_user(
            document_id, user.id, for_update=True
        )
        if document is None:
            raise NotFoundException("Document not found")
        document.status = DocumentStatus.DELETED
        document.deleted_at = utcnow()
        document.processing_run += 1
        await self.chunks.delete_for_document(document.id)
        await self.attachments.detach_everywhere(document.id)
        await self.session.commit()
        logger.info("document_deleted", extra={"document_id": str(document.id)})
        await self.purge(document)

    async def purge(self, document: Document) -> bool:
        """Deletes a deleted document's files, then its record. False: storage failed
        (kept for the cleanup job)."""
        prefix = f"documents/{document.user_id}/{document.id}/"
        quarantine = f"quarantine/{document.user_id}/{document.id}/"
        try:
            keys = {document.storage_key}
            for base in (prefix, quarantine):
                keys |= {item.key async for item in self.storage.storage.list(base)}
            await self.storage.delete(*sorted(keys))
        except Exception:
            logger.warning(
                "document_purge_failed", extra={"document_id": str(document.id)}
            )
            return False
        await self.documents.delete(document)
        await self.session.commit()
        return True

    async def retry(self, user: User, document_id: uuid.UUID) -> Document:
        document = await self.documents.get_for_user(
            document_id, user.id, for_update=True
        )
        if document is None:
            raise NotFoundException("Document not found")
        if document.status == DocumentStatus.QUARANTINED:
            raise BadRequestException("Quarantined documents can't be processed")
        if document.status in (DocumentStatus.UPLOADING, DocumentStatus.PENDING):
            raise BadRequestException("The document isn't ready to process yet")
        if document.status == DocumentStatus.PROCESSING:
            return document
        ctx = await self.entitlements.plan_context(user.id)
        self.entitlements.require_feature(
            ctx,
            FEATURE_DOCUMENT_UPLOAD,
            "Document processing isn't included in your plan",
        )
        document.status = DocumentStatus.PENDING
        document.stage = DocumentStage.QUEUED
        document.progress = 0
        document.attempts = 0
        document.error_code = None
        document.error_message = None
        await self.session.commit()
        self._queue(document.id)
        return document


class DocumentProcessor:
    """The processing pipeline. Each step locks the document row and checks it still runs
    the same processing run, so a retry, a duplicate task or a deletion never mixes two
    runs' chunks (a superseded run just stops). Steps are idempotent."""

    def __init__(self, service: DocumentService):
        self.service = service
        self.session = service.session
        self.documents = service.documents
        self.chunks = service.chunks
        self.storage = service.storage

    def _extracted_key(self, document: Document, run: int) -> str:
        return f"documents/{document.user_id}/{document.id}/extracted-{run}.json"

    async def _current(self, document_id: uuid.UUID, run: int) -> Document:
        document = await self.documents.lock(document_id)
        if (
            document is None
            or document.deleted_at is not None
            or document.processing_run != run
            or document.status != DocumentStatus.PROCESSING
        ):
            await self.session.rollback()
            raise Superseded()
        return document

    async def _stage(
        self, document: Document, stage: DocumentStage, progress: int
    ) -> None:
        document.stage = stage
        document.progress = progress
        await self.session.commit()

    async def start(self, document_id: uuid.UUID) -> int | None:
        """Claims a new run. Refuses (permanently) when the owner's plan no longer
        includes documents (e.g. the subscription expired)."""
        run = await self.documents.claim_run(document_id)
        await self.session.commit()
        if run is None:
            return None
        try:
            document = await self._current(document_id, run)
        except Superseded:
            return None
        ctx = await self.service.entitlements.plan_context(document.user_id)
        if not ctx.feature_enabled(FEATURE_DOCUMENT_UPLOAD):
            await self.fail(
                document_id,
                run,
                FeatureNotAvailableException(
                    "Your plan no longer includes documents; upgrade to process it"
                ),
            )
            return None
        return run

    async def extract(self, document_id: uuid.UUID, run: int) -> None:
        document = await self._current(document_id, run)
        await self._stage(document, DocumentStage.EXTRACTING, 10)
        data = await self.storage.read(document.storage_key)
        loaded = load_document(data, document.content_type)
        del data
        document = await self._current(document_id, run)
        payload = json.dumps(
            {"pages": [[p.number, p.text] for p in loaded.pages]}, ensure_ascii=False
        ).encode()
        await self.storage.save(
            self._extracted_key(document, run), payload, "application/json"
        )
        document.page_count = loaded.page_count
        document.doc_metadata = loaded.metadata or None
        await self._stage(document, DocumentStage.CHUNKING, 30)
        logger.info(
            "document_extracted",
            extra={
                "document_id": str(document_id),
                "pages": loaded.page_count,
                "chars": loaded.char_count,
            },
        )

    async def _pages(self, document: Document, run: int) -> LoadedDocument:
        raw = json.loads(await self.storage.read(self._extracted_key(document, run)))
        return LoadedDocument(
            [PageText(number, text) for number, text in raw["pages"]],
            document.page_count,
        )

    async def chunk(self, document_id: uuid.UUID, run: int, model_id: str) -> int:
        """Replaces the document's chunks; embeddings of unchanged text (by hash) are
        kept, and reused from the user's other documents, so they're never paid twice."""
        document = await self._current(document_id, run)
        loaded = await self._pages(document, run)
        pieces = TextSplitter().split(loaded.pages)
        if not pieces:
            raise DocumentLoadError("empty", "No text found in the document")
        hashes = [sha256_text(model_id, p.content) for p in pieces]
        known = await self.chunks.embeddings_by_hash(document.id, model_id)
        missing = [h for h in set(hashes) if h not in known]
        known |= await self.chunks.reusable_embeddings(
            document.user_id, missing, model_id
        )
        await self.chunks.delete_for_document(document.id)
        for start in range(0, len(pieces), INSERT_BATCH):
            await self.chunks.add_all(
                [
                    DocumentChunk(
                        document_id=document.id,
                        chunk_index=p.index,
                        content=p.content,
                        token_count=p.token_count,
                        page_start=p.page_start,
                        page_end=p.page_end,
                        chunk_metadata=p.metadata or None,
                        content_hash=h,
                        embedding=known.get(h),
                        embedding_model=model_id if h in known else None,
                    )
                    for p, h in zip(
                        pieces[start : start + INSERT_BATCH],
                        hashes[start : start + INSERT_BATCH],
                        strict=True,
                    )
                ]
            )
        document.chunk_count = len(pieces)
        await self._stage(document, DocumentStage.EMBEDDING, 40)
        try:
            await self.storage.delete(self._extracted_key(document, run))
        except Exception:
            logger.debug("extracted_text_delete_failed", exc_info=True)
        return len(pieces)

    async def embed(
        self, document_id: uuid.UUID, run: int, embeddings: EmbeddingService
    ) -> int:
        """Embeds chunks without a vector, in batches (progress 40-90). The plan's
        embedding budget is reserved first and reconciled with the actual tokens."""
        document = await self._current(document_id, run)
        remaining, estimate = await self.chunks.count_without_embedding(document.id)
        if remaining == 0:
            await self._stage(document, DocumentStage.INDEXING, 90)
            return 0
        service = self.service
        user_id = document.user_id
        ctx = await service.entitlements.plan_context(user_id)
        reservation = await service.reservations.reserve_embedding(  # type: ignore[union-attr]
            user_id, ctx, estimate
        )
        await self.session.commit()
        tokens, done = 0, 0
        try:
            while True:
                document = await self._current(document_id, run)
                batch = await self.chunks.without_embedding(
                    document_id, embeddings.batch_size
                )
                if not batch:
                    break
                result = await embeddings.embed_documents([c.content for c in batch])
                document = await self._current(document_id, run)
                for chunk, vector in zip(batch, result.vectors, strict=True):
                    await self.chunks.set_embedding(chunk.id, vector, result.model_id)
                tokens += result.input_tokens
                done += len(batch)
                await self._stage(
                    document,
                    DocumentStage.EMBEDDING,
                    40 + int(50 * done / max(remaining, 1)),
                )
        finally:
            await self.session.rollback()
            still_exists = await self.documents.get(document_id) is not None
            await service.usage.record_embedding(  # type: ignore[union-attr]
                reservation.id,
                user_id,
                document_id if still_exists else None,
                embeddings.model_id,
                tokens,
                f"embedding:{document_id}:{run}",
                reservation.subscription_id,
            )
            await self.session.commit()
        document = await self._current(document_id, run)
        document.embedding_tokens = (document.embedding_tokens or 0) + tokens
        await self._stage(document, DocumentStage.INDEXING, 90)
        return tokens

    async def index(self, document_id: uuid.UUID, run: int, model_id: str) -> None:
        """Marks the document searchable once every chunk has a vector (the HNSW index
        is maintained by PostgreSQL as rows are written)."""
        document = await self._current(document_id, run)
        left, _ = await self.chunks.count_without_embedding(document.id)
        if left:
            raise BadGatewayException(f"{left} chunks still have no embedding")
        from app.models.document_chunk import EMBEDDING_DIMENSIONS

        document.status = DocumentStatus.READY
        document.stage = DocumentStage.DONE
        document.progress = 100
        document.chunk_count = await self.chunks.count_for_document(document.id)
        document.embedding_model = model_id
        document.embedding_dimensions = EMBEDDING_DIMENSIONS
        document.processed_at = utcnow()
        document.error_code = None
        document.error_message = None
        await self.session.commit()
        logger.info(
            "document_ready",
            extra={"document_id": str(document_id), "chunks": document.chunk_count},
        )

    async def fail(self, document_id: uuid.UUID, run: int, exc: BaseException) -> None:
        await self.session.rollback()
        document = await self.documents.lock(document_id)
        if document is None or document.processing_run != run or document.deleted_at:
            await self.session.rollback()
            return
        if isinstance(exc, DocumentLoadError):
            code, message = exc.error_code, exc.message
        elif isinstance(exc, UsageLimitException):
            code, message = "limit", exc.message
        elif isinstance(exc, FeatureNotAvailableException):
            code, message = "plan", exc.message
        elif isinstance(exc, TEMPORARY_ERRORS):
            code, message = "temporary", exc.message
        elif isinstance(exc, AppException):
            code, message = "invalid", exc.message
        else:
            code, message = "temporary", "Processing failed; it will be retried"
        document.status = DocumentStatus.FAILED
        document.stage = DocumentStage.FAILED
        document.error_code = code
        document.error_message = message
        await self.session.commit()
        logger.warning(
            "document_processing_failed",
            extra={"document_id": str(document_id), "error_code": code},
        )

    async def run_all(
        self, document_id: uuid.UUID, embeddings: Callable[[], EmbeddingService]
    ) -> None:
        run = await self.start(document_id)
        if run is None:
            return
        try:
            service = embeddings()
            await self.extract(document_id, run)
            await self.chunk(document_id, run, service.model_id)
            await self.embed(document_id, run, service)
            await self.index(document_id, run, service.model_id)
        except Superseded:
            logger.info(
                "document_run_superseded", extra={"document_id": str(document_id)}
            )
        except Exception as exc:
            await self.fail(document_id, run, exc)


class DocumentMaintenance:
    def __init__(self, service: DocumentService):
        self.service = service
        self.documents = service.documents
        self.storage = service.storage

    async def purge_deleted(self, older_than: timedelta = timedelta(minutes=5)) -> int:
        purged = 0
        for document in await self.documents.deleted_before(utcnow() - older_than):
            purged += int(await self.service.purge(document))
        return purged

    async def remove_abandoned_uploads(self) -> int:
        before = utcnow() - timedelta(hours=settings.DOCUMENT_UPLOAD_TTL_HOURS)
        removed = 0
        for document in await self.documents.abandoned_uploads(before):
            document.deleted_at = utcnow()
            removed += int(await self.service.purge(document))
        return removed

    async def remove_expired_quarantine(self) -> int:
        before = utcnow() - timedelta(days=settings.QUARANTINE_RETENTION_DAYS)
        removed = 0
        for document in await self.documents.quarantined_before(before):
            removed += int(await self.service.purge(document))
        return removed

    async def remove_orphans(self, min_age: timedelta = timedelta(hours=1)) -> int:
        cutoff = utcnow() - min_age
        candidates: dict[uuid.UUID, list[str]] = {}
        for prefix in ("documents/", "quarantine/"):
            async for item in self.storage.storage.list(prefix):
                parts = item.key.split("/")
                if len(parts) < 4 or (item.modified_at and item.modified_at > cutoff):
                    continue
                try:
                    candidates.setdefault(uuid.UUID(parts[2]), []).append(item.key)
                except ValueError:
                    continue
        existing = await self.documents.existing_ids(set(candidates))
        orphaned = [
            k for doc, keys in candidates.items() if doc not in existing for k in keys
        ]
        if orphaned:
            await self.storage.delete(*orphaned)
            logger.info("orphaned_files_removed", extra={"count": len(orphaned)})
        return len(orphaned)

    async def reconcile_storage(self, batch: int = 200) -> dict[str, int]:
        """Checks stored files against the records: sizes are corrected (they count
        against storage quotas) and documents whose file is gone are marked failed."""
        checked = resized = missing = 0
        after: uuid.UUID | None = None
        while True:
            documents = await self.documents.stored(after, batch)
            if not documents:
                break
            for document in documents:
                checked += 1
                size = await self.storage.size(document.storage_key)
                if size is None:
                    missing += 1
                    if document.status != DocumentStatus.READY:
                        document.status = DocumentStatus.FAILED
                        document.stage = DocumentStage.FAILED
                        document.error_code = "storage_missing"
                        document.error_message = (
                            "The uploaded file is missing; upload it again"
                        )
                elif size != document.size_bytes:
                    resized += 1
                    document.size_bytes = size
            after = documents[-1].id
            await self.service.session.commit()
        return {"checked": checked, "resized": resized, "missing": missing}

    async def retry_failed(self) -> list[uuid.UUID]:
        ids = await self.documents.failed_for_retry(
            settings.DOCUMENT_MAX_PROCESSING_ATTEMPTS
        )
        for document_id in ids:
            document = await self.documents.lock(document_id)
            if document is not None:
                document.status = DocumentStatus.PENDING
                document.stage = DocumentStage.QUEUED
        await self.service.session.commit()
        return ids
