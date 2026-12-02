"""Who may do what. A role's permission names (and whether it's super_admin) are cached
per role; the cache is dropped whenever the role or its permissions change.

Super Admins get the ALL_PERMISSIONS marker, so they pass every check, including
permissions created after the role was set up.
"""

import uuid
from typing import Any

from app.core.config import settings
from app.core.constants import cache_keys
from app.core.constants.roles import ALL_PERMISSIONS, SUPER_ADMIN
from app.models import Permission, Role, User
from app.repositories.permission_repository import PermissionRepository
from app.repositories.role_repository import RoleRepository
from app.responses import messages as msg
from app.responses.exceptions import ForbiddenException
from app.services.cache_service import CacheService


class PermissionService:
    def __init__(
        self,
        roles: RoleRepository,
        permissions: PermissionRepository,
        cache: CacheService,
    ):
        self.roles = roles
        self.permissions = permissions
        self.cache = cache

    async def _role(self, role_id: uuid.UUID) -> dict[str, Any]:
        async def load() -> dict[str, Any] | None:
            role: Role | None = await self.roles.get(role_id)
            if role is None:
                return None
            return {
                "name": role.name,
                "permissions": await self.roles.permission_names(role_id),
            }

        data = await self.cache.get_or_set(
            cache_keys.role_permissions(role_id),
            load,
            settings.CACHE_TTL_PERMISSIONS_SECONDS,
        )
        if isinstance(data, list):
            await self.invalidate_role(role_id)
            data = await load()
        return data or {"name": None, "permissions": []}

    async def permissions_for(self, user: User) -> set[str]:
        if user.role_id is None:
            return set()
        role = await self._role(user.role_id)
        granted = set(role["permissions"])
        if role["name"] == SUPER_ADMIN:
            granted.add(ALL_PERMISSIONS)
        return granted

    async def role_permissions(self, role_id: uuid.UUID) -> tuple[str | None, set[str]]:
        role = await self._role(role_id)
        return role["name"], set(role["permissions"])

    async def is_super_admin(self, user: User) -> bool:
        return ALL_PERMISSIONS in await self.permissions_for(user)

    async def require_super_admin(self, user: User) -> None:
        if not await self.is_super_admin(user):
            raise ForbiddenException(msg.SUPER_ADMIN_REQUIRED)

    @staticmethod
    def covers(granted: set[str], required: set[str]) -> bool:
        return ALL_PERMISSIONS in granted or required <= granted

    async def invalidate_role(self, role_id: uuid.UUID) -> None:
        await self.cache.delete(cache_keys.role_permissions(role_id))

    async def list_permissions(self) -> list[Permission]:
        return await self.permissions.list_all()
