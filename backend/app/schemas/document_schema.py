import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.models.enums import DocumentStage, DocumentStatus
from app.schemas.response_schema import ORMModel
from app.utils.file_hash import is_sha256


class DocumentOut(ORMModel):
    id: uuid.UUID
    file_name: str
    content_type: str
    size_bytes: int
    status: DocumentStatus
    stage: DocumentStage
    progress: int
    error_message: str | None
    chunk_count: int
    page_count: int | None
    sha256: str | None
    embedding_model: str | None
    embedding_dimensions: int | None
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None


class DocumentProgressOut(ORMModel):
    id: uuid.UUID
    status: DocumentStatus
    stage: DocumentStage
    progress: int
    error_message: str | None
    chunk_count: int
    updated_at: datetime

    @property
    def finished(self) -> bool:
        return self.status in (
            DocumentStatus.READY,
            DocumentStatus.FAILED,
            DocumentStatus.QUARANTINED,
            DocumentStatus.DELETED,
        )


class UploadRequest(BaseModel):
    file_name: str = Field(min_length=1, max_length=255)
    content_type: str | None = Field(None, max_length=150)
    size_bytes: int = Field(gt=0)
    sha256: str | None = Field(
        None, description="Hex SHA-256 of the file; duplicates are refused up front"
    )

    @field_validator("sha256")
    @classmethod
    def _sha(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.lower()
        if not is_sha256(value):
            raise ValueError("must be a 64-character hex SHA-256")
        return value


class UploadTargetOut(BaseModel):
    document_id: uuid.UUID
    method: str
    url: str
    fields: dict[str, Any]
    headers: dict[str, str]
    max_bytes: int
    expires_at: datetime


class DocumentSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    document_ids: list[uuid.UUID] | None = Field(None, max_length=50)
    top_k: int = Field(10, ge=1, le=50)
    min_score: float | None = Field(None, ge=0, le=1)
    hybrid: bool | None = None
    page_from: int | None = Field(None, ge=1)
    page_to: int | None = Field(None, ge=1)
    content_types: list[str] | None = Field(None, max_length=10)


class DocumentSearchHit(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    file_name: str
    content: str
    score: float
    page_start: int | None
    page_end: int | None
    heading: str | None
