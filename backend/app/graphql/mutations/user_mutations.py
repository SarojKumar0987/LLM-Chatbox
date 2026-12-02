import uuid

import strawberry

from app.core.config import settings
from app.graphql.context import GQLInfo
from app.graphql.inputs.user_inputs import (
    CreatePermissionInput,
    CreateRoleInput,
    CreateUserInput,
    UpdatePermissionInput,
    UpdateProfileInput,
    UpdateRoleInput,
    UpdateUserInput,
)
from app.graphql.permissions import authenticated, requires, super_admin
from app.graphql.types.common import OperationResult, convert
from app.graphql.types.user_types import MeType, PermissionType, RoleType, UserType
from app.schemas.auth_schema import RegisterRequest
from app.schemas.role_schema import RoleCreate
from app.schemas.user_schema import AdminUserUpdate


@strawberry.type
class UserMutation:
    @strawberry.mutation(extensions=[authenticated()])
    async def update_me(self, info: GQLInfo, input: UpdateProfileInput) -> MeType:
        user = await info.context.require_user()
        services = await info.context.services()
        return convert(
            MeType, await services.users.update_me(user, input.to_pydantic())
        )

    @strawberry.mutation(extensions=[requires("users:write")])
    async def create_user(self, info: GQLInfo, input: CreateUserInput) -> UserType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.users.check_role_grant(
            actor, data.role or settings.DEFAULT_USER_ROLE
        )
        user = await services.auth.create_user(
            actor,
            RegisterRequest(
                email=data.email, password=data.password, full_name=data.full_name
            ),
            data.role,
            data.is_active,
            services.audit,
        )
        return convert(UserType, user)

    @strawberry.mutation(extensions=[requires("users:write")])
    async def update_user(
        self, info: GQLInfo, id: uuid.UUID, input: UpdateUserInput
    ) -> UserType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            UserType, await services.users.admin_update(actor, id, input.to_pydantic())
        )

    @strawberry.mutation(
        extensions=[requires("users:write")],
        description="Deactivates the account and signs it out everywhere; its history is kept",
    )
    async def delete_user(self, info: GQLInfo, id: uuid.UUID) -> UserType:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.users.admin_update(actor, id, AdminUserUpdate(is_active=False))
        return convert(UserType, await services.users.revoke_sessions(actor, id))

    @strawberry.mutation(extensions=[requires("users:write")])
    async def assign_role(
        self, info: GQLInfo, user_id: uuid.UUID, role: str
    ) -> UserType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            UserType,
            await services.users.admin_update(
                actor, user_id, AdminUserUpdate(role=role)
            ),
        )

    @strawberry.mutation(
        extensions=[requires("users:write")],
        description="Back to the default role (a regular user)",
    )
    async def remove_user_role(self, info: GQLInfo, user_id: uuid.UUID) -> UserType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(UserType, await services.users.remove_role(actor, user_id))

    @strawberry.mutation(
        extensions=[requires("users:write")],
        description="Sign the user out everywhere (refresh tokens revoked)",
    )
    async def revoke_user_sessions(self, info: GQLInfo, user_id: uuid.UUID) -> UserType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(UserType, await services.users.revoke_sessions(actor, user_id))


@strawberry.type
class RoleMutation:
    @strawberry.mutation(extensions=[super_admin()])
    async def create_role(self, info: GQLInfo, input: CreateRoleInput) -> RoleType:
        data: RoleCreate = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(RoleType, await services.roles.create_role(actor, data))

    @strawberry.mutation(extensions=[super_admin()])
    async def update_role(
        self, info: GQLInfo, id: uuid.UUID, input: UpdateRoleInput
    ) -> RoleType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            RoleType, await services.roles.update_role(actor, id, input.to_pydantic())
        )

    @strawberry.mutation(extensions=[super_admin()])
    async def delete_role(self, info: GQLInfo, id: uuid.UUID) -> OperationResult:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.roles.delete_role(actor, id)
        return OperationResult(success=True, message="Role deleted")

    @strawberry.mutation(
        extensions=[super_admin()],
        description="Add permissions to a role (replace=true sets exactly this list)",
    )
    async def assign_permission(
        self,
        info: GQLInfo,
        role_id: uuid.UUID,
        permissions: list[str],
        replace: bool = False,
    ) -> RoleType:
        actor = await info.context.require_user()
        services = await info.context.services()
        if replace:
            role = await services.roles.set_permissions(actor, role_id, permissions)
        else:
            role = await services.roles.grant_permissions(actor, role_id, permissions)
        return convert(RoleType, role)

    @strawberry.mutation(extensions=[super_admin()])
    async def unassign_permission(
        self, info: GQLInfo, role_id: uuid.UUID, permissions: list[str]
    ) -> RoleType:
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            RoleType,
            await services.roles.revoke_permissions(actor, role_id, permissions),
        )

    @strawberry.mutation(
        extensions=[super_admin()],
        description="A custom permission (resource:action) for your own integrations",
    )
    async def create_permission(
        self, info: GQLInfo, input: CreatePermissionInput
    ) -> PermissionType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            PermissionType,
            await services.roles.create_permission(actor, data.name, data.description),
        )

    @strawberry.mutation(
        extensions=[super_admin()],
        description="Built-in permissions can only have their description changed",
    )
    async def update_permission(
        self, info: GQLInfo, id: uuid.UUID, input: UpdatePermissionInput
    ) -> PermissionType:
        data = input.to_pydantic()
        actor = await info.context.require_user()
        services = await info.context.services()
        return convert(
            PermissionType,
            await services.roles.update_permission(
                actor, id, data.name, data.description
            ),
        )

    @strawberry.mutation(
        extensions=[super_admin()], description="Only custom permissions"
    )
    async def delete_permission(self, info: GQLInfo, id: uuid.UUID) -> OperationResult:
        actor = await info.context.require_user()
        services = await info.context.services()
        await services.roles.delete_permission(actor, id)
        return OperationResult(success=True, message="Permission deleted")
