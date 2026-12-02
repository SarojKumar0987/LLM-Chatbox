"""LLM provider and model administration.

Provider API keys live only in the server environment: this service never reads,
stores or returns them (a provider shows only whether a key is configured). Every change
is audit-logged; the model catalog and plan caches drop automatically when a model or
provider row changes (see app.core.cache_invalidation).
"""

import uuid
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy import exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.integrations.llm.factory import LLMProviderFactory
from app.models import Conversation, LLMModel, LLMProvider, Message, TokenUsage, User
from app.repositories.llm_repository import LLMModelRepository, LLMProviderRepository
from app.responses.exceptions import (
    BadRequestException,
    ConflictException,
    NotFoundException,
)
from app.schemas.admin_schema import (
    AdminLLMModelOut,
    LLMModelCreate,
    LLMModelUpdate,
    LLMProviderCreate,
    LLMProviderOut,
    LLMProviderUpdate,
)
from app.services.misc_service import AuditService

DEFAULT_REQUIRED = "Choose another default model first"


def model_out(model: LLMModel) -> AdminLLMModelOut:
    return AdminLLMModelOut.model_validate(
        {
            **{
                k: getattr(model, k)
                for k in AdminLLMModelOut.model_fields
                if k != "provider"
            },
            "provider": model.provider.name,
        }
    )


def _jsonable(values: dict[str, Any]) -> dict[str, Any]:
    return to_jsonable_python(values)


