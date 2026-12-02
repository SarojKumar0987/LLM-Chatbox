"""Operation-level rate limits for resolvers (rules: core/constants/rate_limits.py).

    @strawberry.mutation(extensions=[limited(login_rule)])
    @strawberry.subscription(extensions=[plan_limited()])

Over a limit, the operation fails with a standard GraphQL error: extensions.code
RATE_LIMITED and extensions.retryAfter (seconds). HTTP stays 200, as for any GraphQL
error; transport-level limits (HTTP 429) are in middleware/rate_limiter.py.
"""

from collections.abc import Callable
from typing import Any

from strawberry.permission import BasePermission, PermissionExtension

from app.api.dependencies import account_identifier, client_ip
from app.core.constants.rate_limits import chat_rule
from app.graphql.context import GQLInfo
from app.graphql.permissions import IsAuthenticated
from app.schemas.rate_limit import KeyBy, RateLimitRule

RuleFactory = Callable[[], RateLimitRule]


async def identifier_for(info: GQLInfo, rule: RateLimitRule) -> str:
    match rule.key_by:
        case KeyBy.IP:
            return f"ip:{client_ip(info.context.connection)}"
        case KeyBy.USER:
            return f"user:{(await info.context.require_user()).id}"
        case _:
            return info.context.client_id


class RateLimited(BasePermission):
    def __init__(self, rule: RuleFactory):
        self.rule = rule

    async def has_permission(self, source: Any, info: GQLInfo, **kwargs: Any) -> bool:
        rule = self.rule()
        await info.context.infra.rate_limiter.enforce(
            rule, await identifier_for(info, rule)
        )
        return True


class PlanRateLimited(BasePermission):
    async def has_permission(self, source: Any, info: GQLInfo, **kwargs: Any) -> bool:
        user = await info.context.require_user()
        async with info.context.isolated_services() as services:
            ctx = await services.entitlements.plan_context(user.id)
        await info.context.infra.rate_limiter.enforce(
            chat_rule(ctx.requests_per_minute), f"user:{user.id}"
        )
        return True


def _extension(*permissions: BasePermission) -> PermissionExtension:
    return PermissionExtension(permissions=list(permissions), use_directives=False)


def limited(rule: RuleFactory, *, signed_in: bool = False) -> PermissionExtension:
    permissions: list[BasePermission] = [RateLimited(rule)]
    if signed_in:
        permissions.insert(0, IsAuthenticated())
    return _extension(*permissions)


def plan_limited() -> PermissionExtension:
    return _extension(IsAuthenticated(), PlanRateLimited())


async def limit_account(info: GQLInfo, rule: RuleFactory, email: str) -> None:
    """A limit keyed by the account named in the request (hashed email), so spreading
    attempts for one account over many IPs doesn't help."""
    await info.context.infra.rate_limiter.enforce(rule(), account_identifier(email))
