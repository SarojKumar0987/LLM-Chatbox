import uuid
from enum import Enum

import strawberry
from strawberry.experimental import pydantic as sp

from app.schemas.chat_schema import SendMessageRequest
from app.schemas.document_schema import DocumentSearchRequest, UploadRequest


@sp.input(model=UploadRequest, all_fields=True, name="InitializeDocumentUploadInput")
class InitializeDocumentUploadInput:
    pass


@sp.input(model=DocumentSearchRequest, all_fields=True, name="DocumentSearchInput")
class DocumentSearchInput:
    pass


@strawberry.enum
class DocumentChatMode(Enum):
    QA = "qa"
    SUMMARIZE = "summarize"


@strawberry.enum
class DocumentSort(Enum):
    CREATED_AT = "created_at"
    FILE_NAME = "file_name"
    SIZE = "size_bytes"


@strawberry.input(
    description="A question about documents: the conversation's attached documents, or "
    "documentIds (your ready documents), or all your documents when neither is set"
)
class DocumentMessageInput:
    content: str
    document_ids: list[uuid.UUID] | None = None
    mode: DocumentChatMode = DocumentChatMode.QA
    model_id: uuid.UUID | None = None
    temperature: float | None = None
    parent_message_id: uuid.UUID | None = None
    client_request_id: str | None = None

    def to_pydantic(self) -> SendMessageRequest:
        return SendMessageRequest(
            content=self.content,
            document_ids=self.document_ids,
            use_documents=True,
            document_mode=self.mode.value,
            model_id=self.model_id,
            temperature=self.temperature,
            parent_message_id=self.parent_message_id,
            client_request_id=self.client_request_id,
        )
