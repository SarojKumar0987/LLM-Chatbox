import io
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logger import get_logger
from app.integrations.payments.base import run_blocking
from app.models import BillingProfile, Invoice, Payment, Refund, Subscription, User
from app.models.enums import InvoiceKind, InvoiceStatus
from app.repositories.payment_repository import (
    BillingProfileRepository,
    InvoiceRepository,
)
from app.responses.exceptions import BadRequestException, NotFoundException
from app.services.billing_tax import split_refund
from app.services.storage.base_storage import FileStorage

logger = get_logger(__name__)


def seller_details() -> dict[str, Any]:
    return {
        "name": settings.SELLER_NAME,
        "address": settings.SELLER_ADDRESS,
        "gstin": settings.SELLER_GSTIN,
        "email": settings.SELLER_EMAIL,
    }


def _money(currency: str, amount: Decimal | str) -> str:
    return f"{currency} {Decimal(amount):,.2f}"


def render_pdf(invoice: Invoice) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4
    left, y = 20 * mm, height - 25 * mm
    title = "TAX INVOICE" if invoice.kind == InvoiceKind.INVOICE else "CREDIT NOTE"

    def line(
        text: str,
        *,
        size: int = 10,
        bold: bool = False,
        x: float = left,
        step: float = 5.5 * mm,
    ) -> None:
        nonlocal y
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(x, y, text)
        y -= step

    seller = invoice.seller or {}
    customer = invoice.customer or {}
    details = invoice.details or {}
    pdf.setTitle(f"{title} {invoice.invoice_number}")
    line(title, size=18, bold=True, step=9 * mm)
    line(seller.get("name") or "", bold=True)
    for text in filter(
        None,
        [
            seller.get("address"),
            seller.get("gstin") and f"GSTIN: {seller['gstin']}",
            seller.get("email"),
        ],
    ):
        line(text)
    y -= 4 * mm
    line(f"Number: {invoice.invoice_number}", bold=True)
    line(f"Date: {(invoice.issued_at or invoice.created_at):%d %b %Y}")
    if invoice.kind == InvoiceKind.CREDIT_NOTE and details.get(
        "original_invoice_number"
    ):
        line(f"Against invoice: {details['original_invoice_number']}")
    if invoice.payment_reference:
        line(f"Payment reference: {invoice.payment_reference}")
    y -= 4 * mm
    line("Bill to", bold=True)
    for text in filter(
        None,
        [
            customer.get("name"),
            customer.get("email"),
            customer.get("address"),
            customer.get("gstin") and f"GSTIN: {customer['gstin']}",
        ],
    ):
        line(text)
    y -= 6 * mm

    pdf.setFont("Helvetica-Bold", 10)
    pdf.drawString(left, y, "Description")
    pdf.drawRightString(width - left, y, "Amount")
    y -= 2 * mm
    pdf.line(left, y, width - left, y)
    y -= 6 * mm
    pdf.setFont("Helvetica", 10)
    pdf.drawString(left, y, details.get("description") or "Subscription")
    pdf.drawRightString(width - left, y, _money(invoice.currency, invoice.amount))
    y -= 5.5 * mm
    if details.get("period_start") and details.get("period_end"):
        pdf.drawString(
            left,
            y,
            f"Period: {details['period_start'][:10]} to {details['period_end'][:10]}",
        )
        y -= 5.5 * mm
    y -= 3 * mm
    for label, amount, bold in [
        ("Taxable value", invoice.amount, False),
        (f"GST @ {Decimal(invoice.tax_rate):g}%", invoice.tax_amount, False),
        (
            "Total" if invoice.kind == InvoiceKind.INVOICE else "Total credited",
            invoice.total_amount,
            True,
        ),
    ]:
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
        pdf.drawString(width / 2, y, label)
        pdf.drawRightString(width - left, y, _money(invoice.currency, amount))
        y -= 5.5 * mm
    y -= 8 * mm
    pdf.setFont("Helvetica", 8)
    pdf.drawString(
        left, y, "This is a computer-generated document and needs no signature."
    )
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


