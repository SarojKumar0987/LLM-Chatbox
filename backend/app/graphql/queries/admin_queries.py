"""Administration queries: dashboard, LLM providers and models, subscriptions, invoices,
notifications, and audit / API logs. Every field needs a permission (or Super Admin);
lists are paginated (at most MAX_PAGE_SIZE per page)."""

import uuid
from datetime import datetime

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.inputs.admin_input import (
    AdminInvoiceFilter,
    AdminNotificationFilter,
    AdminSubscriptionFilter,
    ApiLogFilter,
    AuditLogFilter,
)
from app.graphql.permissions import requires, super_admin
from app.graphql.types.admin_type import (
    AdminLLMModelType,
    AdminNotificationType,
    AdminSubscriptionType,
    ApiLogType,
    AuditLogType,
    DashboardType,
    LLMProviderType,
)
from app.graphql.types.billing_types import InvoiceType
from app.graphql.types.common import Page, check_page, convert, convert_all, page


def _filters(data: object) -> dict:
    return dict(vars(data))


@strawberry.type
class AdminQuery:
    @strawberry.field(
        extensions=[requires("dashboard:read")],
        description="Platform figures for [since, until) (default: the last 30 days, "
        "at most 366); refreshed every minute",
    )
    async def admin_dashboard(
        self,
        info: GQLInfo,
        since: datetime | None = None,
        until: datetime | None = None,
    ) -> DashboardType:
        services = await info.context.services()
        return DashboardType.from_pydantic(await services.stats.dashboard(since, until))

    @strawberry.field(
        extensions=[super_admin()],
        description="Providers with their model counts; API keys are never returned",
    )
    async def llm_providers(self, info: GQLInfo) -> list[LLMProviderType]:
        services = await info.context.services()
        return convert_all(LLMProviderType, await services.llm_admin.list_providers())

    @strawberry.field(extensions=[super_admin()])
    async def llm_provider(self, info: GQLInfo, id: uuid.UUID) -> LLMProviderType:
        services = await info.context.services()
        return convert(LLMProviderType, await services.llm_admin.get_provider(id))

    @strawberry.field(
        extensions=[requires("llm:manage")],
        description="Every model, including inactive ones, with pricing and limits",
    )
    async def admin_llm_models(
        self,
        info: GQLInfo,
        provider_id: uuid.UUID | None = None,
        include_inactive: bool = True,
    ) -> list[AdminLLMModelType]:
        services = await info.context.services()
        return convert_all(
            AdminLLMModelType,
            await services.llm_admin.list_models(provider_id, include_inactive),
        )

    @strawberry.field(extensions=[requires("llm:manage")])
    async def admin_llm_model(self, info: GQLInfo, id: uuid.UUID) -> AdminLLMModelType:
        services = await info.context.services()
        return convert(AdminLLMModelType, await services.llm_admin.get_model(id))

    @strawberry.field(
        extensions=[requires("subscriptions:read")],
        description="All users' subscriptions (history included), newest first",
    )
    async def admin_subscriptions(
        self,
        info: GQLInfo,
        filter: AdminSubscriptionFilter | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[AdminSubscriptionType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.subscriptions.admin_search(
            **_filters(filter or AdminSubscriptionFilter()), offset=offset, limit=limit
        )
        return page(AdminSubscriptionType, items, total, offset, limit)

    @strawberry.field(extensions=[requires("subscriptions:read")])
    async def admin_subscription(
        self, info: GQLInfo, id: uuid.UUID
    ) -> AdminSubscriptionType:
        services = await info.context.services()
        return convert(
            AdminSubscriptionType, await services.subscriptions.admin_get(id)
        )

    @strawberry.field(
        extensions=[requires("payments:read")],
        description="Invoices and credit notes of all users, newest first",
    )
    async def admin_invoices(
        self,
        info: GQLInfo,
        filter: AdminInvoiceFilter | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[InvoiceType]:
        check_page(offset, limit)
        f = filter or AdminInvoiceFilter()
        services = await info.context.services()
        items, total = await services.invoices.admin_search(
            user_id=f.user_id,
            kind=f.kind,
            status=f.status,
            number=f.invoice_number,
            since=f.since,
            until=f.until,
            offset=offset,
            limit=limit,
        )
        return page(InvoiceType, items, total, offset, limit)

    @strawberry.field(
        extensions=[requires("notifications:send")],
        description="Notifications sent to users (history), newest first",
    )
    async def admin_notifications(
        self,
        info: GQLInfo,
        filter: AdminNotificationFilter | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[AdminNotificationType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.notifications.admin_list(
            **_filters(filter or AdminNotificationFilter()), offset=offset, limit=limit
        )
        return page(AdminNotificationType, items, total, offset, limit)

    @strawberry.field(
        extensions=[requires("logs:read")],
        description="The audit trail (read-only), newest first",
    )
    async def audit_logs(
        self,
        info: GQLInfo,
        filter: AuditLogFilter | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Page[AuditLogType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.logs.audit(
            **_filters(filter or AuditLogFilter()), offset=offset, limit=limit
        )
        return page(AuditLogType, items, total, offset, limit)

    @strawberry.field(
        extensions=[requires("logs:read")],
        description="API requests (REST and GraphQL), when API_LOG_TO_DB is on",
    )
    async def api_logs(
        self,
        info: GQLInfo,
        filter: ApiLogFilter | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> Page[ApiLogType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.logs.api(
            **_filters(filter or ApiLogFilter()), offset=offset, limit=limit
        )
        return page(ApiLogType, items, total, offset, limit)
