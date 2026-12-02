"""Request-scoped DataLoaders: nested fields of list items are batched into one query per field.

Each batch uses its own short session, so loaders are safe while list items resolve concurrently.
"""

import uuid
from collections import defaultdict
from collections.abc import Awaitable, Callable, Sequence
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import joinedload
from strawberry.dataloader import DataLoader

from app.models import LLMModel, Permission, Plan, Role, RolePermission, User


def _by_id(rows: Sequence[Any], keys: Sequence[uuid.UUID]) -> list[Any]:
    found = {row.id: row for row in rows}
    return [found.get(key) for key in keys]


class Loaders:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]):
        self._session_factory = session_factory
        self.role = self._loader(self._roles)
        self.role_permissions = self._loader(self._role_permissions)
        self.user = self._loader(self._users)
        self.plan = self._loader(self._plans)
        self.llm_model = self._loader(self._llm_models)

    def _loader(
        self, batch: Callable[[AsyncSession, list[uuid.UUID]], Awaitable[list[Any]]]
    ) -> DataLoader:
        async def load(keys: list[uuid.UUID]) -> list[Any]:
            async with self._session_factory() as session:
                return await batch(session, keys)

        return DataLoader(load_fn=load)

    @staticmethod
    async def _roles(session: AsyncSession, keys: list[uuid.UUID]) -> list[Role | None]:
        rows = (
            (await session.execute(select(Role).where(Role.id.in_(keys))))
            .scalars()
            .all()
        )
        return _by_id(rows, keys)

    @staticmethod
    async def _role_permissions(
        session: AsyncSession, keys: list[uuid.UUID]
    ) -> list[list[Permission]]:
        stmt = (
            select(RolePermission.role_id, Permission)
            .join(Permission, Permission.id == RolePermission.permission_id)
            .where(RolePermission.role_id.in_(keys))
            .order_by(Permission.name)
        )
        grouped: dict[uuid.UUID, list[Permission]] = defaultdict(list)
        for role_id, permission in (await session.execute(stmt)).all():
            grouped[role_id].append(permission)
        return [grouped.get(key, []) for key in keys]

    @staticmethod
    async def _users(session: AsyncSession, keys: list[uuid.UUID]) -> list[User | None]:
        rows = (
            (await session.execute(select(User).where(User.id.in_(keys))))
            .scalars()
            .all()
        )
        return _by_id(rows, keys)

    @staticmethod
    async def _plans(session: AsyncSession, keys: list[uuid.UUID]) -> list[Plan | None]:
        rows = (
            (await session.execute(select(Plan).where(Plan.id.in_(keys))))
            .scalars()
            .all()
        )
        return _by_id(rows, keys)

    @staticmethod
    async def _llm_models(
        session: AsyncSession, keys: list[uuid.UUID]
    ) -> list[LLMModel | None]:
        stmt = (
            select(LLMModel)
            .options(joinedload(LLMModel.provider))
            .where(LLMModel.id.in_(keys))
        )
        return _by_id((await session.execute(stmt)).scalars().all(), keys)
