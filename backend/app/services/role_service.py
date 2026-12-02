import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants.roles import BUILT_IN_ROLES, LOCKED_ROLES
from app.models import Permission, Role, User
from app.repositories.permission_repository import PermissionRepository
from app.repositories.role_repository import RoleRepository
from app.responses import messages as msg
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    ForbiddenException,
    NotFoundException,
)
from app.schemas.role_schema import RoleCreate, RoleUpdate
from app.seeders.permission_seeder import PERMISSIONS
from app.services.misc_service import AuditService
from app.services.permission_service import PermissionService

PROTECTED_ROLES = set(BUILT_IN_ROLES)
BUILT_IN_PERMISSIONS = frozenset(name for name, _ in PERMISSIONS)


class RoleService:
    def __init__(
        self,
        session: AsyncSession,
        roles: RoleRepository,
        permissions: PermissionRepository,
        permission_service: PermissionService,
        audit: AuditService,
    ):
        self.session = session
        self.roles = roles
        self.permissions = permissions
        self.permission_service = permission_service
        self.audit = audit

    def _protected(self) -> set[str]:
        return PROTECTED_ROLES | {settings.DEFAULT_USER_ROLE}

    async def list_roles(self) -> list[Role]:
        return await self.roles.list_with_permissions()

    async def get_role(self, role_id: uuid.UUID) -> Role:
        role = await self.roles.get_with_permissions(role_id)
        if role is None:
            raise NotFoundException("Role not found")
        return role

    async def _check_grant(self, actor: User, names: list[str]) -> None:
        granted = await self.permission_service.permissions_for(actor)
        if not PermissionService.covers(granted, set(names)):
            raise ForbiddenException(
                msg.PRIVILEGE_ESCALATION, {"missing": sorted(set(names) - granted)}
            )

    async def create_role(self, actor: User, data: RoleCreate) -> Role:
        await self._check_grant(actor, data.permissions)
        if await self.roles.get_by_name(data.name):
            raise ConflictException(f"A role named '{data.name}' already exists")
        permission_ids = await self._permission_ids(data.permissions)
        role = await self.roles.add(Role(name=data.name, description=data.description))
        await self.roles.set_permissions(role.id, permission_ids)
        await self.audit.log(
            actor.id,
            "create",
            "role",
            str(role.id),
            None,
            {"name": role.name, "permissions": sorted(set(data.permissions))},
        )
        await self.session.commit()
        return await self.get_role(role.id)

    async def update_role(
        self, actor: User, role_id: uuid.UUID, data: RoleUpdate
    ) -> Role:
        role = await self.get_role(role_id)
        old = {"name": role.name, "description": role.description}
        values = data.model_dump(exclude_unset=True)
        new_name = values.get("name")
        if new_name is not None and new_name != role.name:
            if role.name in self._protected():
                raise BadRequestException(f"The '{role.name}' role can't be renamed")
            if await self.roles.get_by_name(new_name):
                raise ConflictException(f"A role named '{new_name}' already exists")
        if "name" in values and values["name"] is None:
            del values["name"]
        await self.roles.update(role, values)
        await self.audit.log(
            actor.id,
            "update",
            "role",
            str(role.id),
            old,
            {"name": role.name, "description": role.description},
        )
        await self.session.commit()
        return await self.get_role(role.id)

    async def set_permissions(
        self, actor: User, role_id: uuid.UUID, names: list[str]
    ) -> Role:
        role = await self.get_role(role_id)
        if role.name in LOCKED_ROLES:
            raise BadRequestException(
                f"The '{role.name}' role's permissions can't be changed"
            )
        await self._check_grant(actor, names)
        old = sorted(p.name for p in role.permissions)
        await self.roles.set_permissions(role.id, await self._permission_ids(names))
        await self.audit.log(
            actor.id,
            "update_permissions",
            "role",
            str(role.id),
            {"permissions": old},
            {"permissions": sorted(set(names))},
        )
        await self.session.commit()
        await self.permission_service.invalidate_role(role.id)
        return await self.get_role(role.id)

    async def delete_role(self, actor: User, role_id: uuid.UUID) -> None:
        role = await self.get_role(role_id)
        if role.name in self._protected():
            raise BadRequestException(f"The '{role.name}' role can't be deleted")
        users = await self.roles.user_count(role.id)
        if users:
            raise ConflictException(
                f"{users} user(s) still have this role; move them to another role first",
                {"users": users},
            )
        await self.audit.log(
            actor.id, "delete", "role", str(role.id), {"name": role.name}, None
        )
        await self.roles.delete_by_id(role.id)
        await self.session.commit()
        await self.permission_service.invalidate_role(role.id)

    async def grant_permissions(
        self, actor: User, role_id: uuid.UUID, names: list[str]
    ) -> Role:
        role = await self.get_role(role_id)
        return await self.set_permissions(
            actor, role_id, sorted({p.name for p in role.permissions} | set(names))
        )

    async def revoke_permissions(
        self, actor: User, role_id: uuid.UUID, names: list[str]
    ) -> Role:
        role = await self.get_role(role_id)
        return await self.set_permissions(
            actor, role_id, sorted({p.name for p in role.permissions} - set(names))
        )

    async def get_permission(self, permission_id: uuid.UUID) -> Permission:
        permission = await self.permissions.get(permission_id)
        if permission is None:
            raise NotFoundException(msg.not_found("Permission"))
        return permission

    async def create_permission(
        self, actor: User, name: str, description: str | None
    ) -> Permission:
        if await self.permissions.get_by_names([name]):
            raise ConflictException(msg.already_exists(f"Permission '{name}'"))
        permission = await self.permissions.add(
            Permission(name=name, description=description)
        )
        await self.audit.log(
            actor.id, "create", "permission", str(permission.id), None, {"name": name}
        )
        await self.session.commit()
        return permission

    async def update_permission(
        self,
        actor: User,
        permission_id: uuid.UUID,
        name: str | None,
        description: str | None,
    ) -> Permission:
        permission = await self.get_permission(permission_id)
        old = {"name": permission.name, "description": permission.description}
        if name is not None and name != permission.name:
            if permission.name in BUILT_IN_PERMISSIONS:
                raise BadRequestException(
                    f"The built-in permission '{permission.name}' can't be renamed"
                )
            if await self.permissions.get_by_names([name]):
                raise ConflictException(msg.already_exists(f"Permission '{name}'"))
            permission.name = name
        if description is not None:
            permission.description = description
        await self.audit.log(
            actor.id,
            "update",
            "permission",
            str(permission.id),
            old,
            {"name": permission.name, "description": permission.description},
        )
        await self.session.commit()
        await self._invalidate_roles_with(permission.id)
        return permission

    async def delete_permission(self, actor: User, permission_id: uuid.UUID) -> None:
        permission = await self.get_permission(permission_id)
        if permission.name in BUILT_IN_PERMISSIONS:
            raise BadRequestException(
                f"The built-in permission '{permission.name}' can't be deleted"
            )
        role_ids = await self.roles.role_ids_with_permission(permission.id)
        await self.audit.log(
            actor.id,
            "delete",
            "permission",
            str(permission.id),
            {"name": permission.name},
            None,
        )
        await self.permissions.delete_by_id(permission.id)
        await self.session.commit()
        for role_id in role_ids:
            await self.permission_service.invalidate_role(role_id)

    async def _invalidate_roles_with(self, permission_id: uuid.UUID) -> None:
        for role_id in await self.roles.role_ids_with_permission(permission_id):
            await self.permission_service.invalidate_role(role_id)

    async def _permission_ids(self, names: list[str]) -> list[uuid.UUID]:
        found = await self.permissions.get_by_names(names)
        unknown = set(names) - {p.name for p in found}
        if unknown:
            raise BadRequestException(
                "Unknown permissions", {"unknown": sorted(unknown)}
            )
        return [p.id for p in found]
