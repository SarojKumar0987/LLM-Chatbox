"""Administration mutations: LLM providers (Super Admin) and models, plans, users'
subscriptions, and notifications. Every change is audit-logged by its service."""

import uuid
from typing import Annotated

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.inputs.admin_input import (
    CreateLLMModelInput,
    CreateLLMProviderInput,
    NotificationAudienceInput,
    SendNotificationInput,
    UpdateLLMModelInput,
    UpdateLLMProviderInput,
)
from app.graphql.mutations.billing_mutations import IdempotencyKeyArg, _check_key
from app.graphql.permissions import requires, super_admin
from app.graphql.types.admin_type import (
    AdminLLMModelType,
    AdminNotificationType,
    AdminSubscriptionType,
    BulkNotificationResult,
    LLMProviderType,
)
from app.graphql.types.common import OperationResult, convert
from app.responses.exceptions import ValidationException

ReasonArg = Annotated[
    str, strawberry.argument(description="Why (kept in the audit log); 3-500 chars")
]


def _check_reason(reason: str) -> str:
    reason = reason.strip()
    if not 3 <= len(reason) <= 500:
        raise ValidationException(
            "Invalid reason",
            [
                {
                    "field": "reason",
                    "message": "Must be 3-500 characters",
                    "type": "value_error",
                }
            ],
        )
    return reason


@strawberry.type
class AdminMutation:
    @strawberry.mutation(
        extensions=[super_admin()],
        description="The API key is read from the server environment, never sent here",
    )
    async def create_llm_provider(
        self, info: GQLInfo, input: CreateLLMProviderInput
    ) -> LLMProviderType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            LLMProviderType, await services.llm_admin.create_provider(actor, data)
        )

    @strawberry.mutation(
        extensions=[super_admin()],
        description="Rename or (de)activate; a deactivated provider's models are hidden",
    )
    async def update_llm_provider(
        self, info: GQLInfo, id: uuid.UUID, input: UpdateLLMProviderInput
    ) -> LLMProviderType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            LLMProviderType, await services.llm_admin.update_provider(actor, id, data)
        )

    @strawberry.mutation(
        extensions=[super_admin()], description="Only providers without models"
    )
    async def delete_llm_provider(
        self, info: GQLInfo, id: uuid.UUID
    ) -> OperationResult:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.llm_admin.delete_provider(actor, id)
        return OperationResult(success=True, message="Provider deleted")

    @strawberry.mutation(extensions=[requires("llm:manage")])
    async def create_llm_model(
        self, info: GQLInfo, input: CreateLLMModelInput
    ) -> AdminLLMModelType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            AdminLLMModelType, await services.llm_admin.create_model(actor, data)
        )

    @strawberry.mutation(
        extensions=[requires("llm:manage")],
        description="Pricing, token limits, capabilities, settings or activation",
    )
    async def update_llm_model(
        self, info: GQLInfo, id: uuid.UUID, input: UpdateLLMModelInput
    ) -> AdminLLMModelType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            AdminLLMModelType, await services.llm_admin.update_model(actor, id, data)
        )

    @strawberry.mutation(
        extensions=[requires("llm:manage")],
        description="Used when a request names no model; replaces the previous default",
    )
    async def set_default_llm_model(
        self, info: GQLInfo, id: uuid.UUID
    ) -> AdminLLMModelType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            AdminLLMModelType, await services.llm_admin.set_default_model(actor, id)
        )

    @strawberry.mutation(
        extensions=[requires("llm:manage")],
        description="Only models never used; deactivate used ones instead",
    )
    async def delete_llm_model(self, info: GQLInfo, id: uuid.UUID) -> OperationResult:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.llm_admin.delete_model(actor, id)
        return OperationResult(success=True, message="Model deleted")

    @strawberry.mutation(
        extensions=[requires("plans:manage")],
        description="Only plans nobody subscribed to; deactivate the others",
    )
    async def delete_plan(self, info: GQLInfo, id: uuid.UUID) -> OperationResult:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.plans.delete(actor, id)
        return OperationResult(success=True, message="Plan deleted")

    @strawberry.mutation(
        extensions=[requires("subscriptions:write")],
        description="Cancel a user's paid plan, at the period end (default) or now",
    )
    async def admin_cancel_subscription(
        self,
        info: GQLInfo,
        user_id: uuid.UUID,
        reason: ReasonArg,
        immediately: bool = False,
    ) -> AdminSubscriptionType:
        reason = _check_reason(reason)
        actor = await info.context.require_user()
        services = await info.context.services()
        subscription = await services.subscriptions.admin_cancel(
            actor, user_id, immediately, reason
        )
        return convert(
            AdminSubscriptionType,
            await services.subscriptions.admin_get(subscription.id),
        )

    @strawberry.mutation(
        extensions=[requires("subscriptions:write")],
        description="Add days to a user's current paid period (not with a gateway mandate)",
    )
    async def admin_extend_subscription(
        self, info: GQLInfo, user_id: uuid.UUID, days: int, reason: ReasonArg
    ) -> AdminSubscriptionType:
        reason = _check_reason(reason)
        actor = await info.context.require_user()
        services = await info.context.services()
        subscription = await services.subscriptions.admin_extend(
            actor, user_id, days, reason
        )
        return convert(
            AdminSubscriptionType,
            await services.subscriptions.admin_get(subscription.id),
        )

    @strawberry.mutation(extensions=[requires("notifications:send")])
    async def send_notification(
        self, info: GQLInfo, user_id: uuid.UUID, input: SendNotificationInput
    ) -> AdminNotificationType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            AdminNotificationType,
            await services.notifications.send(actor, user_id, data),
        )

    @strawberry.mutation(
        extensions=[requires("notifications:send")],
        description="To every active user matching the audience; repeating the "
        "idempotency key never notifies anyone twice",
    )
    async def send_bulk_notification(
        self,
        info: GQLInfo,
        input: SendNotificationInput,
        audience: NotificationAudienceInput | None = None,
        idempotency_key: IdempotencyKeyArg = None,
    ) -> BulkNotificationResult:
        data = input.to_pydantic()
        target = (audience or NotificationAudienceInput()).to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        key, created = await services.notifications.send_bulk(
            actor, target, data, _check_key(idempotency_key)
        )
        return BulkNotificationResult(idempotency_key=key, created=created)