class LLMAdminService:
    def __init__(
        self,
        session: AsyncSession,
        models: LLMModelRepository,
        providers: LLMProviderRepository,
        factory: LLMProviderFactory,
        audit: AuditService,
    ):
        self.session = session
        self.models = models
        self.providers = providers
        self.factory = factory
        self.audit = audit

    async def list_providers(self) -> list[LLMProviderOut]:
        counts = dict(
            (
                await self.session.execute(
                    select(LLMModel.provider_id, func.count()).group_by(
                        LLMModel.provider_id
                    )
                )
            ).all()
        )
        providers = await self.providers.list(order_by=(LLMProvider.name,), limit=None)
        return [self._provider_out(p, counts.get(p.id, 0)) for p in providers]

    async def get_provider(self, provider_id: uuid.UUID) -> LLMProviderOut:
        provider = await self._provider(provider_id)
        return self._provider_out(provider, await self._model_count(provider.id))

    async def create_provider(
        self, actor: User, data: LLMProviderCreate
    ) -> LLMProviderOut:
        if await self.providers.get_by(LLMProvider.name == data.name):
            raise ConflictException(f"Provider '{data.name}' already exists")
        provider = await self.providers.add(LLMProvider(**data.model_dump()))
        await self.audit.log(
            actor.id,
            "create",
            "llm_provider",
            str(provider.id),
            None,
            data.model_dump(mode="json"),
        )
        await self.session.commit()
        return self._provider_out(provider, 0)

    async def update_provider(
        self, actor: User, provider_id: uuid.UUID, data: LLMProviderUpdate
    ) -> LLMProviderOut:
        provider = await self._provider(provider_id)
        changes = data.model_dump(exclude_unset=True, exclude_none=True)
        if changes.get("is_active") is False and provider.is_active:
            default = await self.models.get_default()
            if default is not None and default.provider_id == provider.id:
                raise BadRequestException(
                    f"This provider serves the default model. {DEFAULT_REQUIRED}"
                )
        old = {k: getattr(provider, k) for k in changes}
        await self.providers.update(provider, changes)
        changed = {k: v for k, v in changes.items() if old[k] != v}
        if changed:
            await self.audit.log(
                actor.id,
                self._action(changed),
                "llm_provider",
                str(provider.id),
                {k: old[k] for k in changed},
                changed,
            )
        await self.session.commit()
        return self._provider_out(provider, await self._model_count(provider.id))

    async def delete_provider(self, actor: User, provider_id: uuid.UUID) -> None:
        provider = await self._provider(provider_id)
        if await self._model_count(provider.id):
            raise ConflictException(
                "Delete or move this provider's models first, or deactivate it"
            )
        await self.session.delete(provider)
        await self.audit.log(
            actor.id,
            "delete",
            "llm_provider",
            str(provider_id),
            {"name": provider.name, "display_name": provider.display_name},
            None,
        )
        await self.session.commit()

    async def list_models(
        self, provider_id: uuid.UUID | None, include_inactive: bool
    ) -> list[AdminLLMModelOut]:
        stmt = (
            select(LLMModel)
            .join(LLMModel.provider)
            .options(joinedload(LLMModel.provider))
            .order_by(LLMProvider.name, LLMModel.display_name)
        )
        if provider_id is not None:
            stmt = stmt.where(LLMModel.provider_id == provider_id)
        if not include_inactive:
            stmt = stmt.where(LLMModel.is_active)
        return [model_out(m) for m in (await self.session.execute(stmt)).scalars()]

    async def get_model(self, model_id: uuid.UUID) -> AdminLLMModelOut:
        return model_out(await self._model(model_id))

    async def create_model(self, actor: User, data: LLMModelCreate) -> AdminLLMModelOut:
        await self._provider(data.provider_id)
        if await self.models.get_by(
            LLMModel.provider_id == data.provider_id, LLMModel.name == data.name
        ):
            raise ConflictException(f"Model '{data.name}' already exists")
        model = await self.models.add(LLMModel(**data.model_dump()))
        await self.audit.log(
            actor.id,
            "create",
            "llm_model",
            str(model.id),
            None,
            data.model_dump(mode="json"),
        )
        await self.session.commit()
        return model_out(await self._model(model.id))

    async def update_model(
        self, actor: User, model_id: uuid.UUID, data: LLMModelUpdate
    ) -> AdminLLMModelOut:
        model = await self._model(model_id)
        changes = data.model_dump(exclude_unset=True)
        nullable = {
            "context_window",
            "max_output_tokens",
            "default_temperature",
            "settings",
        }
        changes = {k: v for k, v in changes.items() if v is not None or k in nullable}
        if changes.get("is_active") is False and model.is_default:
            raise BadRequestException(f"This is the default model. {DEFAULT_REQUIRED}")
        old = {k: getattr(model, k) for k in changes}
        await self.models.update(model, changes)
        changed = {k: v for k, v in changes.items() if old[k] != v}
        if changed:
            await self.audit.log(
                actor.id,
                self._action(changed),
                "llm_model",
                str(model.id),
                _jsonable({k: old[k] for k in changed}),
                _jsonable(changed),
            )
        await self.session.commit()
        return model_out(await self._model(model.id))

    async def set_default_model(
        self, actor: User, model_id: uuid.UUID
    ) -> AdminLLMModelOut:
        model = await self._model(model_id)
        if not (model.is_active and model.provider.is_active):
            raise BadRequestException("Only an active model of an active provider")
        previous = await self.models.list(
            LLMModel.is_default.is_(True), LLMModel.id != model.id, limit=None
        )
        for other in previous:
            other.is_default = False
        if not model.is_default or previous:
            model.is_default = True
            await self.audit.log(
                actor.id,
                "set_default",
                "llm_model",
                str(model.id),
                {"default": [str(m.id) for m in previous]},
                {"default": str(model.id)},
            )
        await self.session.commit()
        return model_out(await self._model(model.id))

    async def delete_model(self, actor: User, model_id: uuid.UUID) -> None:
        """Only models never used: chat history and usage records keep their model, so
        used ones are deactivated instead. Plan links go with the model."""
        model = await self._model(model_id)
        if model.is_default:
            raise BadRequestException(f"This is the default model. {DEFAULT_REQUIRED}")
        used = (
            await self.session.execute(
                select(
                    or_(
                        exists().where(Message.model_id == model.id),
                        exists().where(TokenUsage.model_id == model.id),
                        exists().where(Conversation.model_id == model.id),
                    )
                )
            )
        ).scalar()
        if used:
            raise ConflictException(
                "This model has chat or usage history; deactivate it instead"
            )
        old = _jsonable(model_out(model).model_dump(exclude={"provider"}))
        await self.session.delete(model)
        await self.audit.log(actor.id, "delete", "llm_model", str(model_id), old, None)
        await self.session.commit()

    async def _provider(self, provider_id: uuid.UUID) -> LLMProvider:
        provider = await self.providers.get(provider_id)
        if provider is None:
            raise NotFoundException("LLM provider not found")
        return provider

    async def _model(self, model_id: uuid.UUID) -> LLMModel:
        stmt = (
            select(LLMModel)
            .options(joinedload(LLMModel.provider))
            .where(LLMModel.id == model_id)
            .execution_options(populate_existing=True)
        )
        model = (await self.session.execute(stmt)).scalar_one_or_none()
        if model is None:
            raise NotFoundException("LLM model not found")
        return model

    async def _model_count(self, provider_id: uuid.UUID) -> int:
        return await self.models.count(LLMModel.provider_id == provider_id)

    def _provider_out(self, provider: LLMProvider, model_count: int) -> LLMProviderOut:
        return LLMProviderOut(
            id=provider.id,
            name=provider.name,
            display_name=provider.display_name,
            is_active=provider.is_active,
            configured=self.factory.is_configured(provider.name),
            model_count=model_count,
            created_at=provider.created_at,
            updated_at=provider.updated_at,
        )

    @staticmethod
    def _action(changed: dict[str, Any]) -> str:
        if set(changed) == {"is_active"}:
            return "activate" if changed["is_active"] else "deactivate"
        return "update"
