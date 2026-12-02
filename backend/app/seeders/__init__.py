from collections.abc import Sequence
from typing import Any

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import Base


async def upsert(
    session: AsyncSession,
    model: type[Base],
    rows: Sequence[dict[str, Any]],
    conflict_columns: list[str],
    update_columns: list[str] | None = None,
) -> None:
    if not rows:
        return
    stmt = insert(model).values(list(rows))
    if update_columns is None:
        update_columns = [c for c in rows[0] if c not in conflict_columns]
    if update_columns:
        set_: dict[str, Any] = {c: stmt.excluded[c] for c in update_columns}
        if "updated_at" in model.__table__.c:
            set_["updated_at"] = func.now()
        stmt = stmt.on_conflict_do_update(index_elements=conflict_columns, set_=set_)
    else:
        stmt = stmt.on_conflict_do_nothing(index_elements=conflict_columns)
    await session.execute(stmt)
