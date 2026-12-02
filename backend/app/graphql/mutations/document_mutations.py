"""Document mutations. Uploads, either:
- direct: initializeDocumentUpload -> PUT the file to the returned signed URL ->
  completeDocumentUpload; or
- through the API: uploadDocument(s) (GraphQL multipart; send 'GraphQL-Require-Preflight').
Either way the file is checked (type signature, size, SHA-256 duplicate, malware scan)
before it's queued for processing.
"""

import uuid
from typing import cast

import strawberry
from starlette.datastructures import UploadFile
from strawberry.file_uploads import Upload

from app.core.config import settings
from app.graphql.context import GQLInfo
from app.graphql.extensions.rate_limit import plan_limited
from app.graphql.inputs.document_input import (
    DocumentMessageInput,
    InitializeDocumentUploadInput,
)
from app.graphql.permissions import authenticated
from app.graphql.types.chat_types import SourceRef, TokenUsage
from app.graphql.types.common import OperationResult, convert, convert_all
from app.graphql.types.document_type import DocumentType, UploadTargetType
from app.responses.exceptions import (
    BadRequestException,
    PayloadTooLargeException,
    ValidationException,
)
from app.services.chat_service import stream_reply

CHUNK_BYTES = 64 * 1024
MAX_FILES_PER_REQUEST = 10


