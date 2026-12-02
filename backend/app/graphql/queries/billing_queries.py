import uuid
from datetime import datetime

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.permissions import authenticated, requires
from app.graphql.types.billing_types import (
    AdminPaymentType,
    BillingProfileType,
    InvoiceType,
    PaymentDetailType,
    PaymentType,
    PlanType,
    RefundType,
)
from app.graphql.types.common import Page, check_page, convert, convert_all, page
from app.models.enums import PaymentProvider, PaymentStatus


@strawberry.type
class BillingQuery:
    @strawberry.field(description="Active plans (public, cached)")
    async def plans(self, info: GQLInfo) -> list[PlanType]:
        services = await info.context.services()
        return convert_all(PlanType, await services.plans.list_active())

    @strawberry.field
    async def plan(self, info: GQLInfo, id: uuid.UUID) -> PlanType:
        services = await info.context.services()
        return convert(PlanType, await services.plans.get(id, include_inactive=False))

    @strawberry.field(
        extensions=[requires("plans:manage")],
        description="All plans, including deactivated ones",
    )
    async def admin_plans(self, info: GQLInfo) -> list[PlanType]:
        services = await info.context.services()
        return convert_all(PlanType, await services.plans.list_all())

    @strawberry.field(extensions=[requires("plans:manage")])
    async def admin_plan(self, info: GQLInfo, id: uuid.UUID) -> PlanType:
        services = await info.context.services()
        return convert(PlanType, await services.plans.get(id))

    @strawberry.field(
        extensions=[authenticated()], description="Your payment history, newest first"
    )
    async def payments(
        self, info: GQLInfo, offset: int = 0, limit: int = 20
    ) -> Page[PaymentType]:
        check_page(offset, limit)
        user = await info.context.require_user()
        services = await info.context.services()
        items, total = await services.payments.list_payments(user, offset, limit)
        return page(PaymentType, items, total, offset, limit)

    @strawberry.field(
        extensions=[authenticated()],
        description="One of your payments, with attempts and refunds",
    )
    async def payment(self, info: GQLInfo, id: uuid.UUID) -> PaymentDetailType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(PaymentDetailType, await services.payments.get_payment(user, id))

    @strawberry.field(
        extensions=[authenticated()], description="Your invoices and credit notes"
    )
    async def invoices(
        self, info: GQLInfo, offset: int = 0, limit: int = 20
    ) -> Page[InvoiceType]:
        check_page(offset, limit)
        user = await info.context.require_user()
        services = await info.context.services()
        items, total = await services.invoices.list_for_user(user, offset, limit)
        return page(InvoiceType, items, total, offset, limit)

    @strawberry.field(
        extensions=[authenticated()],
        description="Invoice data; download the PDF from GET /api/invoices/{id}/pdf",
    )
    async def invoice(self, info: GQLInfo, id: uuid.UUID) -> InvoiceType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(InvoiceType, await services.invoices.get_for_user(user, id))

    @strawberry.field(extensions=[authenticated()])
    async def billing_profile(self, info: GQLInfo) -> BillingProfileType | None:
        user = await info.context.require_user()
        services = await info.context.services()
        profile = await services.invoices.get_profile(user)
        return convert(BillingProfileType, profile) if profile else None

    @strawberry.field(extensions=[requires("payments:read")])
    async def admin_payments(
        self,
        info: GQLInfo,
        status: PaymentStatus | None = None,
        user_id: uuid.UUID | None = None,
        provider: PaymentProvider | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[AdminPaymentType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.payments.admin_list_payments(
            status, user_id, offset, limit, provider, since, until
        )
        return page(AdminPaymentType, items, total, offset, limit)

    @strawberry.field(extensions=[requires("payments:read")])
    async def admin_payment(self, info: GQLInfo, id: uuid.UUID) -> PaymentDetailType:
        services = await info.context.services()
        return convert(PaymentDetailType, await services.payments.admin_get_payment(id))

    @strawberry.field(extensions=[requires("payments:read")])
    async def refunds(
        self,
        info: GQLInfo,
        payment_id: uuid.UUID | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[RefundType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.payments.list_refunds(payment_id, offset, limit)
        return page(RefundType, items, total, offset, limit)
