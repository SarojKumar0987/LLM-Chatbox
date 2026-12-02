"""Strawberry permissions use the account resolved from an RS256 access token; roles come from the database.

    @strawberry.field(extensions=[authenticated()])
    @strawberry.mutation(extensions=[requires("roles:manage")])
    @strawberry.mutation(extensions=[super_admin()])

Rate limits are in graphql/extensions/rate_limit.py. Permissions raise app.responses
exceptions; the error formatter turns them into UNAUTHENTICATED / FORBIDDEN errors.
"""

from typing import Any

from strawberry.permission import BasePermission, PermissionExtension

from app.graphql.context import GQLInfo
from app.responses import messages as msg
from app.responses.exceptions import ForbiddenException
from app.services.permission_service import PermissionService


class IsAuthenticated(BasePermission):
    async def has_permission(self, source: Any, info: GQLInfo, **kwargs: Any) -> bool:
        await info.context.require_user()
        return True


class HasPermissions(BasePermission):
    def __init__(self, *required: str):
        self.required = set(required)

    async def has_permission(self, source: Any, info: GQLInfo, **kwargs: Any) -> bool:
        user = await info.context.require_user()
        if info.context.is_websocket:
            async with info.context.isolated_services() as services:
                granted = await services.permissions.permissions_for(user)
        else:
            granted = await (await info.context.services()).permissions.permissions_for(
                user
            )
        if PermissionService.covers(granted, self.required):
            return True
        raise ForbiddenException(
            msg.FORBIDDEN, {"missing": sorted(self.required - granted)}
        )


class IsSuperAdmin(BasePermission):
    async def has_permission(self, source: Any, info: GQLInfo, **kwargs: Any) -> bool:
        user = await info.context.require_user()
        if info.context.is_websocket:
            async with info.context.isolated_services() as services:
                await services.permissions.require_super_admin(user)
        else:
            await (await info.context.services()).permissions.require_super_admin(user)
        return True


def _extension(*permissions: BasePermission) -> PermissionExtension:
    return PermissionExtension(permissions=list(permissions), use_directives=False)


def authenticated() -> PermissionExtension:
    return _extension(IsAuthenticated())


def requires(*permission_names: str) -> PermissionExtension:
    return _extension(HasPermissions(*permission_names))


def super_admin() -> PermissionExtension:
    return _extension(IsSuperAdmin())
