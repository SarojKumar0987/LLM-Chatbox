import uuid
from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.orm import selectinload

from app.models import Permission, Role, RolePermission, User
from app.repositories.base_repository import BaseRepository


class RoleRepository(BaseRepository[Role]):
    model = Role

    async def get_by_name(self, name: str) -> Role | None:
        return await self.get_by(Role.name == name)

    async def get_with_permissions(self, role_id: uuid.UUID) -> Role | None:
        stmt = (
            select(Role)
            .options(selectinload(Role.permissions))
            .where(Role.id == role_id)
            .execution_options(populate_existing=True)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_with_permissions(self) -> list[Role]:
        stmt = select(Role).options(selectinload(Role.permissions)).order_by(Role.name)
        return list((await self.session.execute(stmt)).scalars().all())

    async def permission_names(self, role_id: uuid.UUID) -> list[str]:
        stmt = (
            select(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .where(RolePermission.role_id == role_id)
            .order_by(Permission.name)
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def role_ids_with_permission(
        self, permission_id: uuid.UUID
    ) -> list[uuid.UUID]:
        stmt = select(RolePermission.role_id).where(
            RolePermission.permission_id == permission_id
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def user_count(self, role_id: uuid.UUID) -> int:
        stmt = select(func.count()).select_from(User).where(User.role_id == role_id)
        return (await self.session.execute(stmt)).scalar_one()

    async def delete_by_id(self, role_id: uuid.UUID) -> None:
        await self.session.execute(delete(Role).where(Role.id == role_id))

    async def set_permissions(
        self, role_id: uuid.UUID, permission_ids: Sequence[uuid.UUID]
    ) -> None:
        await self.session.execute(
            delete(RolePermission).where(RolePermission.role_id == role_id)
        )
        self.session.add_all(
            RolePermission(role_id=role_id, permission_id=pid)
            for pid in set(permission_ids)
        )
        await self.session.flush()
