import uuid
from collections.abc import Iterable

from sqlalchemy import delete

from app.models import Permission
from app.repositories.base_repository import BaseRepository, like_pattern


class PermissionRepository(BaseRepository[Permission]):
    model = Permission

    async def list_all(self) -> list[Permission]:
        return await self.list(order_by=(Permission.name,), limit=None)

    async def delete_by_id(self, permission_id: uuid.UUID) -> None:
        await self.session.execute(
            delete(Permission).where(Permission.id == permission_id)
        )

    async def search(
        self, query: str | None, offset: int, limit: int
    ) -> tuple[list[Permission], int]:
        conditions = (
            [Permission.name.ilike(like_pattern(query), escape="\\")] if query else []
        )
        items = await self.list(
            *conditions, order_by=(Permission.name,), offset=offset, limit=limit
        )
        return items, await self.count(*conditions)

    async def get_by_names(self, names: Iterable[str]) -> list[Permission]:
        wanted = set(names)
        if not wanted:
            return []
        return await self.list(
            Permission.name.in_(wanted), order_by=(Permission.name,), limit=None
        )
