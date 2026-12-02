import uuid

from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.models import Role, User, UserIdentity
from app.repositories.base_repository import BaseRepository, like_pattern


class UserRepository(BaseRepository[User]):
    model = User

    async def get_by_email(self, email: str) -> User | None:
        return await self.get_by(func.lower(User.email) == email.lower())

    async def get_with_role(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).options(selectinload(User.role)).where(User.id == user_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def search(
        self,
        *,
        query: str | None,
        is_active: bool | None,
        role_name: str | None,
        is_verified: bool | None = None,
        sort_by: str,
        descending: bool,
        offset: int,
        limit: int,
    ) -> tuple[list[User], int]:
        conditions = []
        if query:
            pattern = like_pattern(query)
            conditions.append(
                or_(
                    User.email.ilike(pattern, escape="\\"),
                    User.full_name.ilike(pattern, escape="\\"),
                )
            )
        if is_active is not None:
            conditions.append(User.is_active == is_active)
        if is_verified is not None:
            conditions.append(User.is_verified == is_verified)
        if role_name:
            conditions.append(User.role.has(Role.name == role_name))
        column = USER_SORT_COLUMNS[sort_by]
        items = await self.list(
            *conditions,
            order_by=(column.desc() if descending else column.asc(), User.id),
            offset=offset,
            limit=limit,
        )
        return items, await self.count(*conditions)

    async def lock_active_with_role(self, role_id: uuid.UUID) -> list[uuid.UUID]:
        """Ids of active users with this role, row-locked until the transaction ends
        (serializes "is this the last one?" checks)."""
        stmt = (
            select(User.id)
            .where(User.role_id == role_id, User.is_active.is_(True))
            .order_by(User.id)
            .with_for_update()
        )
        return list((await self.session.execute(stmt)).scalars().all())


class UserIdentityRepository(BaseRepository[UserIdentity]):
    model = UserIdentity

    async def get_by_subject(
        self, provider: str, provider_user_id: str
    ) -> UserIdentity | None:
        return await self.get_by(
            UserIdentity.provider == provider,
            UserIdentity.provider_user_id == provider_user_id,
        )

    async def get_for_user(
        self, user_id: uuid.UUID, provider: str
    ) -> UserIdentity | None:
        return await self.get_by(
            UserIdentity.user_id == user_id, UserIdentity.provider == provider
        )


USER_SORT_COLUMNS = {
    "created_at": User.created_at,
    "email": User.email,
    "full_name": User.full_name,
    "last_login_at": User.last_login_at,
}
