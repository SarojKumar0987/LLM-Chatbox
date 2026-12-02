import uuid

import strawberry
from strawberry.experimental import pydantic as sp

from app.schemas.chat_schema import SourceOut


@sp.type(
    model=SourceOut,
    all_fields=True,
    name="MessageSource",
    description="A document passage a reply cited (kept when the document is deleted; "
    "documentId is then null)",
)
class SourceType:
    pass


@strawberry.type
class SourceRef:
    index: int
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    file_name: str
    score: float
    page_start: int | None = None
    page_end: int | None = None
    snippet: str | None = None