async def read_upload(file: Upload, max_bytes: int) -> bytes:
    """Reads in chunks and stops as soon as the limit is passed (never buffers an
    oversized file)."""
    upload = cast("UploadFile", file)
    chunks: list[bytes] = []
    size = 0
    while chunk := await upload.read(CHUNK_BYTES):
        size += len(chunk)
        if size > max_bytes:
            raise PayloadTooLargeException(
                f"Files can be at most {settings.MAX_UPLOAD_MB} MB",
                {"max_file_size_mb": settings.MAX_UPLOAD_MB},
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise BadRequestException("The file is empty")
    return data


async def close_uploads(files: list[Upload]) -> None:
    """Multipart files are spooled to temp files; close them however the request ends."""
    for file in files:
        await cast("UploadFile", file).close()


@strawberry.type
class DocumentAnswer:
    """A complete document-chat reply (sendDocumentMessage); the documentChat
    subscription streams the same thing."""

    conversation_id: uuid.UUID
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    status: str
    content: str
    sources: list[SourceRef]
    usage: TokenUsage | None
    error: str | None


@strawberry.type
class DocumentMutation:
    @strawberry.mutation(
        extensions=[authenticated()],
        description="Step 1 of a direct upload: checks your plan, size, storage and "
        "duplicates (send sha256), and returns where to upload the file",
    )
    async def initialize_document_upload(
        self, info: GQLInfo, input: InitializeDocumentUploadInput
    ) -> UploadTargetType:
        request = input.to_pydantic()
        user = await info.context.require_user()
        target = await (await info.context.services()).documents.initialize_upload(
            user, request
        )
        return UploadTargetType.from_pydantic(target)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Step 2: after uploading, verify the file and queue it for processing "
        "(status PENDING, or QUARANTINED if the security scan blocks it)",
    )
    async def complete_document_upload(
        self, info: GQLInfo, document_id: uuid.UUID
    ) -> DocumentType:
        user = await info.context.require_user()
        document = await (await info.context.services()).documents.complete_upload(
            user, document_id
        )
        return convert(DocumentType, document)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Upload through the API (multipart). PDF, DOCX, TXT, CSV or Markdown.",
    )
    async def upload_document(self, info: GQLInfo, file: Upload) -> DocumentType:
        try:
            user = await info.context.require_user()
            data = await read_upload(file, settings.MAX_UPLOAD_MB * 1024 * 1024)
        finally:
            await close_uploads([file])
        document = await (await info.context.services()).documents.upload_bytes(
            user,
            getattr(file, "filename", None) or "document",
            getattr(file, "content_type", None),
            data,
        )
        return convert(DocumentType, document)

    @strawberry.mutation(
        extensions=[authenticated()],
        description=f"Several files at once (at most {MAX_FILES_PER_REQUEST}); each is "
        "checked separately and all must succeed",
    )
    async def upload_documents(
        self, info: GQLInfo, files: list[Upload]
    ) -> list[DocumentType]:
        try:
            if not 1 <= len(files) <= MAX_FILES_PER_REQUEST:
                raise ValidationException(
                    f"Send 1 to {MAX_FILES_PER_REQUEST} files",
                    [
                        {
                            "field": "files",
                            "message": "Too many files",
                            "type": "value_error",
                        }
                    ],
                )
            user = await info.context.require_user()
            services = await info.context.services()
            documents = []
            for file in files:
                data = await read_upload(file, settings.MAX_UPLOAD_MB * 1024 * 1024)
                await cast("UploadFile", file).close()
                documents.append(
                    await services.documents.upload_bytes(
                        user,
                        getattr(file, "filename", None) or "document",
                        getattr(file, "content_type", None),
                        data,
                    )
                )
        finally:
            await close_uploads(files)
        return convert_all(DocumentType, documents)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Deletes the document, its text and vectors at once, and its file",
    )
    async def delete_document(self, info: GQLInfo, id: uuid.UUID) -> OperationResult:
        user = await info.context.require_user()
        await (await info.context.services()).documents.delete(user, id)
        return OperationResult(success=True, message="Document deleted")

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Process a failed (or stale) document again",
    )
    async def retry_document_processing(
        self, info: GQLInfo, id: uuid.UUID
    ) -> DocumentType:
        user = await info.context.require_user()
        document = await (await info.context.services()).documents.retry(user, id)
        return convert(DocumentType, document)

    @strawberry.mutation(
        extensions=[authenticated()],
        description="Questions in the conversation then use its attached documents",
    )
    async def attach_document_to_conversation(
        self, info: GQLInfo, conversation_id: uuid.UUID, document_id: uuid.UUID
    ) -> list[DocumentType]:
        user = await info.context.require_user()
        documents = await (await info.context.services()).documents.attach(
            user, conversation_id, document_id
        )
        return convert_all(DocumentType, documents)

    @strawberry.mutation(extensions=[authenticated()])
    async def detach_document_from_conversation(
        self, info: GQLInfo, conversation_id: uuid.UUID, document_id: uuid.UUID
    ) -> list[DocumentType]:
        user = await info.context.require_user()
        documents = await (await info.context.services()).documents.detach(
            user, conversation_id, document_id
        )
        return convert_all(DocumentType, documents)

    @strawberry.mutation(
        extensions=[plan_limited()],
        description="Ask about your documents and get the whole reply with its sources "
        "(the documentChat subscription streams it instead)",
    )
    async def send_document_message(
        self, info: GQLInfo, conversation_id: uuid.UUID, input: DocumentMessageInput
    ) -> DocumentAnswer:
        data = input.to_pydantic()
        user = await info.context.require_user()
        services = await info.context.services()
        prepared = await services.chat.prepare_send(
            user, conversation_id, data, data.client_request_id
        )
        infra = info.context.infra
        parts: list[str] = []
        sources: list[SourceRef] = []
        status, usage, error = "completed", None, None
        async for event in stream_reply(
            prepared, infra.llm_factory, infra.session_factory, infra.generation_control
        ):
            if event.kind == "delta":
                parts.append(event.data["text"])
            elif event.kind == "sources":
                sources = [SourceRef(**s) for s in event.data["sources"]]
            elif event.kind == "done":
                status = event.data["status"]
                usage = (
                    TokenUsage(**event.data["usage"]) if event.data["usage"] else None
                )
            elif event.kind == "error":
                status, error = "failed", event.data["message"]
        return DocumentAnswer(
            conversation_id=prepared.conversation_id,
            user_message_id=prepared.user_message_id,
            assistant_message_id=prepared.assistant_message_id,
            status=status,
            content="".join(parts),
            sources=sources,
            usage=usage,
            error=error,
        )