class InvoiceService:
    def __init__(
        self,
        session: AsyncSession,
        invoices: InvoiceRepository,
        profiles: BillingProfileRepository,
        storage: FileStorage,
    ):
        self.session = session
        self.invoices = invoices
        self.profiles = profiles
        self.storage = storage

    async def admin_search(self, **filters: Any) -> tuple[list[Invoice], int]:
        since, until = filters.get("since"), filters.get("until")
        if since is not None and until is not None and until <= since:
            raise BadRequestException("'until' must be after 'since'")
        return await self.invoices.search(**filters)

    async def _customer(self, user: User) -> dict[str, Any]:
        profile = await self.profiles.get_for_user(user.id)
        if profile is None:
            return {"name": user.full_name, "email": user.email}
        address = ", ".join(
            filter(
                None,
                [
                    profile.address_line1,
                    profile.address_line2,
                    profile.city,
                    profile.state,
                    profile.postal_code,
                    profile.country,
                ],
            )
        )
        return {
            "name": profile.legal_name or user.full_name,
            "email": profile.email or user.email,
            "phone": profile.phone,
            "address": address or None,
            "gstin": profile.gstin,
        }

    async def issue_for_payment(
        self, payment: Payment, subscription: Subscription | None, user: User
    ) -> Invoice:
        existing = await self.invoices.invoice_for_payment(payment.id)
        if existing is not None:
            return existing
        now = datetime.now(UTC)
        plan = subscription.plan if subscription is not None else None
        details = {
            "description": f"{plan.name} plan ({(subscription.billing_interval or plan.billing_interval).value}ly)"
            if plan and subscription
            else "Subscription",
            "plan_code": plan.code if plan else None,
            "period_start": subscription.current_period_start.isoformat()
            if subscription and subscription.current_period_start
            else None,
            "period_end": subscription.current_period_end.isoformat()
            if subscription and subscription.current_period_end
            else None,
            "payment_method": payment.method,
        }
        base = (
            payment.base_amount
            if payment.base_amount is not None
            else payment.amount - payment.tax_amount
        )
        return await self.invoices.add(
            Invoice(
                user_id=payment.user_id,
                subscription_id=payment.subscription_id,
                payment_id=payment.id,
                kind=InvoiceKind.INVOICE,
                invoice_number=await self.invoices.next_number(
                    InvoiceKind.INVOICE, settings.INVOICE_PREFIX, now.year
                ),
                amount=base,
                tax_amount=payment.tax_amount,
                tax_rate=payment.tax_rate,
                total_amount=payment.amount,
                currency=payment.currency,
                status=InvoiceStatus.PAID,
                payment_reference=payment.provider_payment_id,
                customer=await self._customer(user),
                seller=seller_details(),
                details=details,
                issued_at=now,
            )
        )

    async def issue_credit_note(
        self, refund: Refund, payment: Payment, user: User
    ) -> Invoice:
        now = datetime.now(UTC)
        original = await self.invoices.invoice_for_payment(payment.id)
        base, tax = split_refund(refund.amount, payment.amount, payment.tax_amount)
        return await self.invoices.add(
            Invoice(
                user_id=payment.user_id,
                subscription_id=payment.subscription_id,
                payment_id=payment.id,
                kind=InvoiceKind.CREDIT_NOTE,
                original_invoice_id=original.id if original else None,
                invoice_number=await self.invoices.next_number(
                    InvoiceKind.CREDIT_NOTE, settings.CREDIT_NOTE_PREFIX, now.year
                ),
                amount=base,
                tax_amount=tax,
                tax_rate=payment.tax_rate,
                total_amount=refund.amount,
                currency=refund.currency,
                status=InvoiceStatus.ISSUED,
                payment_reference=refund.provider_refund_id,
                customer=original.customer if original else await self._customer(user),
                seller=original.seller if original else seller_details(),
                details={
                    "description": f"Refund: {refund.reason or 'subscription'}",
                    "original_invoice_number": original.invoice_number
                    if original
                    else None,
                    "refund_id": str(refund.id),
                },
                issued_at=now,
            )
        )

    def _key(self, invoice: Invoice) -> str:
        return f"invoices/{invoice.user_id}/{invoice.invoice_number}.pdf"

    async def store_pdf(self, invoice: Invoice) -> str:
        data = await run_blocking(render_pdf, invoice)
        key = self._key(invoice)
        await self.storage.save(key, data, "application/pdf")
        invoice.pdf_storage_key = key
        return key

    async def store_missing_pdfs(self, limit: int = 100) -> int:
        count = 0
        for invoice in await self.invoices.missing_pdf(limit):
            try:
                await self.store_pdf(invoice)
                count += 1
            except Exception:
                logger.exception(
                    "invoice_pdf_failed", extra={"invoice_id": str(invoice.id)}
                )
        await self.session.commit()
        return count

    async def get_profile(self, user: User) -> BillingProfile | None:
        return await self.profiles.get_for_user(user.id)

    async def save_profile(self, user: User, values: dict[str, Any]) -> BillingProfile:
        profile = await self.profiles.get_for_user(user.id)
        if profile is None:
            profile = await self.profiles.add(BillingProfile(user_id=user.id, **values))
        else:
            await self.profiles.update(profile, values)
        await self.session.commit()
        return profile

    async def list_for_user(
        self, user: User, offset: int, limit: int
    ) -> tuple[list[Invoice], int]:
        return await self.invoices.list_for_user(user.id, offset, limit)

    async def get_for_user(self, user: User, invoice_id: uuid.UUID) -> Invoice:
        invoice = await self.invoices.get_for_user(invoice_id, user.id)
        if invoice is None:
            raise NotFoundException("Invoice not found")
        return invoice

    async def pdf_for_user(
        self, user: User, invoice_id: uuid.UUID
    ) -> tuple[Invoice, bytes]:
        invoice = await self.get_for_user(user, invoice_id)
        if invoice.pdf_storage_key:
            try:
                return invoice, await self.storage.read(invoice.pdf_storage_key)
            except NotFoundException:
                logger.warning(
                    "invoice_pdf_missing", extra={"invoice_id": str(invoice.id)}
                )
        await self.store_pdf(invoice)
        await self.session.commit()
        return invoice, await self.storage.read(
            invoice.pdf_storage_key or self._key(invoice)
        )
