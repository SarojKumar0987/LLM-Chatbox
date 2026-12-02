import strawberry
from strawberry.experimental import pydantic as sp
from strawberry.scalars import JSON

from app.models.enums import DocumentStage, DocumentStatus
from app.schemas.document_schema import (
    DocumentOut,
    DocumentProgressOut,
    DocumentSearchHit,
    UploadTargetOut,
)

strawberry.enum(DocumentStatus)
strawberry.enum(DocumentStage)


@sp.type(model=DocumentOut, all_fields=True, name="Document")
class DocumentType:
    pass


@sp.type(
    model=DocumentProgressOut,
    all_fields=True,
    name="DocumentProgress",
    description="Processing status: stage and progress (0-100) until READY or FAILED",
)
class DocumentProgressType:
    pass


@sp.type(
    model=UploadTargetOut,
    all_fields=True,
    name="UploadTarget",
    description="Upload the file here, then call completeDocumentUpload: send the file "
    "as the body of a PUT with `headers` and your Authorization header. Expires at "
    "expiresAt.",
)
class UploadTargetType:
    fields: JSON
    headers: JSON


@sp.type(model=DocumentSearchHit, all_fields=True, name="DocumentSearchHit")
class DocumentSearchHitType:
    pass
