import uuid

from app.core.logger import get_logger
from app.models import Invoice
from app.repositories.payment_repository import (
    BillingProfileRepository,
    InvoiceRepository,
)
from app.services.invoice_service import InvoiceService
from app.services.storage.storage_factory import get_storage
from app.tasks.base import RETRY, single_run
from app.tasks.celery_app import celery_app
from app.tasks.runner import run_with_session

logger = get_logger(__name__)


def invoice_service(session) -> InvoiceService:
    return InvoiceService(
        session,
        InvoiceRepository(session),
        BillingProfileRepository(session),
        get_storage(),
    )


@celery_app.task(name="invoices.store_missing_pdfs", **RETRY)
@single_run("invoices.store_missing_pdfs")
def store_missing_invoice_pdfs() -> int:
    count = run_with_session(
        lambda session: invoice_service(session).store_missing_pdfs()
    )
    if count:
        logger.info("invoice_pdfs_stored", extra={"count": count})
    return count


@celery_app.task(name="invoices.generate_pdf", **RETRY)
def generate_invoice_pdf(invoice_id: str) -> bool:
    async def work(session) -> bool:
        invoice = await session.get(Invoice, uuid.UUID(invoice_id))
        if invoice is None:
            return False
        await invoice_service(session).store_pdf(invoice)
        await session.commit()
        return True

    return run_with_session(work)
