import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models import LLMModel, LLMProvider
from app.repositories.base_repository import BaseRepository


class LLMModelRepository(BaseRepository[LLMModel]):
    model = LLMModel

    def _active(self):
        return (
            select(LLMModel)
            .join(LLMModel.provider)
            .options(joinedload(LLMModel.provider))
            .where(LLMModel.is_active, LLMProvider.is_active)
        )

    async def list_active(self) -> list[LLMModel]:
        stmt = self._active().order_by(LLMProvider.name, LLMModel.display_name)
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_active(self, model_id: uuid.UUID) -> LLMModel | None:
        stmt = self._active().where(LLMModel.id == model_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_active_by_name(self, provider: str, name: str) -> LLMModel | None:
        stmt = self._active().where(LLMProvider.name == provider, LLMModel.name == name)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_default(self) -> LLMModel | None:
        stmt = (
            self._active()
            .where(LLMModel.is_default)
            .order_by(LLMModel.created_at)
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def ids_for_providers(self, provider_names: Iterable[str]) -> list[uuid.UUID]:
        stmt = (
            select(LLMModel.id)
            .join(LLMModel.provider)
            .where(LLMProvider.name.in_(set(provider_names)))
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def existing_ids(self, model_ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
        stmt = select(LLMModel.id).where(LLMModel.id.in_(set(model_ids)))
        return set((await self.session.execute(stmt)).scalars().all())


class LLMProviderRepository(BaseRepository[LLMProvider]):
    model = LLMProvider

    async def existing_names(self, names: Iterable[str]) -> set[str]:
        stmt = select(LLMProvider.name).where(LLMProvider.name.in_(set(names)))
        return set((await self.session.execute(stmt)).scalars().all())
