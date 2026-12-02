import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.models import (
    BillingProfile,
    Invoice,
    Payment,
    PaymentAttempt,
    PaymentWebhook,
    Refund,
)
from app.models.enums import (
    InvoiceKind,
    InvoiceStatus,
    PaymentAttemptStatus,
    PaymentProvider,
    PaymentStatus,
    RefundStatus,
    WebhookStatus,
)
from app.models.invoice import credit_note_number_seq, invoice_number_seq
from app.repositories.base_repository import BaseRepository

OPEN_STATUSES = (PaymentStatus.PENDING, PaymentStatus.PROCESSING)


class PaymentRepository(BaseRepository[Payment]):
    model = Payment

    def _with_details(self):
        return select(Payment).options(
            selectinload(Payment.attempts), selectinload(Payment.refunds)
        )

    async def get_locked(self, payment_id: uuid.UUID) -> Payment | None:
        stmt = (
            select(Payment)
            .where(Payment.id == payment_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_detail(
        self, payment_id: uuid.UUID, user_id: uuid.UUID | None = None
    ) -> Payment | None:
        stmt = self._with_details().where(Payment.id == payment_id)
        if user_id is not None:
            stmt = stmt.where(Payment.user_id == user_id)
        return (
            await self.session.execute(stmt.execution_options(populate_existing=True))
        ).scalar_one_or_none()

    async def get_by_idempotency_key(
        self, user_id: uuid.UUID, key: str
    ) -> Payment | None:
        return await self.get_by(
            Payment.user_id == user_id, Payment.idempotency_key == key
        )

    async def get_by_provider_payment(
        self, provider: PaymentProvider, provider_payment_id: str
    ) -> Payment | None:
        return await self.get_by(
            Payment.provider == provider,
            Payment.provider_payment_id == provider_payment_id,
        )

    async def open_for_subscription(self, subscription_id: uuid.UUID) -> Payment | None:
        return await self.get_by(
            Payment.subscription_id == subscription_id,
            Payment.status.in_(OPEN_STATUSES),
        )

    async def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Payment], int]:
        items = await self.list(
            Payment.user_id == user_id,
            order_by=(Payment.created_at.desc(),),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(Payment.user_id == user_id)

    async def search(
        self,
        *,
        status: PaymentStatus | None,
        user_id: uuid.UUID | None,
        offset: int,
        limit: int,
        provider: PaymentProvider | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> tuple[list[Payment], int]:
        conditions = []
        if status is not None:
            conditions.append(Payment.status == status)
        if user_id is not None:
            conditions.append(Payment.user_id == user_id)
        if provider is not None:
            conditions.append(Payment.provider == provider)
        if since is not None:
            conditions.append(Payment.created_at >= since)
        if until is not None:
            conditions.append(Payment.created_at < until)
        items = await self.list(
            *conditions,
            order_by=(Payment.created_at.desc(),),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def open_older_than(self, cutoff: datetime, limit: int) -> list[Payment]:
        stmt = (
            select(Payment)
            .where(Payment.status.in_(OPEN_STATUSES), Payment.updated_at < cutoff)
            .order_by(Payment.updated_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return list((await self.session.execute(stmt)).scalars().all())


class PaymentAttemptRepository(BaseRepository[PaymentAttempt]):
    model = PaymentAttempt

    async def get_by_order(
        self, provider: PaymentProvider, order_id: str
    ) -> PaymentAttempt | None:
        return await self.get_by(
            PaymentAttempt.provider == provider,
            PaymentAttempt.provider_order_id == order_id,
        )

    async def latest_for_payment(self, payment_id: uuid.UUID) -> PaymentAttempt | None:
        stmt = (
            select(PaymentAttempt)
            .where(PaymentAttempt.payment_id == payment_id)
            .order_by(PaymentAttempt.created_at.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def open_for_payment(self, payment_id: uuid.UUID) -> list[PaymentAttempt]:
        return await self.list(
            PaymentAttempt.payment_id == payment_id,
            PaymentAttempt.status == PaymentAttemptStatus.CREATED,
            limit=None,
        )


class RefundRepository(BaseRepository[Refund]):
    model = Refund

    async def get_by_provider_id(
        self, provider: PaymentProvider, refund_id: str
    ) -> Refund | None:
        return await self.get_by(
            Refund.provider == provider, Refund.provider_refund_id == refund_id
        )

    async def get_by_idempotency_key(self, key: str) -> Refund | None:
        return await self.get_by(Refund.idempotency_key == key)

    async def pending_total(self, payment_id: uuid.UUID) -> Decimal:
        stmt = select(func.coalesce(func.sum(Refund.amount), 0)).where(
            Refund.payment_id == payment_id, Refund.status == RefundStatus.PENDING
        )
        return Decimal((await self.session.execute(stmt)).scalar_one())

    async def search(
        self, *, payment_id: uuid.UUID | None, offset: int, limit: int
    ) -> tuple[list[Refund], int]:
        conditions = [Refund.payment_id == payment_id] if payment_id else []
        items = await self.list(
            *conditions,
            order_by=(Refund.created_at.desc(),),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)


class InvoiceRepository(BaseRepository[Invoice]):
    model = Invoice

    async def list_for_user(
        self, user_id: uuid.UUID, offset: int, limit: int
    ) -> tuple[list[Invoice], int]:
        items = await self.list(
            Invoice.user_id == user_id,
            order_by=(Invoice.created_at.desc(),),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(Invoice.user_id == user_id)

    async def get_for_user(
        self, invoice_id: uuid.UUID, user_id: uuid.UUID
    ) -> Invoice | None:
        return await self.get_by(Invoice.id == invoice_id, Invoice.user_id == user_id)

    async def search(
        self,
        *,
        user_id: uuid.UUID | None,
        kind: InvoiceKind | None,
        status: InvoiceStatus | None,
        number: str | None,
        since: datetime | None,
        until: datetime | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Invoice], int]:
        conditions = []
        if user_id is not None:
            conditions.append(Invoice.user_id == user_id)
        if kind is not None:
            conditions.append(Invoice.kind == kind)
        if status is not None:
            conditions.append(Invoice.status == status)
        if number:
            conditions.append(Invoice.invoice_number == number.strip())
        if since is not None:
            conditions.append(Invoice.created_at >= since)
        if until is not None:
            conditions.append(Invoice.created_at < until)
        items = await self.list(
            *conditions,
            order_by=(Invoice.created_at.desc(), Invoice.id),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def invoice_for_payment(self, payment_id: uuid.UUID) -> Invoice | None:
        return await self.get_by(
            Invoice.payment_id == payment_id, Invoice.kind == InvoiceKind.INVOICE
        )

    async def next_number(self, kind: InvoiceKind, prefix: str, year: int) -> str:
        sequence = (
            invoice_number_seq
            if kind == InvoiceKind.INVOICE
            else credit_note_number_seq
        )
        number = (
            await self.session.execute(select(sequence.next_value()))
        ).scalar_one()
        return f"{prefix}-{year}-{number:06d}"

    async def missing_pdf(self, limit: int) -> list[Invoice]:
        return await self.list(
            Invoice.pdf_storage_key.is_(None),
            order_by=(Invoice.created_at,),
            limit=limit,
        )


class PaymentWebhookRepository(BaseRepository[PaymentWebhook]):
    model = PaymentWebhook

    async def get_by_event(
        self, provider: PaymentProvider, event_id: str
    ) -> PaymentWebhook | None:
        return await self.get_by(
            PaymentWebhook.provider == provider, PaymentWebhook.event_id == event_id
        )

    async def get_locked(self, webhook_id: uuid.UUID) -> PaymentWebhook | None:
        stmt = (
            select(PaymentWebhook)
            .where(PaymentWebhook.id == webhook_id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def due_for_retry(
        self, now: datetime, max_attempts: int, limit: int
    ) -> list[uuid.UUID]:
        stmt = (
            select(PaymentWebhook.id)
            .where(
                PaymentWebhook.status.in_(
                    (WebhookStatus.RECEIVED, WebhookStatus.FAILED)
                ),
                PaymentWebhook.attempts < max_attempts,
                or_(
                    PaymentWebhook.next_retry_at.is_(None),
                    PaymentWebhook.next_retry_at <= now,
                ),
            )
            .order_by(PaymentWebhook.created_at)
            .limit(limit)
        )
        return list((await self.session.execute(stmt)).scalars().all())


class BillingProfileRepository(BaseRepository[BillingProfile]):
    model = BillingProfile

    async def get_for_user(self, user_id: uuid.UUID) -> BillingProfile | None:
        return await self.get_by(BillingProfile.user_id == user_id)
