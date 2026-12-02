import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from app.models import LLMModel, TokenUsage
from app.models.token_usage import USAGE_REPLY
from app.repositories.base_repository import BaseRepository


@dataclass(frozen=True)
class ModelUsage:
    model: str
    requests: int
    input_tokens: int
    output_tokens: int
    cost: Decimal


class TokenUsageRepository(BaseRepository[TokenUsage]):
    model = TokenUsage

    async def add_once(self, usage: TokenUsage) -> bool:
        """Inserts the usage row unless it's already recorded: per (message, usage_type),
        or per idempotency_key for records without a message. False: a duplicate."""
        values = {
            c.key: getattr(usage, c.key)
            for c in TokenUsage.__table__.columns
            if getattr(usage, c.key, None) is not None
        }
        stmt = insert(TokenUsage).values(**values)
        if usage.message_id is not None:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["message_id", "usage_type"],
                index_where=TokenUsage.message_id.isnot(None),
            )
        elif usage.idempotency_key is not None:
            stmt = stmt.on_conflict_do_nothing(
                index_elements=["idempotency_key"],
                index_where=TokenUsage.idempotency_key.isnot(None),
            )
        returning = stmt.returning(TokenUsage.id)
        return (await self.session.execute(returning)).scalar_one_or_none() is not None

    async def tokens_since(
        self, user_id: uuid.UUID, usage_type: str, since: datetime
    ) -> int:
        stmt = select(func.coalesce(func.sum(TokenUsage.total_tokens), 0)).where(
            TokenUsage.user_id == user_id,
            TokenUsage.usage_type == usage_type,
            TokenUsage.created_at >= since,
        )
        return int((await self.session.execute(stmt)).scalar_one())

    async def by_user_between(
        self, start: datetime, end: datetime
    ) -> dict[uuid.UUID, tuple[int, int, Decimal]]:
        stmt = (
            select(
                TokenUsage.user_id,
                func.count().filter(TokenUsage.usage_type == USAGE_REPLY),
                func.sum(TokenUsage.total_tokens),
                func.sum(TokenUsage.cost),
            )
            .where(TokenUsage.created_at >= start, TokenUsage.created_at < end)
            .group_by(TokenUsage.user_id)
        )
        return {
            row[0]: (int(row[1]), int(row[2] or 0), Decimal(row[3] or 0))
            for row in (await self.session.execute(stmt)).all()
        }

    async def by_model(self, since: datetime) -> list[ModelUsage]:
        stmt = (
            select(
                func.coalesce(LLMModel.name, "unknown"),
                func.count(),
                func.sum(TokenUsage.input_tokens),
                func.sum(TokenUsage.output_tokens),
                func.sum(TokenUsage.cost),
            )
            .outerjoin(LLMModel, LLMModel.id == TokenUsage.model_id)
            .where(TokenUsage.created_at >= since)
            .group_by(LLMModel.name)
            .order_by(func.sum(TokenUsage.cost).desc())
        )
        return [
            ModelUsage(
                r[0], int(r[1]), int(r[2] or 0), int(r[3] or 0), Decimal(r[4] or 0)
            )
            for r in (await self.session.execute(stmt)).all()
        ]
