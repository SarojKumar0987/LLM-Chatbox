"""File transfer endpoints. Plain HTTP because GraphQL can't carry binary bodies; all other
document and invoice data goes through GraphQL.

PUT /api/uploads/{token}: the direct-upload target for documents.
The token (from initializeDocumentUpload) is signed, expires after
DOCUMENT_UPLOAD_URL_TTL_SECONDS and names one document, storage key and maximum size;
the caller must also be that document's owner (Bearer token). The body is streamed to
storage and cut off at the declared size. Nothing is processed here: the client then
calls completeDocumentUpload, which verifies and scans the file.

GET /api/invoices/{invoice_id}/pdf: invoice PDF download. Invoice data itself is available
through the `invoice` and `invoices` GraphQL queries.
"""

import uuid

from fastapi import APIRouter, Request, Response

from app.api.dependencies import CurrentUser, ServicesDep

router = APIRouter(tags=["files"])


@router.put("/uploads/{token}", status_code=204, response_class=Response)
async def upload_document_file(
    token: str, request: Request, user: CurrentUser, services: ServicesDep
) -> Response:
    length = request.headers.get("content-length")
    await services.documents.receive_upload(
        user,
        token,
        request.stream(),
        int(length) if length and length.isdigit() else None,
    )
    return Response(status_code=204)


@router.get(
    "/invoices/{invoice_id}/pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_invoice(
    invoice_id: uuid.UUID, user: CurrentUser, services: ServicesDep
) -> Response:
    invoice, data = await services.invoices.pdf_for_user(user, invoice_id)
    return Response(
        data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{invoice.invoice_number}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
