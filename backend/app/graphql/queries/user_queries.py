import uuid

import strawberry

from app.graphql.context import GQLInfo
from app.graphql.inputs.user_inputs import UserFilter, UserSort
from app.graphql.permissions import authenticated, requires
from app.graphql.types.common import (
    Page,
    SortDirection,
    check_page,
    convert,
    convert_all,
    page,
)
from app.graphql.types.user_types import MeType, PermissionType, RoleType, UserType


@strawberry.type
class UserQuery:
    @strawberry.field(
        extensions=[authenticated()],
        description="The signed-in user with role and permissions",
    )
    async def me(self, info: GQLInfo) -> MeType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(MeType, await services.users.me(user))

    @strawberry.field(extensions=[requires("users:read")])
    async def user(self, info: GQLInfo, id: uuid.UUID) -> UserType:
        services = await info.context.services()
        return convert(UserType, await services.users.get_user(id))

    @strawberry.field(
        extensions=[requires("users:read")],
        description="Search, filter, sort and page users",
    )
    async def users(
        self,
        info: GQLInfo,
        filter: UserFilter | None = None,
        sort: UserSort | None = None,
        offset: int = 0,
        limit: int = 20,
    ) -> Page[UserType]:
        check_page(offset, limit)
        filter, sort = filter or UserFilter(), sort or UserSort()
        services = await info.context.services()
        items, total = await services.users.search(
            query=filter.search,
            is_active=filter.is_active,
            is_verified=filter.is_verified,
            role_name=filter.role,
            sort_by=sort.field.value,
            descending=sort.direction == SortDirection.DESC,
            offset=offset,
            limit=limit,
        )
        return page(UserType, items, total, offset, limit)


@strawberry.type
class RoleQuery:
    @strawberry.field(extensions=[requires("roles:manage")])
    async def roles(self, info: GQLInfo) -> list[RoleType]:
        services = await info.context.services()
        return convert_all(RoleType, await services.roles.list_roles())

    @strawberry.field(extensions=[requires("roles:manage")])
    async def role(self, info: GQLInfo, id: uuid.UUID) -> RoleType:
        services = await info.context.services()
        return convert(RoleType, await services.roles.get_role(id))

    @strawberry.field(
        extensions=[requires("roles:manage")],
        description="Permissions that can be given to roles",
    )
    async def permissions(
        self,
        info: GQLInfo,
        search: str | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> Page[PermissionType]:
        check_page(offset, limit)
        services = await info.context.services()
        items, total = await services.roles.permissions.search(search, offset, limit)
        return page(PermissionType, items, total, offset, limit)

    @strawberry.field(extensions=[requires("roles:manage")])
    async def permission(self, info: GQLInfo, id: uuid.UUID) -> PermissionType:
        services = await info.context.services()
        return convert(PermissionType, await services.roles.get_permission(id))
