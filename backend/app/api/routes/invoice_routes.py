"""Invoice PDF download. Plain HTTP because GraphQL can't return a binary file; invoice data
itself is available through the `invoice` and `invoices` GraphQL queries."""

import uuid

from fastapi import APIRouter
from fastapi.responses import Response

from app.api.dependencies import CurrentUser, ServicesDep

router = APIRouter(tags=["invoices"])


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
