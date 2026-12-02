import uuid
from datetime import datetime
from typing import Any, cast

from sqlalchemy import (
    ColumnElement,
    CursorResult,
    Select,
    and_,
    exists,
    func,
    literal,
    or_,
    select,
    update,
)
from sqlalchemy.orm import aliased, selectinload

from app.models import Conversation, Message
from app.models.enums import MessageStatus
from app.repositories.base_repository import BaseRepository

MAX_BRANCH_DEPTH = 5000


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class ConversationRepository(BaseRepository[Conversation]):
    model = Conversation

    async def get_for_user(
        self,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Conversation | None:
        stmt = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        )
        if for_update:
            stmt = stmt.with_for_update()
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search_for_user(
        self,
        user_id: uuid.UUID,
        *,
        archived: bool | None,
        pinned: bool | None,
        query: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[Conversation], int]:
        conditions = [
            Conversation.user_id == user_id,
            Conversation.deleted_at.is_(None),
        ]
        if archived is not None:
            conditions.append(Conversation.is_archived == archived)
        if pinned is not None:
            conditions.append(Conversation.is_pinned == pinned)
        if query:
            pattern = f"%{_escape_like(query.strip())}%"
            in_messages = exists().where(
                Message.conversation_id == Conversation.id,
                Message.content.ilike(pattern, escape="\\"),
            )
            conditions.append(
                or_(Conversation.title.ilike(pattern, escape="\\"), in_messages)
            )
        stmt = (
            select(Conversation)
            .where(*conditions)
            .order_by(
                Conversation.is_pinned.desc(),
                Conversation.pinned_at.desc().nulls_last(),
                func.coalesce(
                    Conversation.last_message_at, Conversation.created_at
                ).desc(),
            )
            .offset(offset)
            .limit(limit)
        )
        items = list((await self.session.execute(stmt)).scalars().all())
        return items, await self.count(*conditions)


class MessageRepository(BaseRepository[Message]):
    model = Message

    async def get_in_conversation(
        self, message_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> Message | None:
        return await self.get_by(
            Message.id == message_id, Message.conversation_id == conversation_id
        )

    async def get_by_idempotency_key(
        self, conversation_id: uuid.UUID, key: str
    ) -> Message | None:
        return await self.get_by(
            Message.conversation_id == conversation_id, Message.idempotency_key == key
        )

    def _ancestors(self, leaf_id: uuid.UUID) -> Select:
        base = select(Message.id, Message.parent_id, literal(0).label("depth")).where(
            Message.id == leaf_id
        )
        path = base.cte("path", recursive=True)
        parent = aliased(Message)
        path = path.union_all(
            select(parent.id, parent.parent_id, (path.c.depth + 1).label("depth"))
            .join(path, parent.id == path.c.parent_id)
            .where(path.c.depth < MAX_BRANCH_DEPTH)
        )
        return select(path.c.id, path.c.depth)

    async def branch(
        self, leaf_id: uuid.UUID, *, with_sources: bool = False
    ) -> list[Message]:
        path = self._ancestors(leaf_id).subquery()
        stmt = (
            select(Message)
            .join(path, path.c.id == Message.id)
            .order_by(path.c.depth.desc())
        )
        if with_sources:
            stmt = stmt.options(
                selectinload(Message.sources), selectinload(Message.attachments)
            )
        return list((await self.session.execute(stmt)).scalars().all())

    async def sibling_ids(
        self, conversation_id: uuid.UUID, messages: list[Message]
    ) -> dict[uuid.UUID, list[uuid.UUID]]:
        parent_ids = {m.parent_id for m in messages if m.parent_id is not None}
        has_root = any(m.parent_id is None for m in messages)
        if not messages:
            return {}
        condition: ColumnElement[bool] = (
            Message.parent_id.in_(parent_ids) if parent_ids else literal(False)
        )
        if has_root:
            condition = or_(condition, Message.parent_id.is_(None))
        stmt = (
            select(Message.id, Message.parent_id)
            .where(Message.conversation_id == conversation_id, condition)
            .order_by(Message.created_at, Message.id)
        )
        groups: dict[uuid.UUID | None, list[uuid.UUID]] = {}
        for mid, pid in (await self.session.execute(stmt)).all():
            groups.setdefault(pid, []).append(mid)
        return {m.id: groups.get(m.parent_id, [m.id]) for m in messages}

    async def latest_leaf_under(self, message_id: uuid.UUID) -> uuid.UUID:
        current = message_id
        for _ in range(MAX_BRANCH_DEPTH):
            stmt = (
                select(Message.id)
                .where(Message.parent_id == current)
                .order_by(Message.created_at.desc(), Message.id.desc())
                .limit(1)
            )
            child = (await self.session.execute(stmt)).scalar_one_or_none()
            if child is None:
                return current
            current = child
        return current

    async def latest_message_id(self, conversation_id: uuid.UUID) -> uuid.UUID | None:
        stmt = (
            select(Message.id)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_for_user(
        self, message_id: uuid.UUID, user_id: uuid.UUID
    ) -> Message | None:
        stmt = (
            select(Message)
            .join(Message.conversation)
            .where(
                Message.id == message_id,
                Conversation.user_id == user_id,
                Conversation.deleted_at.is_(None),
            )
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def fail_stale_generations(self, older_than: datetime) -> int:
        stmt = (
            update(Message)
            .where(
                and_(
                    Message.status == MessageStatus.STREAMING,
                    Message.created_at < older_than,
                )
            )
            .values(
                status=MessageStatus.FAILED,
                finish_reason="error",
                error_message="Generation was interrupted",
            )
        )
        return cast("CursorResult[Any]", await self.session.execute(stmt)).rowcount or 0
